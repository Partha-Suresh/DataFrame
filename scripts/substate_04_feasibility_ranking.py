#!/usr/bin/env python3
"""
Sub-State Step 4: District-Level Stage 1 (Feasibility) + Stage 2 (Pareto & TOPSIS)
                  + Latitude-Band Comparison

Stage 1 - hard gates per district (thresholds in geo_common.FEASIBILITY)
  C1 Grid        located EHV (>=220 kV) MVA within 100 km >= 1,000          [basis: located]
                 OR state passed state-level C1 while located coverage is   [basis: state_inherited]
                 incomplete. `c1_basis` records which one applied.
  C2 Renewable   state RE gate (headroom > 0, >= 50 MW) AND local GHI >= 4.5 kWh/m2/day
  C3 Water       district latest GW depth <= 40 mbgl AND 2015-25 trend <= +0.5 m/yr
  C4 Sync grid   not an island UT (IN-AN, IN-LD)
  C5 Site/climate (new) elevation <= 2,000 m AND design wet-bulb <= 30 C
  Hyperscale     enterprise AND located 400 kV+ node within 75 km
                 AND >= 5,000 MVA located within 100 km
                 (always on located data only: no state fallback for hyperscale)

Stage 2 - six objectives scored over the enterprise-feasible districts
  S_grid, S_renewable, S_water, S_land_affordability, S_connectivity, S_climate (new)
  -> strict Pareto frontier, TOPSIS under 5 archetypes (geo_common.ARCHETYPES)

Outputs
  clean/substate_stage1_feasibility.csv
  clean/substate_stage2_ranking.csv
  clean/substate_latitude_band_summary.csv
  checkpoint/substate_stage1_2_checkpoint.md

Run: .venv/bin/python scripts/substate_04_feasibility_ranking.py
"""

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_common as gc  # noqa: E402

CHECKPOINT = "checkpoint/substate_stage1_2_checkpoint.md"
mm = gc.min_max


def winsor(s, lo=0.02, hi=0.98):
    s = pd.Series(s, dtype=float)
    return s.clip(s.quantile(lo), s.quantile(hi))


# ----------------------------------------------------------------------------
# Stage 1
# ----------------------------------------------------------------------------
def stage1(p):
    F = gc.FEASIBILITY
    has_climate = "design_wetbulb_c" in p

    c1_local = p["ehv_mva_within_100km"] >= F["min_ehv_mva_in_radius"]
    c1_state = p["st_c1_grid_viable"].fillna(0) == 1
    p["c1_grid_viable"] = (c1_local | c1_state).astype(int)
    p["c1_basis"] = np.select([c1_local, c1_state], ["located_substations", "state_inherited"], "fail")

    ghi_ok = p["ghi_kwh_m2_day"] >= F["min_ghi_kwh_m2_day"] if "ghi_kwh_m2_day" in p else True
    p["c2_renewable_viable"] = ((p["st_c2_renewable_viable"].fillna(0) == 1) & ghi_ok).astype(int)

    p["c3_water_viable"] = (
        (p["gw_latest_depth_mbgl"].fillna(0) <= F["max_gw_depth_mbgl"]) &
        (p["gw_trend_2015_25_mbgl_per_yr"].fillna(0) <= F["max_gw_trend_mbgl_per_yr"])
    ).astype(int)

    p["c4_grid_connected"] = (~p["state_id"].isin(F["islands"])).astype(int)

    if has_climate:
        p["c5_site_climate_viable"] = (
            (p["elevation_m"] <= F["max_elevation_m"]) &
            (p["design_wetbulb_c"] <= F["max_design_wetbulb_c"])
        ).astype(int)
    else:
        p["c5_site_climate_viable"] = 1

    gates = ["c1_grid_viable", "c2_renewable_viable", "c3_water_viable",
             "c4_grid_connected", "c5_site_climate_viable"]
    p["is_enterprise_feasible"] = (p[gates].sum(axis=1) == len(gates)).astype(int)
    p["is_hyperscale_feasible"] = (
        (p["is_enterprise_feasible"] == 1) &
        (p["dist_nearest_400kv_km"] <= F["hyperscale_radius_km"]) &
        (p["ehv_mva_within_100km"] >= F["hyperscale_min_mva_in_radius"])
    ).astype(int)

    labels = {"c1_grid_viable": "C1 grid", "c2_renewable_viable": "C2 RE/solar",
              "c3_water_viable": "C3 groundwater", "c4_grid_connected": "C4 island grid",
              "c5_site_climate_viable": "C5 elevation/wet-bulb"}

    def status(r):
        if r["is_hyperscale_feasible"]:
            return "PASS: Hyperscale"
        if r["is_enterprise_feasible"]:
            return "PASS: Enterprise/Edge"
        return "FAIL: " + ", ".join(v for k, v in labels.items() if r[k] == 0)

    p["feasibility_status"] = p.apply(status, axis=1)
    return p


# ----------------------------------------------------------------------------
# Stage 2
# ----------------------------------------------------------------------------
def score_objectives(df):
    s = pd.DataFrame(index=df.index)
    s["score_grid"] = mm(
        0.30 * mm(np.log1p(df["ehv_mva_within_100km"])) +
        0.25 * mm(np.log1p(df["ehv400_mva_within_100km"])) +
        0.25 * (1 - mm(np.log1p(df["dist_nearest_400kv_km"]))) +
        0.20 * mm(np.log1p(df["st_mva_per_sq_km"]))       # state density covers unlocated capacity
    )
    re_local = (0.60 * mm(df["ghi_kwh_m2_day"]) + 0.40 * mm(df["wind_speed_50m_ms"])
                if "ghi_kwh_m2_day" in df else mm(df["solar_h0_annual_kwh_m2_day"]))
    s["score_renewable"] = mm(
        0.35 * mm(np.log1p(df["st_renewable_headroom_mw"].clip(lower=0))) +
        0.15 * mm(np.log1p(df["st_total_re_mw"])) +
        0.10 * mm(df["st_re_cagr_pct"].fillna(0).clip(lower=0, upper=30)) +
        0.40 * re_local
    )
    water_terms = (
        0.35 * (1 - mm(winsor(df["gw_latest_depth_mbgl"]))) +
        0.35 * (1 - mm(winsor(df["gw_trend_2015_25_mbgl_per_yr"].fillna(0)))) +
        0.15 * mm(np.log1p(df["st_waterbody_density_per_1000_km2"]))
    )
    water_terms += 0.15 * mm(df["precip_mm_day"]) if "precip_mm_day" in df else 0
    s["score_water"] = mm(water_terms)
    s["score_land_affordability"] = mm(1 - mm(np.log1p(df["st_land_cost_avg_rs_acre"])))
    s["score_connectivity"] = mm(
        0.35 * (1 - mm(np.log1p(df["dist_nearest_dc_market_km"]))) +
        0.35 * mm(np.log1p(df["dc_count_within_150km"])) +
        0.30 * (1 - mm(np.log1p(df["dist_nearest_cable_landing_km"])))
    )
    if "pue_proxy" in df:
        s["score_climate"] = mm(
            0.45 * (1 - mm(df["pue_proxy"])) +
            0.25 * mm(df["free_cooling_hours"]) +
            0.30 * (1 - mm(df["design_wetbulb_c"]))
        )
    else:  # offline fallback: geometry only (weak; see checkpoint)
        s["score_climate"] = mm(df["latitude"])
    return s


def stage2(p):
    feas = p[p["is_enterprise_feasible"] == 1].copy()
    scores = score_objectives(feas)
    feas = pd.concat([feas, scores], axis=1)
    feas["is_pareto_optimal"] = gc.pareto_mask(feas[gc.OBJECTIVES].values).astype(int)
    for name, w in gc.ARCHETYPES.items():
        feas[f"topsis_{name}"] = gc.topsis(feas[gc.OBJECTIVES].values, w)
        feas[f"rank_{name}"] = feas[f"topsis_{name}"].rank(ascending=False, method="min").astype(int)
        # rank within latitude band: answers "best site in each climatic zone"
        feas[f"band_rank_{name}"] = feas.groupby("lat_band")[f"topsis_{name}"].rank(
            ascending=False, method="min").astype(int)
    return feas.sort_values("topsis_balanced", ascending=False)


def latitude_band_summary(p, ranked):
    clim_cols = [c for c in ["pue_proxy", "free_cooling_hours", "design_wetbulb_c",
                             "ghi_kwh_m2_day", "t2m_hottest_month_c", "elevation_m"] if c in p]
    a = p.groupby("lat_band").agg(
        districts=("district_id", "size"),
        enterprise_feasible=("is_enterprise_feasible", "sum"),
        hyperscale_feasible=("is_hyperscale_feasible", "sum"),
        lat_min=("latitude", "min"), lat_max=("latitude", "max"),
        **{f"mean_{c}": (c, "mean") for c in clim_cols},
    )
    b = ranked.groupby("lat_band").agg(
        pareto_optimal=("is_pareto_optimal", "sum"),
        **{f"mean_{o}": (o, "mean") for o in gc.OBJECTIVES},
        mean_topsis_balanced=("topsis_balanced", "mean"),
    )
    top = ranked.sort_values("topsis_balanced", ascending=False).groupby("lat_band").head(3)
    tops = top.groupby("lat_band").apply(
        lambda g: "; ".join(f"{r.district_name} ({r.state_id[3:]})" for r in g.itertuples()),
        include_groups=False).rename("top3_balanced")
    return a.join(b).join(tops).reset_index()


def write_checkpoint(p, ranked, bands):
    os.makedirs("checkpoint", exist_ok=True)
    with open(CHECKPOINT, "w") as f:
        f.write("# Sub-State (District) Stage 1-2 Siting Summary\n\n")
        f.write(f"- Districts evaluated: **{len(p)}**\n")
        f.write(f"- Enterprise-feasible: **{p.is_enterprise_feasible.sum()}**, "
                f"hyperscale-feasible: **{p.is_hyperscale_feasible.sum()}**\n")
        f.write(f"- C1 basis among feasible: {ranked.c1_basis.value_counts().to_dict()}\n")
        f.write(f"- Pareto-optimal districts (6 objectives): **{ranked.is_pareto_optimal.sum()}**\n\n")
        f.write("## Failure reasons\n\n")
        for k, v in p.loc[p.is_enterprise_feasible == 0, "feasibility_status"].value_counts().items():
            f.write(f"- {k}: {v}\n")
        f.write("\n## Latitude bands\n\n")
        cols = ["lat_band", "districts", "enterprise_feasible", "hyperscale_feasible", "pareto_optimal"] + \
               [c for c in ["mean_pue_proxy", "mean_free_cooling_hours", "mean_design_wetbulb_c",
                            "mean_ghi_kwh_m2_day", "mean_topsis_balanced"] if c in bands] + ["top3_balanced"]
        f.write(gc.md_table(bands[cols]) + "\n\n")
        f.write("## Top 20 districts - balanced archetype\n\n")
        show = ["rank_balanced", "district_name", "state_name", "latitude", "lat_band",
                "feasibility_status"] + gc.OBJECTIVES + ["topsis_balanced", "is_pareto_optimal"]
        f.write(gc.md_table(ranked.head(20)[show]) + "\n\n")
        f.write("## Top 10 per archetype\n\n")
        tbl = pd.DataFrame({a: ranked.sort_values(f"rank_{a}")["district_name"].str.cat(
            ranked.sort_values(f"rank_{a}")["state_id"].str[3:], sep=" / ").head(10).values
            for a in gc.ARCHETYPES})
        tbl.index = range(1, 11)
        f.write(gc.md_table(tbl, index=True) + "\n")
    print(f"Saved {CHECKPOINT}")


def main():
    print("=" * 78)
    print("SUB-STATE STAGE 1 + 2: DISTRICT FEASIBILITY, PARETO & TOPSIS")
    print("=" * 78)
    p = stage1(pd.read_csv(gc.OUT_DISTRICT_PANEL))
    s1_cols = ["district_id", "district_name", "state_id", "state_name", "region", "latitude",
               "longitude", "lat_band", "c1_grid_viable", "c1_basis", "c2_renewable_viable",
               "c3_water_viable", "c4_grid_connected", "c5_site_climate_viable",
               "is_enterprise_feasible", "is_hyperscale_feasible", "feasibility_status"]
    p[s1_cols].to_csv(gc.OUT_SUBSTATE_STAGE1, index=False)
    print(f"Stage 1: {p.is_enterprise_feasible.sum()}/{len(p)} enterprise-feasible, "
          f"{p.is_hyperscale_feasible.sum()} hyperscale-feasible")

    ranked = stage2(p)
    keep = s1_cols[:8] + ["feasibility_status", "is_hyperscale_feasible", "c1_basis", "is_pareto_optimal"] + \
        gc.OBJECTIVES + [c for c in ranked.columns if c.startswith(("topsis_", "rank_", "band_rank_"))]
    ranked[keep].to_csv(gc.OUT_SUBSTATE_STAGE2, index=False)
    print(f"Stage 2: {len(ranked)} ranked, {ranked.is_pareto_optimal.sum()} Pareto-optimal")

    bands = latitude_band_summary(p, ranked)
    bands.to_csv(gc.OUT_LAT_BAND_SUMMARY, index=False)
    print("\nLatitude bands:")
    print(bands[["lat_band", "districts", "enterprise_feasible", "hyperscale_feasible",
                 "mean_topsis_balanced", "top3_balanced"]].to_string(index=False))
    print("\nTop 15 (balanced):")
    print(ranked.head(15)[["rank_balanced", "district_name", "state_id", "latitude",
                           "topsis_balanced", "rank_ai_thermal_first", "is_pareto_optimal"]].to_string(index=False))
    write_checkpoint(p, ranked, bands)


if __name__ == "__main__":
    main()
