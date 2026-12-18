#!/usr/bin/env python3
"""
Runs the latitude-aware sub-state siting extension end to end (from the repo root):

  .venv/bin/python scripts/run_substate_pipeline.py            # full run (NASA POWER cached after 1st run)
  .venv/bin/python scripts/run_substate_pipeline.py --offline  # no network: latitude geometry only, skips ML

The state-level pipeline (stage1/stage2/ml_dl_siting_predictor) is not modified; step 3 reads its
outputs (master panel, Stage 1 flags), so run that pipeline first if its inputs changed.
"""

import argparse
import os
import subprocess
import sys

HERE = os.path.dirname(os.path.abspath(__file__))


def run(script, *args):
    print(f"\n>>> {script} {' '.join(args)}", flush=True)
    subprocess.run([sys.executable, os.path.join(HERE, script), *args], check=True)


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true")
    a = ap.parse_args()
    run("substate_01_geocode.py")
    run("substate_02_climate.py", *(["--offline"] if a.offline else []))
    run("substate_03_build_panel.py")
    run("substate_04_feasibility_ranking.py")
    if not a.offline:
        run("substate_05_ml_predictor.py")
    run("substate_06_export_web.py")  # -> data/web/district_siting.json for the dashboard


if __name__ == "__main__":
    main()
