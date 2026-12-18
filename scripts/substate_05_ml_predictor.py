#!/usr/bin/env python3
"""
Sub-State Step 5: District ML/DL Predictor (revealed-preference model + hybrid score)

Why a different target from scripts/ml_dl_siting_predictor.py
--------------------------------------------------------------
The state-level Stage 3 regresses features onto the TOPSIS score, which is itself a fixed
formula of those same features, so a high CV R^2 mainly shows the models can rebuild the formula.
Here the target is independent of TOPSIS: where operators have actually built.

  y = 1 if the district hosts one of the 34 DC markets (clean/fact_market_geocoded.csv), else 0

That is positive-unlabelled: a 0 means "not built yet", not "unsuitable". The model output
is therefore a *market-revealed propensity*, and the useful product is the disagreement
with TOPSIS: high-propensity, high-TOPSIS districts with no DC yet are "whitespace".

Leakage controls
  - connectivity/ecosystem features (distance to DC market, DC counts) are EXCLUDED: they encode y
  - longitude is excluded so the model cannot memorise the Mumbai/Chennai/NCR locations;
    latitude is kept on purpose: it is the hypothesis under test
  - spatial CV: GroupKFold by state (each fold predicts states it never saw)

Models: Logistic (L2, balanced), Random Forest, LightGBM, MLP (DL), soft-vote ensemble.
Metrics: ROC-AUC, PR-AUC (baseline = prevalence), recall of positives in the top 10%.

Outputs
  clean/substate_ml_predictions.csv   per district: OOF + full-fit propensity, hybrid score, tier
  clean/substate_ml_benchmarks.csv
Run: .venv/bin/python scripts/substate_05_ml_predictor.py
"""

import os
import sys
import warnings

import numpy as np
import pandas as pd
from scipy.stats import spearmanr
from sklearn.ensemble import RandomForestClassifier
from sklearn.impute import SimpleImputer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import average_precision_score, roc_auc_score
from sklearn.model_selection import GroupKFold
from sklearn.neural_network import MLPClassifier
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
import lightgbm as lgb

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_common as gc  # noqa: E402

warnings.filterwarnings("ignore", category=UserWarning)
SEED = 42

FEATURES = [
    # latitude & solar geometry
    "latitude", "solar_h0_annual_kwh_m2_day", "solar_h0_seasonality_ratio", "pv_optimal_tilt_deg",
    # measured climate / cooling (step 2)
    "elevation_m", "t2m_annual_c", "t2m_hottest_month_c", "design_wetbulb_c", "dewpoint_annual_c",
    "free_cooling_hours", "pue_proxy", "ghi_kwh_m2_day", "cloud_loss_fraction",
    "wind_speed_50m_ms", "precip_mm_day",
    # grid proximity
    "ehv_mva_within_100km", "ehv400_mva_within_100km", "dist_nearest_400kv_km", "grid_gravity_mva",
    "st_mva_per_sq_km",
    # water
    "gw_latest_depth_mbgl", "gw_trend_2015_25_mbgl_per_yr", "st_waterbody_density_per_1000_km2",
    # renewable / land (state-inherited)
    "st_renewable_headroom_mw", "st_total_re_mw", "st_land_cost_avg_rs_acre",
    # exogenous infrastructure (not the label)
    "dist_nearest_cable_landing_km", "area_km2",
]
LOG_FEATURES = ["ehv_mva_within_100km", "ehv400_mva_within_100km", "dist_nearest_400kv_km",
                "grid_gravity_mva", "st_renewable_headroom_mw", "st_total_re_mw",
                "st_land_cost_avg_rs_acre", "dist_nearest_cable_landing_km", "area_km2"]


def build_models(pos_weight):
    scaled = lambda est: Pipeline([("imp", SimpleImputer(strategy="median")),  # noqa: E731
                                   ("sc", StandardScaler()), ("m", est)])
    return {
        "Logistic (L2)": scaled(LogisticRegression(C=0.3, class_weight="balanced", max_iter=2000)),
        "Random Forest": Pipeline([("imp", SimpleImputer(strategy="median")),
                                   ("m", RandomForestClassifier(n_estimators=500, min_samples_leaf=3,
                                                                class_weight="balanced_subsample",
                                                                random_state=SEED, n_jobs=-1))]),
        "LightGBM": Pipeline([("imp", SimpleImputer(strategy="median")),
                              ("m", lgb.LGBMClassifier(n_estimators=300, learning_rate=0.03,
                                                       num_leaves=8, min_child_samples=5,
                                                       subsample=0.8, subsample_freq=1,
                                                       colsample_bytree=0.8, reg_lambda=1.0,
                                                       scale_pos_weight=pos_weight,
                                                       random_state=SEED, verbose=-1))]),
        "MLP (DL)": scaled(MLPClassifier(hidden_layer_sizes=(32, 16), alpha=1e-2,
                                         early_stopping=False, max_iter=1500, random_state=SEED)),
    }


def prepare_X(df):
    X = df[FEATURES].copy()
    for c in LOG_FEATURES:
        X[c] = np.log1p(X[c].clip(lower=0))
    return X


def evaluate(y, p):
    k = max(1, int(round(0.10 * len(y))))
    top = np.argsort(-p)[:k]
    return {"roc_auc": roc_auc_score(y, p), "pr_auc": average_precision_score(y, p),
            "recall_top10pct": y[top].sum() / y.sum()}


def main():
    print("=" * 78)
    print("SUB-STATE STAGE 3: REVEALED-PREFERENCE ML/DL PREDICTOR (spatial CV)")
    print("=" * 78)
    panel = pd.read_csv(gc.OUT_DISTRICT_PANEL)
    missing = [c for c in FEATURES if c not in panel]
    if missing:
        sys.exit(f"Panel lacks {missing}; run substate_02_climate.py (online) and step 3 first.")
    s2 = pd.read_csv(gc.OUT_SUBSTATE_STAGE2)
    s1 = pd.read_csv(gc.OUT_SUBSTATE_STAGE1)

    df = panel[~panel["state_id"].isin(gc.FEASIBILITY["islands"])].reset_index(drop=True)
    y = (df["dc_count_in_district"] > 0).astype(int).values
    X = prepare_X(df)
    groups = df["state_id"].values
    print(f"Districts: {len(df)}  positives (DC-market districts): {y.sum()}  prevalence {y.mean():.3f}")

    pos_weight = (1 - y.mean()) / y.mean()
    models = build_models(pos_weight)
    cv = GroupKFold(n_splits=5)
    oof = {name: np.zeros(len(df)) for name in models}
    for tr, te in cv.split(X, y, groups):
        for name, m in models.items():
            m.fit(X.iloc[tr], y[tr])
            oof[name][te] = m.predict_proba(X.iloc[te])[:, 1]
    # rank-average ensemble (probabilities are on different scales across models)
    oof["Ensemble (rank-avg)"] = np.mean([pd.Series(v).rank(pct=True).values for v in oof.values()], axis=0)

    bench = pd.DataFrame([{"model": n, **evaluate(y, p)} for n, p in oof.items()])
    bench["pr_auc_baseline"] = y.mean()
    bench = bench.round(4)
    bench.to_csv(gc.OUT_SUBSTATE_ML_BENCH, index=False)
    print("\nLeave-states-out CV (5 folds grouped by state):")
    print(bench.to_string(index=False))

    # Full fit -> propensity for every district; importances from RF
    full = {}
    for name, m in models.items():
        m.fit(X, y)
        full[name] = m.predict_proba(X)[:, 1]
    imp = pd.Series(models["Random Forest"].named_steps["m"].feature_importances_, index=FEATURES)
    print("\nTop drivers (RF impurity importance):")
    print((imp.sort_values(ascending=False).head(12) * 100).round(1).to_string())
    lat_rank = int(imp.rank(ascending=False)["latitude"])
    print(f"  latitude ranks #{lat_rank} of {len(FEATURES)} features")

    out = df[["district_id", "district_name", "state_id", "state_name", "latitude", "longitude",
              "lat_band", "dc_count_in_district"]].copy()
    out["ml_propensity_oof"] = oof["Ensemble (rank-avg)"]
    out["ml_propensity_full"] = np.mean([pd.Series(v).rank(pct=True).values for v in full.values()], axis=0)
    out = out.merge(s1[["district_id", "is_enterprise_feasible", "is_hyperscale_feasible",
                        "feasibility_status"]], on="district_id", how="left")
    out = out.merge(s2[["district_id", "topsis_balanced", "rank_balanced", "is_pareto_optimal"]],
                    on="district_id", how="left")

    feas = out["is_enterprise_feasible"] == 1
    rho = spearmanr(out.loc[feas, "topsis_balanced"], out.loc[feas, "ml_propensity_oof"]).statistic
    print(f"\nSpearman(TOPSIS balanced, ML propensity) over feasible districts: {rho:+.3f}")

    # Hybrid 0-100 score (feasible only): engineering TOPSIS + market-revealed propensity (OOF)
    t_pct = out.loc[feas, "topsis_balanced"].rank(pct=True)
    m_pct = out.loc[feas, "ml_propensity_oof"].rank(pct=True)
    out.loc[feas, "hybrid_siting_score"] = (100 * (0.6 * t_pct + 0.4 * m_pct)).round(2)
    out["hybrid_rank"] = out["hybrid_siting_score"].rank(ascending=False, method="min")
    q = out.loc[feas, "hybrid_siting_score"].quantile([0.90, 0.70, 0.40]).values
    out["tier"] = np.select(
        [~feas, out.hybrid_siting_score >= q[0], out.hybrid_siting_score >= q[1], out.hybrid_siting_score >= q[2]],
        ["Infeasible", "Tier-1 (top 10%)", "Tier-2 (70-90th pct)", "Tier-3 (40-70th pct)"], "Tier-4")
    out["is_whitespace"] = (feas & (out.dc_count_in_district == 0) &
                            (out.hybrid_siting_score >= q[0])).astype(int)
    out = out.sort_values("hybrid_rank")
    out.to_csv(gc.OUT_SUBSTATE_ML, index=False)

    print("\nTop 15 hybrid districts:")
    print(out.head(15)[["hybrid_rank", "district_name", "state_id", "latitude", "lat_band",
                        "topsis_balanced", "ml_propensity_oof", "dc_count_in_district"]].to_string(index=False))
    print(f"\nWhitespace districts (feasible, no DC yet, Tier-1 hybrid): {out.is_whitespace.sum()}")
    print(f"Saved {gc.OUT_SUBSTATE_ML}, {gc.OUT_SUBSTATE_ML_BENCH}")


if __name__ == "__main__":
    main()
