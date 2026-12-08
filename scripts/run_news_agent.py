"""Run the weekly India data-centre news agent manually through local Codex CLI.

Requires TAVILY_API_KEY and GNEWS_API_KEY in the environment. Codex can use its
existing local login; OPENAI_API_KEY is optional if you are already logged in.
"""

from __future__ import annotations

import argparse
import json
import os
import re
import shutil
import subprocess
import sys
import tempfile
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCHEMA = ROOT / ".github" / "news-event.schema.json"
PROCESSOR = ROOT / "scripts" / "news_rankings.py"


def load_local_keys() -> None:
    """Read only the three expected keys from an optional, untracked .env file."""
    path = ROOT / ".env"
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8-sig").splitlines():
        match = re.match(r"^\s*(?:export\s+)?(TAVILY_API_KEY|GNEWS_API_KEY|OPENAI_API_KEY)\s*=\s*(.*?)\s*$", line)
        if not match:
            continue
        name, value = match.groups()
        if len(value) >= 2 and value[0] in "\"'" and value[-1] == value[0]:
            value = value[1:-1]
        if value:
            os.environ.setdefault(name, value)


def mcp_overrides(npx_path: str) -> list[str]:
    """Build Codex config overrides without writing keys or user configuration."""
    # Rust's process launcher cannot reliably execute Windows .cmd shims directly.
    launcher = shutil.which("cmd") or "cmd.exe" if os.name == "nt" else npx_path
    prefix = ["/d", "/c", "npx"] if os.name == "nt" else []
    settings = {
        "tavily": {
            "command": launcher,
            "args": [*prefix, "-y", "tavily-mcp"],
            "env_vars": ["TAVILY_API_KEY"],
            "enabled_tools": ["tavily_search", "tavily_extract"],
        },
    }
    overrides: list[str] = []
    for server, fields in settings.items():
        fields.update(required=True, startup_timeout_sec=90, default_tools_approval_mode="approve")
        for name, value in fields.items():
            # JSON string/list values are also valid TOML for these config keys.
            encoded = json.dumps(value) if not isinstance(value, bool) else str(value).lower()
            overrides.extend(["--config", f"mcp_servers.{server}.{name}={encoded}"])
    gnews_settings = {
        "url": "https://mcp.gnews.io/",
        "enabled_tools": ["search", "top_headlines"],
        "required": True,
        "startup_timeout_sec": 30,
        "default_tools_approval_mode": "approve",
    }
    for name, value in gnews_settings.items():
        encoded = json.dumps(value) if not isinstance(value, bool) else str(value).lower()
        overrides.extend(["--config", f"mcp_servers.gnews.{name}={encoded}"])
    # Codex reads the header value from the named environment variable at runtime.
    overrides.extend(["--config", 'mcp_servers.gnews.env_http_headers={ "X-Api-Key" = "GNEWS_API_KEY" }'])
    return overrides


def build_command(codex_path: str, npx_path: str, output_path: Path) -> list[str]:
    return [
        codex_path,
        "exec",
        "--strict-config",
        "--ignore-user-config",
        "--ephemeral",
        "--sandbox", "read-only",
        "--config", 'approval_policy="never"',
        "--config", "features.shell_tool=false",
        "--output-schema", str(SCHEMA),
        "--output-last-message", str(output_path),
        "-C", str(ROOT),
        *mcp_overrides(npx_path),
        "-",
    ]


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Show the command without fetching news")
    parser.add_argument("--codex", help="Path to the Codex CLI executable")
    parser.add_argument("--npx", help="Path to npx or npx.cmd")
    args = parser.parse_args()

    load_local_keys()

    codex_path = args.codex or shutil.which("codex")
    npx_path = args.npx or shutil.which("npx")
    if not codex_path or not npx_path:
        parser.error("Codex CLI and Node.js npx must be installed and on PATH")
    if not args.dry_run:
        missing = [name for name in ("TAVILY_API_KEY", "GNEWS_API_KEY") if not os.environ.get(name)]
        if missing:
            parser.error("Missing environment variable(s): " + ", ".join(missing))

    with tempfile.TemporaryDirectory(prefix="india-datacenter-news-") as temp_dir:
        temp_path = Path(temp_dir)
        prompt_path = temp_path / "prompt.md"
        result_path = temp_path / "events.json"
        subprocess.run([sys.executable, str(PROCESSOR), "prompt", "--output", str(prompt_path)],
                       cwd=ROOT, check=True)
        command = build_command(codex_path, npx_path, result_path)
        if args.dry_run:
            print("Codex command (API keys remain in environment variables):")
            print(subprocess.list2cmdline(command))
            print(f"Prompt dates: {prompt_path.read_text(encoding='utf-8').splitlines()[0]}")
            return

        print("Collecting India data-centre news through Codex and both MCP servers...", flush=True)
        subprocess.run(command, input=prompt_path.read_text(encoding="utf-8"), text=True,
                       encoding="utf-8", cwd=ROOT, env=os.environ.copy(), check=True, timeout=2400)
        if not result_path.is_file():
            raise RuntimeError("Codex finished without writing its structured news result")
        subprocess.run([sys.executable, str(PROCESSOR), "update", "--input", str(result_path)],
                       cwd=ROOT, check=True)
        print("Updated data/news/events.json, state_news_rankings.csv, and weekly_briefing.md")


if __name__ == "__main__":
    main()
