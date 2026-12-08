# Project context

## Purpose and scope

This repository contains the **Data Frame** project: a state-level decision framework for siting data centers in India. Its analytical work combines power-grid capacity, renewable energy, water, land cost, and existing data-center presence. A separate React/Vite data-visualization app and CU-BEMS notebook work also live in this repository; the Claude conversation described below concerned the India siting analysis and its review presentation.

This summary is based on the Claude session associated with this workspace (`3650baa4-a81a-4ed6-86a1-f8d5e6550a57.jsonl`, dated 4 November 2026), plus the current repository files. The session is stored in Claude's local project chat directory for this workspace, rather than as a chat export inside the repository. It contains three substantive user requests, all about `coe1_review.pptx`.

## Analytical pipeline

1. **Feature panel:** `scripts/build_master_siting_panel.py` produces `clean/master_state_siting_panel.csv`, with one row for each of 36 States/UTs and 60 engineered features. Inputs and preprocessing notes are in `data/`, `raw/`, `clean/`, `notebooks/`, and `checkpoint/`. The substation pipeline retained 2,846 valid records.
2. **Stage 1, feasibility:** `scripts/stage1_hard_feasibility.py` applies four gates: grid capacity and voltage, installed renewable capacity and headroom, water availability or groundwater trend, and a mainland synchronous-grid condition. The recorded output is 26 enterprise-feasible States/UTs, including 15 that also meet hyperscale criteria; 10 are screened out. See `checkpoint/stage1_hard_feasibility_checkpoint.md` and `clean/stage1_feasibility_results.csv` for the actual rules and results.
3. **Stage 2, ranking:** `scripts/stage2_multiobjective_ranking.py` scores grid, renewable, water, land affordability, and ecosystem criteria. It identifies a 10-state Pareto frontier and uses TOPSIS for four strategies: balanced enterprise, green hyperscale, cost optimized/sovereign, and market first. See `checkpoint/stage2_multiobjective_checkpoint.md` and `clean/stage2_multiobjective_ranking.csv`.
4. **Stage 3, prediction:** `scripts/ml_dl_siting_predictor.py` models the balanced TOPSIS suitability score using Ridge, Random Forest, XGBoost, LightGBM, a deep MLP, and a weighted hybrid. The documented evaluation uses five-fold out-of-fold cross-validation, with preprocessing fit inside training folds. LightGBM has the best recorded R² (0.9236) and RMSE (4.96); the hybrid has R² 0.9222. See `checkpoint/stage3_ml_dl_prediction_checkpoint.md` and the benchmark, prediction, and importance CSVs in `clean/`.

**Interpretation limit:** The prediction target is derived from Stage 2 scores built from the project features. Cross-validation measures how well models reproduce that constructed score on a small state-level sample. It does not independently validate real-world data-center performance.

## What happened in the Claude chat

- The first request was to inspect the codebase, especially `checkpoint/`, and append a results slide to `coe1_review.pptx` without changing existing slides. Claude reported adding a slide after the original 11 slides and noticed discrepancies between `results.md` and the generated outputs.
- The user then asked for 2–3 final slides covering results, mathematical formulation, and an architecture diagram, with **higher preference for `results.md` than the checkpoints**. Claude reported replacing its earlier added slide with three slides: system architecture, formulation, and results. It said the first 11 slides were unchanged. Because of the user's source preference, these slides inherited some claims from `results.md` that disagree with the pipeline outputs.
- The final request was to add the consolidated TOPSIS rankings from Table 3.2 of `coe cisss project.docx`. Claude reported creating that slide in a separate `coe1_review_with_topsis_slide.pptx` because the original deck was open and locked at the time. It also noted that the new table names Gujarat as green hyperscale #1 while the earlier results slide names Rajasthan.

## Current presentation state

The current `coe1_review.pptx` in this folder has **15 slides**. The separate `coe1_review_with_topsis_slide.pptx` mentioned in the chat is not present. In the current saved deck, slide 12 is formulation, slide 13 is results and tiers, slide 14 is consolidated TOPSIS rankings, and slide 15 is system architecture. This order differs from the sequence Claude described during editing, so use the saved deck as the reference for current slide order.

The contradiction remains in the saved deck: slide 13 says **Rajasthan** leads Green Hyperscale; slide 14 says **Gujarat** leads Green AI Hyperscaler. The Stage 2 checkpoint and CSV rank Gujarat first. Slide 12 also repeats water and hyperscale thresholds from `results.md` that differ from the Stage 1 checkpoint/script.

## Known source conflicts to resolve before reuse

| Topic | `results.md` / presentation claim | Generated pipeline / checkpoint |
| --- | --- | --- |
| Total mapped substation capacity | 660,780 MVA | 889,356 MVA summed from `clean/fact_substation_state_features.csv` |
| Green hyperscale TOPSIS leader | Rajasthan | Gujarat |
| Feasibility exclusions | Lists Delhi as excluded | Delhi passes as enterprise/edge; Sikkim, Tripura, and Arunachal Pradesh are among the excluded states |
| Water gate | More than 500 waterbodies or non-depleting groundwater | At least 100 waterbodies **or** groundwater trend no worse than +0.15 mbgl/year |
| Hyperscale gate | More than 10,000 MVA and more than 1,000 MW installed RE | Enterprise feasible, a 400/765 kV substation, at least 10,000 MVA, and at least 10,000 MW renewable headroom |
| Pareto membership | Includes Andhra Pradesh | Stage 2 checkpoint/CSV includes Bihar instead; West Bengal appears in both lists |

For numerical or methodological claims, inspect the scripts and `clean/` outputs first, then use the checkpoints as explanations. Treat `results.md` and the review deck as presentation drafts until their discrepancies are reconciled. The old deck's introductory/future-work slides may also describe already completed modeling and data integration as pending work; Claude left them in place because the user had asked to preserve existing slides.

## Key files

- `results.md`: presentation-oriented technical summary; contains the conflicts above.
- `checkpoint/`: processing, panel, feasibility, ranking, and model notes.
- `clean/`: generated state panel, stage outputs, model benchmarks, and predictions.
- `scripts/`: reproducible pipeline stages.
- `coe cisss project.docx`: source for the consolidated TOPSIS table requested in the chat.
- `coe1_review.pptx`: current 15-slide presentation.
- `README.md`: documentation for the separate DAV lab visualization and CU-BEMS dataset workflow.
