"""Serve local dashboard data and launch the news agent on button clicks."""

from __future__ import annotations

import argparse
import csv
import json
import os
import shutil
import subprocess
import sys
import threading
from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from urllib.parse import urlsplit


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

    def do_POST(self) -> None:
        if urlsplit(self.path).path != "/api/news/update":
            self.send_json(404, {"error": "Not found"})
            return
        origin = self.headers.get("Origin")
        origin_url = urlsplit(origin) if origin else None
        allowed_origins = {"127.0.0.1:5173", "localhost:5173"}
        if (not origin_url or origin_url.scheme != "http" or
                origin_url.netloc.casefold() not in allowed_origins):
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


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--api-only", action="store_true", help="Run only the API for an existing Vite server")
    args = parser.parse_args()
    server = ThreadingHTTPServer(("127.0.0.1", 8765), Handler)
    vite = None
    try:
        if not args.api_only:
            npm = shutil.which("npm")
            if not npm:
                parser.error("npm is required to launch the Vite dashboard")
            vite = subprocess.Popen([npm, "run", "dev"], cwd=ROOT)
            print("Dashboard: http://127.0.0.1:5173/#india-rankings", flush=True)
        print("Local news API: http://127.0.0.1:8765", flush=True)
        server.serve_forever()
    except KeyboardInterrupt:
        pass
    finally:
        server.server_close()
        if vite and vite.poll() is None:
            vite.terminate()
            vite.wait(timeout=10)


if __name__ == "__main__":
    main()
