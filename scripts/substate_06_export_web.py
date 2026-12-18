#!/usr/bin/env python3
"""
Sub-State Step 6: Export for the web dashboard (src/district-siting.tsx)

Writes data/web/district_siting.json:
  projection  equirectangular params so the browser can place any (lat, lon), e.g. band lines
  districts   columnar {columns, rows}: simplified, pre-projected SVG path + every metric the page shows
  bands       latitude-band summary (clean/substate_latitude_band_summary.csv)
  markets, cables, benchmarks, latitude correlations, counts

Geometry: Douglas-Peucker on each ring (tolerance in degrees), rounded to 0.1 px:
keeps the bundle small enough to import statically, with no map library needed.

Run: .venv/bin/python scripts/substate_06_export_web.py
"""

import json
import math
import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_common as gc  # noqa: E402

OUT = "data/web/district_siting.json"
TOLERANCE_DEG = 0.025
WIDTH_PX = 1000.0
MIN_RING_AREA_DEG2 = 0.0004  # drop specks (tiny islets) that render below a pixel


def douglas_peucker(pts, tol):
    """Iterative Douglas-Peucker on an Nx2 array; keeps first and last point."""
    if len(pts) < 4:
        return pts
    keep = np.zeros(len(pts), dtype=bool)
    keep[0] = keep[-1] = True
    stack = [(0, len(pts) - 1)]
    while stack:
        s, e = stack.pop()
        if e <= s + 1:
            continue
        a, b = pts[s], pts[e]
        seg = pts[s + 1:e]
        ab = b - a
        n = math.hypot(*ab)
        d = (np.abs(ab[0] * (seg[:, 1] - a[1]) - ab[1] * (seg[:, 0] - a[0])) / n) if n > 0 \
            else np.hypot(*(seg - a).T)
        i = int(np.argmax(d))
        if d[i] > tol:
            keep[s + 1 + i] = True
            stack += [(s, s + 1 + i), (s + 1 + i, e)]
    return pts[keep]


def main():
    props, geoms = gc.load_district_polygons()
    dim = pd.read_csv(gc.OUT_DIM_DISTRICT)

    # projection bounds from all rings
    allpts = np.vstack([r for g in geoms for rings in gc._rings(g) for r in rings[:1]])
    lon_min, lat_min = allpts.min(axis=0)
    lon_max, lat_max = allpts.max(axis=0)
    cos_phi = math.cos(math.radians((lat_min + lat_max) / 2))
    k = WIDTH_PX / ((lon_max - lon_min) * cos_phi)
    height = (lat_max - lat_min) * k

    def proj(lon, lat):
        return (lon - lon_min) * cos_phi * k, (lat_max - lat) * k

    paths = []
    for g in geoms:
        rings_all = [ring for rings in gc._rings(g) for ring in rings]
        areas = [abs(gc._ring_area_centroid(r)[0]) for r in rings_all]
        biggest = int(np.argmax(areas)) if areas else -1
        parts = []
        for i, ring in enumerate(rings_all):
            if areas[i] < MIN_RING_AREA_DEG2 and i != biggest:
                continue
            # tiny districts (e.g. Mahe, Yanam) get a finer tolerance so they keep a shape
            tol = TOLERANCE_DEG if areas[i] > 0.05 else TOLERANCE_DEG / 10
            simp = douglas_peucker(ring, tol)
            if len(simp) < 4:
                simp = ring
            x, y = proj(simp[:, 0], simp[:, 1])
            parts.append("M" + "L".join(f"{xi:.1f} {yi:.1f}" for xi, yi in zip(x, y)) + "Z")
        paths.append("".join(parts))
    dim["path"] = [paths[i] for i in dim["poly_idx"]]

    panel = pd.read_csv(gc.OUT_DISTRICT_PANEL)
    s1 = pd.read_csv(gc.OUT_SUBSTATE_STAGE1)
    s2 = pd.read_csv(gc.OUT_SUBSTATE_STAGE2)
    ml = pd.read_csv(gc.OUT_SUBSTATE_ML) if os.path.exists(gc.OUT_SUBSTATE_ML) else pd.DataFrame({"district_id": []})

    panel_cols = ["district_id", "region", "pue_proxy", "free_cooling_hours", "design_wetbulb_c",
                  "t2m_hottest_month_c", "t2m_annual_c", "ghi_kwh_m2_day", "elevation_m",
                  "pv_optimal_tilt_deg", "gw_latest_depth_mbgl", "gw_trend_2015_25_mbgl_per_yr",
                  "gw_imputed", "ehv_mva_within_100km", "dist_nearest_400kv_km",
                  "dist_nearest_dc_market_km", "dist_nearest_cable_landing_km", "dc_count_in_district"]
    s1_cols = ["district_id", "c1_grid_viable", "c1_basis", "c2_renewable_viable", "c3_water_viable",
               "c4_grid_connected", "c5_site_climate_viable", "is_enterprise_feasible",
               "is_hyperscale_feasible", "feasibility_status"]
    s2_cols = ["district_id", "is_pareto_optimal"] + gc.OBJECTIVES + \
        [c for c in s2.columns if c.startswith(("topsis_", "rank_", "band_rank_"))]
    ml_cols = [c for c in ["district_id", "ml_propensity_oof", "hybrid_siting_score", "hybrid_rank",
                           "tier", "is_whitespace"] if c in ml.columns]

    df = (dim[["district_id", "district_name", "state_id", "state_name", "latitude", "longitude",
               "lat_band", "path"]]
          .merge(panel[[c for c in panel_cols if c in panel]], on="district_id", how="left")
          .merge(s1[s1_cols], on="district_id", how="left")
          .merge(s2[s2_cols], on="district_id", how="left")
          .merge(ml[ml_cols], on="district_id", how="left"))

    def clean(v):
        if isinstance(v, (float, np.floating)):
            if np.isnan(v):
                return None
            return round(float(v), 4)
        if isinstance(v, (np.integer,)):
            return int(v)
        return v

    # columnar: key names once, not once per district (~4x smaller bundle)
    districts = {"columns": list(df.columns),
                 "rows": [[clean(v) for v in r] for r in df.itertuples(index=False)]}

    bands = pd.read_csv(gc.OUT_LAT_BAND_SUMMARY)
    markets = pd.read_csv(gc.OUT_MARKET_GEOCODED)[["market", "state_id", "data_center_count", "latitude", "longitude"]]
    cables = pd.read_csv(gc.CABLE_LANDINGS)[["landing_site", "latitude", "longitude"]]
    bench = pd.read_csv(gc.OUT_SUBSTATE_ML_BENCH) if os.path.exists(gc.OUT_SUBSTATE_ML_BENCH) else pd.DataFrame()

    corr_cols = ["free_cooling_hours", "pue_proxy", "t2m_annual_c", "t2m_hottest_month_c",
                 "design_wetbulb_c", "ghi_kwh_m2_day", "elevation_m"]
    corr = {c: round(float(panel[["latitude", c]].corr(method="spearman").iloc[0, 1]), 3)
            for c in corr_cols if c in panel}

    payload = {
        "generated_from": "scripts/run_substate_pipeline.py",
        "projection": {"lon_min": lon_min, "lat_max": lat_max, "cos_phi": cos_phi, "k": k,
                       "width": WIDTH_PX, "height": height, "lat_min": lat_min, "lon_max": lon_max},
        "band_edges": [15.0, 23.0, 30.0],
        "objectives": gc.OBJECTIVES,
        "archetypes": list(gc.ARCHETYPES.keys()),
        "counts": {
            "districts": len(df),
            "enterprise_feasible": int(df["is_enterprise_feasible"].fillna(0).sum()),
            "hyperscale_feasible": int(df["is_hyperscale_feasible"].fillna(0).sum()),
            "pareto_optimal": int(df["is_pareto_optimal"].fillna(0).sum()),
            "whitespace": int(df["is_whitespace"].fillna(0).sum()) if "is_whitespace" in df else 0,
        },
        "latitude_correlations": corr,
        "bands": [{k: clean(v) for k, v in r.items()} for r in bands.to_dict("records")],
        "markets": [{k: clean(v) for k, v in r.items()} for r in markets.to_dict("records")],
        "cables": [{k: clean(v) for k, v in r.items()} for r in cables.to_dict("records")],
        "ml_benchmarks": [{k: clean(v) for k, v in r.items()} for r in bench.to_dict("records")],
        "districts": districts,
    }
    os.makedirs(os.path.dirname(OUT), exist_ok=True)
    with open(OUT, "w") as f:
        json.dump(payload, f, separators=(",", ":"))
    print(f"Saved {OUT} ({os.path.getsize(OUT) / 1e6:.2f} MB, {len(df)} districts)")


if __name__ == "__main__":
    main()
