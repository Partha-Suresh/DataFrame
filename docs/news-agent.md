# Weekly India data-centre news agent

The GitHub Actions workflow `.github/workflows/weekly-datacenter-news.yml` runs each Monday at **03:17 UTC (08:47 IST)** and can also be started with `workflow_dispatch`. It calls Codex non-interactively with two read-only MCP servers:

- [Tavily MCP](https://github.com/tavily-ai/tavily-mcp) searches and reads original government and publisher pages.
- [GNews MCP](https://docs.gnews.io/mcp-server) searches recent articles and headlines.

The workflow requires three GitHub Actions repository secrets: `OPENAI_API_KEY`, `TAVILY_API_KEY`, and `GNEWS_API_KEY`. GNews runs as a hosted HTTP MCP server; Codex reads the `X-Api-Key` header from the named environment variable, so the key is not written to the config file. The workflow checks that all three keys are present and fails before updating outputs if any is missing. `NEWSAPI_KEY` is no longer used.

## Run manually on your computer

Use `scripts/run_news_agent.py`. It launches your installed Claude Code CLI (`claude -p`) as a subprocess, configures only the Tavily and GNews MCP servers for that invocation, passes the same prompt and output schema as GitHub Actions, then runs the same validation and ranking processor. It does not edit your personal Claude Code MCP configuration, and it uses your existing Claude Code login (no `OPENAI_API_KEY` needed locally). The weekly GitHub Actions workflow still uses Codex with its own repository secrets.

Prerequisites: Claude Code CLI (`claude`), Node.js/npm (`npx`, used by Tavily MCP), and Python 3.11+ on `PATH`; a signed-in Claude Code session (run `claude` once and log in if needed); and `TAVILY_API_KEY` plus `GNEWS_API_KEY` in the environment or the untracked `.env`. Keep API keys out of the repository. Then run:

```bash
python3 scripts/run_news_agent.py --dry-run
python3 scripts/run_news_agent.py
```

The dry run checks command construction without fetching news or writing ranking outputs. A real run writes the same three `data/news/` files as the weekly workflow. It does not commit or push them; review the briefing and source links first. The first run may need time to download the Tavily MCP package through `npx`. The Claude run disables every built-in tool (`--tools ""`: no shell, file edits or web access), allows only the four Tavily and GNews search/read MCP tools, and uses `--permission-mode dontAsk`, so anything else is refused rather than prompted. Keys are passed to the MCP servers as `${TAVILY_API_KEY}` / `${GNEWS_API_KEY}` references, never written to a file or the command line. These per-run settings do not change your personal Claude Code settings. Invalid or missing provider keys cause a run failure rather than an interactive approval request.

For a local dashboard with an update button, run `npm install` and `npm run dashboard`, then open `http://127.0.0.1:5173/#india-rankings`. The button runs this same local agent, while the original Stage 2 ranking stays in its own file. Local keys can be placed in an untracked `.env` file as `TAVILY_API_KEY=...` and `GNEWS_API_KEY=...`; existing environment variables take precedence. A signed-in Claude Code CLI is also required.

## What a run does

1. Codex searches the preceding 10 days with both MCP servers, extracts state-specific developments, maps any city/town to one canonical State/UT, groups duplicate reporting, and writes schema-constrained JSON. It labels each development positive, neutral, or negative for data-centre siting. Project status and evidence take precedence over headline tone. GNews's free plan has a 12-hour article delay, 30-day history, and short excerpts; Tavily reads the underlying page for evidence. The GNews `country` filter means publisher country, so the prompt does not use it to decide whether an article concerns India.
2. `scripts/news_rankings.py` validates state names against `clean/dim_state.csv`, source URLs, dates, event stages, and confidence. Invalid or ambiguous events stop the run. A failed MCP retrieval also stops the run. The script merges new events with a 180-day event history.
3. The script calculates a bounded news momentum score for each state. Event influence depends on direction, confidence, project stage, and a 90-day recency half-life. States with no news have a neutral momentum of 0.5.
4. When a signed development is active, the script recalculates TOPSIS from the five existing Stage 2 objective scores plus news momentum at a **5% weight**. The five original weights are scaled to 95%. With no active positive or negative developments, original scores and ranks are retained. Only the 26 Stage 1 feasible States/UTs are ranked; news cannot change a hard feasibility decision.
5. If changed, the workflow commits `data/news/events.json`, `data/news/state_news_rankings.csv`, and `data/news/weekly_briefing.md` back to its branch. It also uploads those files as a workflow artifact.

The output CSV retains each archetype's original score/rank, updated score/rank, and rank change. Because the updated model has a sixth criterion, compare ranks directly; the two raw TOPSIS scores represent different criteria sets. Each event includes a source URL so a rank movement can be traced to evidence.

## Review and limits

This is an **experimental news-adjusted ranking**, not a verified forecast of data-centre capacity. A proposed investment, approved project, and operational facility carry different weights. Multiple articles about the same milestone are one event. Nationwide measures without a state-specific effect are omitted because they cannot distinguish states. Publication silence does not count as negative news.

The agent's city-to-state mapping and impact assessment are model judgments. Validation catches unknown State/UT names and malformed evidence, but it cannot prove the article supports every claim. Review the weekly briefing and source links before using updated ranks in a formal presentation. The news weight and event-stage weights should be sensitivity-tested before interpreting small rank changes.

GitHub Actions must have permission to write repository contents for commits to work. Branch protection may require replacing the final push with a pull-request workflow.
