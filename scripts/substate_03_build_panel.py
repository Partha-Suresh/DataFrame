#!/usr/bin/env python3
"""
Sub-State Step 3: District Siting Panel (one row per district, with lat/lon)

Joins, onto clean/dim_district.csv (724 districts):

  Latitude & climate   clean/fact_district_climate.csv (step 2)
  Grid proximity       located EHV substations (step 1): MVA reachable within R km,
                       distance to nearest 220 kV+ and 400 kV+ node, distance-decay gravity
  Groundwater          district features from clean/groundwater_features_final.csv via the
                       step-1 district_id; districts without wells get inverse-distance
                       weighting (IDW) from the 3 nearest groundwater districts (flagged gw_imputed=1)
  Connectivity         distance to nearest DC market and cable landing, DC count within 150 km
  State-inherited      RE headroom/CAGR, land cost, waterbody density, state grid density,
                       state Stage 1 flags; these have no sub-state source yet and are marked `st_`

Output: clean/master_district_siting_panel.csv
Run:    .venv/bin/python scripts/substate_03_build_panel.py
"""

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_common as gc  # noqa: E402

RADII_KM = (50, 100, 150)
GRAVITY_DECAY_KM = 50.0


def intra_district_distance(area_km2):
    """Mean distance from centre to a random point in a disk of the district's area (2/3 R)."""
    return (2.0 / 3.0) * np.sqrt(np.asarray(area_km2) / np.pi)


def grid_proximity(dim, sub):
    ehv = sub[(sub["high_voltage_kv"] >= 220) & (sub["geocode_precision"] != "none")].copy()
    ehv["is_400_plus"] = (ehv["high_voltage_kv"] >= 400).astype(int)
    # Collapse records at the same point (centroid-precision substations share a point)
    nodes = (ehv.groupby(["latitude", "longitude"])
             .agg(mva=("capacity_mva", "sum"),
                  mva_400=("capacity_mva", lambda s: s[ehv.loc[s.index, "is_400_plus"] == 1].sum()),
                  n=("capacity_mva", "size"),
                  n_400=("is_400_plus", "sum"))
             .reset_index())
    d = gc.haversine_matrix(dim.latitude, dim.longitude, nodes.latitude, nodes.longitude)
    d = np.maximum(d, intra_district_distance(dim.area_km2.values)[:, None])

    out = pd.DataFrame(index=dim.index)
    for r in RADII_KM:
        within = d <= r
        out[f"ehv_mva_within_{r}km"] = (within * nodes.mva.values).sum(axis=1)
        out[f"ehv400_mva_within_{r}km"] = (within * nodes.mva_400.values).sum(axis=1)
    out["ehv_records_within_100km"] = ((d <= 100) * nodes.n.values).sum(axis=1)
    out["dist_nearest_ehv_km"] = d.min(axis=1)
    has400 = nodes.n_400.values > 0
    out["dist_nearest_400kv_km"] = d[:, has400].min(axis=1) if has400.any() else np.nan
    out["grid_gravity_mva"] = (nodes.mva.values * np.exp(-d / GRAVITY_DECAY_KM)).sum(axis=1)
    return out


def groundwater(dim, gw_geo):
    gw = pd.read_csv(gc.GW_FEATURES)
    gw = gw.merge(gw_geo[["State_Standard", "District_Standard", "district_id",
                          "gw_latitude", "gw_longitude"]],
                  on=["State_Standard", "District_Standard"], how="left")
    cols = {"GW_Latest_2025": "gw_latest_depth_mbgl",
            "GW_2015_2025_Mean": "gw_depth_mean_2015_25_mbgl",
            "GW_2015_2025_Trend": "gw_trend_2015_25_mbgl_per_yr",
            "GW_Recent_vs_Early_Change": "gw_recent_vs_early_change_mbgl"}
    agg = gw.dropna(subset=["district_id"]).groupby("district_id")[list(cols)].mean().rename(columns=cols)
    out = dim[["district_id"]].merge(agg, left_on="district_id", right_index=True, how="left")
    out["gw_imputed"] = out["gw_latest_depth_mbgl"].isna().astype(int)

    # IDW fill from the 3 nearest groundwater districts with data
    src = gw.dropna(subset=["gw_latitude", "GW_Latest_2025"])
    miss = out["gw_imputed"] == 1
    if miss.any() and len(src):
        d = gc.haversine_matrix(dim.loc[miss, "latitude"], dim.loc[miss, "longitude"],
                                src.gw_latitude, src.gw_longitude)
        k = np.argsort(d, axis=1)[:, :3]
        dk = np.take_along_axis(d, k, axis=1)
        w = 1.0 / np.maximum(dk, 1.0) ** 2
        for raw, new in cols.items():
            v = src[raw].values[k]
            ok = ~np.isnan(v)
            out.loc[miss, new] = (np.where(ok, v, 0) * w).sum(1) / np.maximum((w * ok).sum(1), 1e-12)
        out.loc[miss, "gw_nearest_source_km"] = dk[:, 0]
    return out.drop(columns=["district_id"])


def connectivity(dim, markets, cables):
    out = pd.DataFrame(index=dim.index)
    dm = gc.haversine_matrix(dim.latitude, dim.longitude, markets.latitude, markets.longitude)
    out["dist_nearest_dc_market_km"] = dm.min(axis=1)
    hubs = markets["data_center_count"].values >= 10
    out["dist_nearest_dc_hub_km"] = dm[:, hubs].min(axis=1)
    out["dc_count_within_150km"] = ((dm <= 150) * markets["data_center_count"].values).sum(axis=1)
    dc = gc.haversine_matrix(dim.latitude, dim.longitude, cables.latitude, cables.longitude)
    out["dist_nearest_cable_landing_km"] = dc.min(axis=1)
    # Existing facilities located in the district itself (used as the Stage 3 label)
    in_d = markets.groupby("district_id")["data_center_count"].sum()
    out["dc_count_in_district"] = dim["district_id"].map(in_d).fillna(0).astype(int).values
    return out


def state_inherited(dim):
    m = pd.read_csv(gc.MASTER_STATE_PANEL)
    s1 = pd.read_csv(gc.STATE_STAGE1)
    keep = {
        "region": "region",
        "renewable_headroom_mw": "st_renewable_headroom_mw",
        "total_re_mw": "st_total_re_mw",
        "re_capacity_cagr_pct": "st_re_cagr_pct",
        "waterbody_density_per_1000_km2": "st_waterbody_density_per_1000_km2",
        "mva_per_sq_km": "st_mva_per_sq_km",
        "transformation_capacity_total_mva": "st_transformation_capacity_mva",
        "land_cost_avg_rs_acre": "st_land_cost_avg_rs_acre",
        "gw_depletion_trend_mbgl_per_yr": "st_gw_trend_mbgl_per_yr",
    }
    st = m[["state_id"] + list(keep)].rename(columns=keep)
    # Land cost: only some states have benchmarks -> regional median, then national (as in Stage 2)
    st["st_land_cost_imputed"] = st["st_land_cost_avg_rs_acre"].isna().astype(int)
    st["st_land_cost_avg_rs_acre"] = (st["st_land_cost_avg_rs_acre"]
                                      .fillna(st.groupby("region")["st_land_cost_avg_rs_acre"].transform("median"))
                                      .fillna(st["st_land_cost_avg_rs_acre"].median()))
    st = st.merge(s1[["state_id", "c1_grid_viable", "c2_renewable_viable", "c3_water_viable",
                      "is_enterprise_feasible", "is_hyperscale_feasible"]]
                  .rename(columns=lambda c: c if c == "state_id" else f"st_{c}"),
                  on="state_id", how="left")
    return dim[["state_id"]].merge(st, on="state_id", how="left").drop(columns=["state_id"])


def main():
    print("=" * 78)
    print("SUB-STATE STEP 3: DISTRICT SITING PANEL")
    print("=" * 78)
    dim = pd.read_csv(gc.OUT_DIM_DISTRICT)
    sub = pd.read_csv(gc.OUT_SUB_GEOCODED)
    gw_geo = pd.read_csv(gc.OUT_GW_GEOCODED)
    markets = pd.read_csv(gc.OUT_MARKET_GEOCODED).dropna(subset=["latitude"])
    cables = pd.read_csv(gc.CABLE_LANDINGS)
    climate = pd.read_csv(gc.OUT_CLIMATE)

    base = dim[["district_id", "district_name", "state_id", "state_name", "latitude", "longitude",
                "area_km2", "lat_band", "polygon_vintage"]]
    panel = pd.concat([
        base.reset_index(drop=True),
        state_inherited(dim).reset_index(drop=True),
        grid_proximity(dim, sub).reset_index(drop=True),
        groundwater(dim, gw_geo).reset_index(drop=True),
        connectivity(dim, markets, cables).reset_index(drop=True),
    ], axis=1)
    panel = panel.merge(climate, on="district_id", how="left")

    # Districts whose POWER cell failed: copy the nearest district that has climate data
    if "pue_proxy" in panel:
        miss = panel["pue_proxy"].isna()
        # only the measured (POWER) columns; latitude-geometry columns exist for every row
        clim_cols = [c for c in climate.columns
                     if c != "district_id" and miss.any() and panel.loc[miss, c].isna().all()]
        clim_cols.append("climate_source")
        has = ~miss
        if miss.any() and has.any():
            d = gc.haversine_matrix(panel.loc[miss, "latitude"], panel.loc[miss, "longitude"],
                                    panel.loc[has, "latitude"], panel.loc[has, "longitude"])
            donor = panel.loc[has].index.values[d.argmin(axis=1)]
            panel.loc[miss, clim_cols] = panel.loc[donor, clim_cols].values
            panel.loc[miss, "climate_source"] = "nearest_district_fill"
        print(f"Climate source: {panel['climate_source'].value_counts().to_dict()}")
    else:
        print("WARNING: no NASA POWER climate columns (step 2 ran --offline); climate scores will be skipped.")

    panel.to_csv(gc.OUT_DISTRICT_PANEL, index=False)
    print(f"Saved {gc.OUT_DISTRICT_PANEL}: {panel.shape[0]} districts x {panel.shape[1]} columns")
    print(f"  groundwater imputed (IDW): {panel['gw_imputed'].sum()} districts")
    print(f"  districts with located EHV >= 1,000 MVA within 100 km: {(panel['ehv_mva_within_100km'] >= 1000).sum()}")
    print(f"  districts containing a DC market: {(panel['dc_count_in_district'] > 0).sum()}")


if __name__ == "__main__":
    main()
