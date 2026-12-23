"""Serve local dashboard data, launch the news agent on button clicks, and answer Ctrl+click "why" questions."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import signal
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit

import explain_agent


ROOT = Path(__file__).resolve().parents[1]
BASELINE = ROOT / "clean" / "stage2_multiobjective_ranking.csv"
NEWS = ROOT / "data" / "news"
LOCK = threading.Lock()
STATUS: dict[str, str | None] = {"state": "idle", "started_at": None, "finished_at": None, "error": None}


def read_csv(path: Path) -> list[dict[str, str]]:
    if not path.is_file():
        return []
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def dashboard_data() -> dict:
    event_path = NEWS / "events.json"
    event_data = json.loads(event_path.read_text(encoding="utf-8")) if event_path.is_file() else {}
    with LOCK:
        status = STATUS.copy()
    return {
        "baseline": read_csv(BASELINE),
        "news": read_csv(NEWS / "state_news_rankings.csv"),
        "events": event_data.get("events", []),
        "as_of": event_data.get("as_of"),
        "status": status,
    }


def run_update() -> None:
    try:
        result = subprocess.run(
            [sys.executable, str(ROOT / "scripts" / "run_news_agent.py")],
            cwd=ROOT, env=os.environ.copy(), capture_output=True, text=True,
            encoding="utf-8", errors="replace", timeout=2500,
        )
        if result.returncode:
            detail = (result.stderr or result.stdout).strip().splitlines()
            useful = next((line.strip() for line in reversed(detail)
                           if line.strip().startswith(("ValueError:", "RuntimeError:", "error:"))), None)
            raise RuntimeError((useful or (detail[-1] if detail else
                                          f"News agent exited with code {result.returncode}"))[:500])
        with LOCK:
            STATUS.update(state="complete", error=None)
    except (OSError, subprocess.TimeoutExpired, RuntimeError) as exc:
        with LOCK:
            STATUS.update(state="failed", error=str(exc)[:500])
    finally:
        with LOCK:
            STATUS["finished_at"] = datetime.now(timezone.utc).isoformat()


class Handler(BaseHTTPRequestHandler):
    def send_json(self, code: int, payload: dict) -> None:
        body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
        self.send_response(code)
        self.send_header("Content-Type", "application/json; charset=utf-8")
        self.send_header("Cache-Control", "no-store")
        self.send_header("Content-Length", str(len(body)))
        self.end_headers()
        self.wfile.write(body)

    def do_GET(self) -> None:
        if urlsplit(self.path).path != "/api/dashboard":
            self.send_json(404, {"error": "Not found"})
            return
        try:
            self.send_json(200, dashboard_data())
        except (OSError, ValueError, KeyError) as exc:
            self.send_json(500, {"error": f"Could not load ranking data: {exc}"})

    def from_local_dashboard(self) -> bool:
        origin = self.headers.get("Origin")
        origin_url = urlsplit(origin) if origin else None
        allowed_origins = {"127.0.0.1:5173", "localhost:5173"}
        return bool(origin_url and origin_url.scheme == "http" and
                    origin_url.netloc.casefold() in allowed_origins)

    def handle_explain(self) -> None:
        """Ctrl+click "why / why not" questions from the UI (see scripts/explain_agent.py)."""
        if not self.from_local_dashboard():
            self.send_json(403, {"error": "Questions must come from the local dashboard"})
            return
        length = int(self.headers.get("Content-Length") or 0)
        if length <= 0 or length > 32_000:
            self.send_json(413, {"error": "Question payload is empty or too large"})
            return
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
            if not isinstance(payload, dict):
                raise ValueError("payload must be an object")
        except (ValueError, UnicodeDecodeError):
            self.send_json(400, {"error": "Invalid question payload"})
            return
        try:
            self.send_json(200, {"answer": explain_agent.ask(payload)})
        except (RuntimeError, OSError) as exc:
            self.send_json(503, {"error": str(exc)[:300]})

    def do_POST(self) -> None:
        if urlsplit(self.path).path == "/api/explain":
            self.handle_explain()
            return
        if urlsplit(self.path).path != "/api/news/update":
            self.send_json(404, {"error": "Not found"})
            return
        if not self.from_local_dashboard():
            self.send_json(403, {"error": "The update must be started from the local dashboard"})
            return
        with LOCK:
            if STATUS["state"] == "running":
                self.send_json(409, {"error": "A news update is already running"})
                return
            STATUS.update(state="running", started_at=datetime.now(timezone.utc).isoformat(),
                          finished_at=None, error=None)
        threading.Thread(target=run_update, daemon=True).start()
        self.send_json(202, {"state": "running"})


def start_vite(npm: str) -> subprocess.Popen:
    """Run `npm run dev` in its own process group so the whole tree can be stopped together."""
    if os.name == "nt":
        return subprocess.Popen([npm, "run", "dev"], cwd=ROOT,
                                creationflags=subprocess.CREATE_NEW_PROCESS_GROUP)
    return subprocess.Popen([npm, "run", "dev"], cwd=ROOT, start_new_session=True)


def stop_vite(vite: subprocess.Popen) -> None:
    """Stop npm AND the Vite server it spawned.

    Terminating only the npm process leaves Vite running on Linux/macOS (npm does not forward
    the signal), which keeps port 5173 busy after the dashboard is closed.
    """
    if vite.poll() is not None:
        return
    try:
        if os.name == "nt":
            subprocess.run(["taskkill", "/T", "/F", "/PID", str(vite.pid)],
                           capture_output=True, check=False)
        else:
            os.killpg(vite.pid, signal.SIGTERM)
        vite.wait(timeout=10)
    except subprocess.TimeoutExpired:
        if os.name != "nt":
            os.killpg(vite.pid, signal.SIGKILL)
        vite.wait(timeout=5)
    except ProcessLookupError:
        pass


def _interrupt(signum, frame) -> None:
    raise KeyboardInterrupt


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="Run only the API for an existing Vite server")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    vite = None
    # `kill <pid>` (SIGTERM) should clean up like Ctrl+C does, not leave Vite behind.
    signal.signal(signal.SIGTERM, _interrupt)
    try:
        if not args.api_only:
            npm = shutil.which("npm")
            if not npm:
                parser.error("npm is required to launch the Vite dashboard")
            vite = start_vite(npm)
            print("Dashboard: http://127.0.0.1:5173/#india-rankings", flush=True)
        print("Local news API: http://127.0.0.1:8765", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if vite:
            stop_vite(vite)


if __name__ == "__main__":
    main()
