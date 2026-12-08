# Weekly India data-centre news agent

The GitHub Actions workflow `.github/workflows/weekly-datacenter-news.yml` runs each Monday at **03:17 UTC (08:47 IST)** and can also be started with `workflow_dispatch`. It calls Codex non-interactively with two read-only MCP servers:

- [Tavily MCP](https://github.com/tavily-ai/tavily-mcp) searches and reads original government and publisher pages.
- [NewsAPI.ai MCP](https://github.com/EventRegistry/newsapi-mcp) searches articles and event clusters.

The workflow requires three GitHub Actions repository secrets: `OPENAI_API_KEY`, `TAVILY_API_KEY`, and `NEWSAPI_KEY`. Its NewsAPI.ai connection uses the provider's local stdio MCP server and `NEWSAPI_KEY`, so no interactive OAuth login is needed. The workflow checks that all three are present and fails before updating outputs if any is missing.

## Run manually on your computer

Use `scripts/run_news_agent.py`. It launches your installed Codex CLI as a subprocess, configures only the two news MCP servers for that invocation, passes a read-only prompt, then runs the same validation and ranking processor as GitHub Actions. It does not edit your personal Codex MCP configuration. It uses your existing local Codex login, so `OPENAI_API_KEY` is optional locally.

Prerequisites: Codex CLI, Node.js/npm (`npx`), and Python 3.11+ on `PATH`; an authenticated Codex CLI session (`codex login` if needed); and `TAVILY_API_KEY` plus `NEWSAPI_KEY` in the current process environment. Keep API keys out of the repository. On Windows PowerShell, after setting the two environment variables, run:

```powershell
python scripts/run_news_agent.py --dry-run
python scripts/run_news_agent.py
```

The dry run checks command construction without fetching news or writing ranking outputs. A real run writes the same three `data/news/` files as the weekly workflow. It does not commit or push them; review the briefing and source links first. The first run may need time to download the two MCP packages through `npx`.

## What a run does

1. Codex searches the preceding 10 days with both MCP servers, extracts state-specific developments, maps any city/town to one canonical State/UT, groups duplicate reporting, and writes schema-constrained JSON. It labels each development positive, neutral, or negative for data-centre siting. Project status and evidence take precedence over headline tone.
2. `scripts/news_rankings.py` validates state names against `clean/dim_state.csv`, source URLs, dates, event stages, and confidence. Invalid or ambiguous events stop the run. A failed MCP retrieval also stops the run. The script merges new events with a 180-day event history.
3. The script calculates a bounded news momentum score for each state. Event influence depends on direction, confidence, project stage, and a 90-day recency half-life. States with no news have a neutral momentum of 0.5.
4. When a signed development is active, the script recalculates TOPSIS from the five existing Stage 2 objective scores plus news momentum at a **5% weight**. The five original weights are scaled to 95%. With no active positive or negative developments, original scores and ranks are retained. Only the 26 Stage 1 feasible States/UTs are ranked; news cannot change a hard feasibility decision.
5. If changed, the workflow commits `data/news/events.json`, `data/news/state_news_rankings.csv`, and `data/news/weekly_briefing.md` back to its branch. It also uploads those files as a workflow artifact.

The output CSV retains each archetype's original score/rank, updated score/rank, and rank change. Because the updated model has a sixth criterion, compare ranks directly; the two raw TOPSIS scores represent different criteria sets. Each event includes a source URL so a rank movement can be traced to evidence.

## Review and limits

This is an **experimental news-adjusted ranking**, not a verified forecast of data-centre capacity. A proposed investment, approved project, and operational facility carry different weights. Multiple articles about the same milestone are one event. Nationwide measures without a state-specific effect are omitted because they cannot distinguish states. Publication silence does not count as negative news.

The agent's city-to-state mapping and impact assessment are model judgments. Validation catches unknown State/UT names and malformed evidence, but it cannot prove the article supports every claim. Review the weekly briefing and source links before using updated ranks in a formal presentation. The news weight and event-stage weights should be sensitivity-tested before interpreting small rank changes.

GitHub Actions must have permission to write repository contents for commits to work. Branch protection may require replacing the final push with a pull-request workflow.
