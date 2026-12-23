"""Run the weekly India data-centre news agent manually through the local Claude Code CLI.

Requires TAVILY_API_KEY and GNEWS_API_KEY in the environment (or the untracked .env).
Claude Code uses its existing local login (`claude` must be signed in).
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


# Only these MCP tools may run; every built-in tool (shell, file edits, web) is disabled.
ALLOWED_TOOLS = [
    "mcp__tavily__tavily_search",
    "mcp__tavily__tavily_extract",
    "mcp__gnews__search",
    "mcp__gnews__top_headlines",
]


def mcp_config(npx_path: str) -> str:
    """Tavily (stdio via npx) and GNews (hosted HTTP) for this run only.

    Keys stay in environment variables: Claude Code expands ${VAR} when it starts the
    servers, so no key is written to a file or placed on the command line.
    """
    servers = {
        "tavily": {
            "type": "stdio",
            "command": npx_path,
            "args": ["-y", "tavily-mcp"],
            "env": {"TAVILY_API_KEY": "${TAVILY_API_KEY}"},
        },
        "gnews": {
            "type": "http",
            "url": "https://mcp.gnews.io/",
            "headers": {"X-Api-Key": "${GNEWS_API_KEY}"},
        },
    }
    return json.dumps({"mcpServers": servers})


def build_command(claude_path: str, npx_path: str) -> list[str]:
    return [
        claude_path,
        "-p",                                   # non-interactive; prompt arrives on stdin
        "--strict-mcp-config",                  # ignore personal MCP servers
        "--mcp-config", mcp_config(npx_path),
        "--tools", "",                          # no built-in tools: no shell, edits or web
        "--allowedTools", *ALLOWED_TOOLS,
        "--permission-mode", "dontAsk",         # anything not allowed is refused, never prompted
        "--no-session-persistence",
        "--output-format", "json",
        "--json-schema", claude_schema(),
    ]


def claude_schema() -> str:
    """The shared output schema, minus its "$schema" draft URL, which Claude's validator rejects.

    The file itself is left untouched because the GitHub Actions (Codex) workflow also reads it.
    """
    schema = json.loads(SCHEMA.read_text(encoding="utf-8"))
    schema.pop("$schema", None)
    return json.dumps(schema)


def write_structured_result(stdout: str, output_path: Path) -> None:
    """Pull the schema-validated object out of Claude's JSON reply for the processor."""
    try:
        reply = json.loads(stdout)
    except json.JSONDecodeError as exc:
        raise RuntimeError(f"Claude did not return JSON: {stdout.strip()[:300]}") from exc
    if reply.get("is_error") or reply.get("structured_output") is None:
        detail = reply.get("result") or reply.get("subtype") or "no structured output"
        raise RuntimeError(f"Claude finished without a structured news result: {str(detail)[:300]}")
    output_path.write_text(json.dumps(reply["structured_output"], ensure_ascii=False), encoding="utf-8")


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--dry-run", action="store_true", help="Show the command without fetching news")
    parser.add_argument("--claude", help="Path to the Claude Code CLI executable")
    parser.add_argument("--npx", help="Path to npx or npx.cmd")
    args = parser.parse_args()

    load_local_keys()

    claude_path = args.claude or shutil.which("claude")
    npx_path = args.npx or shutil.which("npx")
    if not claude_path or not npx_path:
        parser.error("Claude Code CLI and Node.js npx must be installed and on PATH")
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
        command = build_command(claude_path, npx_path)
        if args.dry_run:
            print("Claude command (API keys remain in environment variables):")
            print(subprocess.list2cmdline(command))
            print(f"Prompt dates: {prompt_path.read_text(encoding='utf-8').splitlines()[0]}")
            return

        print("Collecting India data-centre news through Claude and both MCP servers...", flush=True)
        run = subprocess.run(command, input=prompt_path.read_text(encoding="utf-8"), text=True,
                             encoding="utf-8", cwd=ROOT, env=os.environ.copy(), capture_output=True,
                             timeout=2400)
        if run.returncode:
            detail = (run.stderr or run.stdout).strip().splitlines()
            raise RuntimeError(f"Claude exited with code {run.returncode}: {detail[-1] if detail else ''}"[:500])
        write_structured_result(run.stdout, result_path)
        subprocess.run([sys.executable, str(PROCESSOR), "update", "--input", str(result_path)],
                       cwd=ROOT, check=True)
        print("Updated data/news/events.json, state_news_rankings.csv, and weekly_briefing.md")


if __name__ == "__main__":
    main()
