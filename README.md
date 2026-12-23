# DAV Lab Data Center Visualization

Interactive DAV lab project for exploring global data center infrastructure, supported by Jupyter notebooks and local datasets.

## Project Structure

```text
.
├── data/                  # Small tracked datasets used by the app/notebooks
├── docs/assets/           # Demo media and documentation assets
├── Final datasets/        # Local-only large datasets, ignored by Git
├── notebooks/             # Jupyter notebooks
├── scripts/               # Utility scripts for dataset preparation
├── src/                   # React + Vite visualization source
├── index.html
├── package.json
└── vite.config.ts
```

## Large Dataset

The combined CU-BEMS smart building dataset is not included in this repository because it is too large for GitHub.

Download it from Kaggle:

https://www.kaggle.com/datasets/claytonmiller/cubems-smart-building-energy-and-iaq-data

Place the combined local file here:

```text
Final datasets/cubems-smart-building-energy-and-iaq-data.csv
```

If you have the raw floor CSV files, place them in:

```text
cubems-smart-building-energy-and-iaq-data/
```

Then generate the combined local CSV:

```bash
python3 scripts/combine_cubems_raw.py
```

## Run the Visualization

Install dependencies:

```bash
npm install
```

Start the dev server:

```bash
npm run dev
```

Build for production:

```bash
npm run build
```

## Notebooks

Open `notebooks/dav-lab-viz-1.ipynb` from the repository root or from the `notebooks/` folder. It reads small tracked datasets from `data/` and the large local-only CU-BEMS file from `Final datasets/`.

## India data-centre news rankings

The [weekly news agent](docs/news-agent.md) uses Codex with Tavily and GNews MCP sources to collect state-specific developments and recalculate a news-adjusted TOPSIS ranking for the India siting project. Its GitHub Actions workflow runs each Monday after the three required API-key secrets are configured.

### India rankings dashboard

Install the frontend packages with `npm install`, then run `npm run dashboard` and open [http://127.0.0.1:5173/#india-rankings](http://127.0.0.1:5173/#india-rankings). This starts Vite and a local API on `127.0.0.1:8765`. The dashboard compares the original Stage 2 TOPSIS file with the separate news rankings file, shows source-backed ranking explanations, and offers an **Update from latest news** button. The button starts `scripts/run_news_agent.py` on this device and refreshes the dashboard when the run finishes.

Set `TAVILY_API_KEY` and `GNEWS_API_KEY` in your environment or in an untracked `.env` file in this folder. The update button runs the agent through the local Claude Code CLI, which must be signed in (the weekly GitHub Actions run still uses Codex). `.env` is ignored by Git, and the browser never receives API keys. A first update can take several minutes. `npm run dev` still opens the visualization, but the update button needs `npm run dashboard` so the local API is present. Original rankings are read from `clean/stage2_multiobjective_ranking.csv` and are not overwritten by an update.
