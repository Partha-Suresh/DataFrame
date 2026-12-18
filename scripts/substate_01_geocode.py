#!/usr/bin/env python3
"""
Sub-State Step 1: Geocoding / Coordinate Attachment

Attaches (latitude, longitude) and a common `district_id` key to every sub-state dataset,
using only files already in the repo (no external geocoding API):

  Districts   : raw/india.geojson polygons -> area-weighted centroid      -> clean/dim_district.csv
                (state outlines and duplicate polygons in that file are skipped)
  Groundwater : median lat/lon of the CGWB wells behind each district     -> clean/groundwater_geocoded.csv
                (well coordinates in raw/groundwater/*.csv), then
                point-in-polygon -> district_id. Handles post-2011 districts
                that have no polygon of their own.
  Substations : district_name -> district centroid (precision = 'district_centroid');
                optional exact points from data/geo/substation_coordinate_overrides.csv
                (columns: substation_name, latitude, longitude, source)  -> clean/fact_substation_geocoded.csv
  DC markets  : data/geo/market_coordinates.csv -> point-in-polygon       -> clean/fact_market_geocoded.csv

Every output carries `geocode_method` / `geocode_precision` so downstream stages
can tell an exact point from a district-centroid approximation.

Run from repo root:  .venv/bin/python scripts/substate_01_geocode.py
"""

import os
import sys

import numpy as np
import pandas as pd

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_common as gc  # noqa: E402


def build_dim_district():
    props, geoms = gc.load_district_polygons()
    states = pd.read_csv(gc.DIM_STATE)
    st_map = {gc.norm_name(n): sid for n, sid in zip(states.state_name, states.state_id)}

    # raw/india.geojson also carries 34 whole-STATE outlines (no district name) and duplicate
    # copies of Lakshadweep and Chandigarh. Keep only named, first-seen district polygons:
    # state outlines would otherwise be scored as giant "districts" and catch point lookups.
    rows, kept_geoms, seen, n_state, n_dup = [], [], set(), 0, 0
    for i, (p, g) in enumerate(zip(props.to_dict("records"), geoms)):
        name = p.get("district")
        if not isinstance(name, str) or not name.strip():
            n_state += 1
            continue
        key = (p.get("st_nm"), name)
        if key in seen:
            n_dup += 1
            continue
        seen.add(key)
        kept_geoms.append(g)
        lat, lon, area = gc.polygon_centroid_area(g)
        rows.append({
            "poly_idx": i,
            "district_name": p.get("district"),
            "state_name": p.get("st_nm"),
            "state_id": st_map.get(gc.norm_name(p.get("st_nm"))),
            "census_dt_code": p.get("dt_code"),
            "polygon_vintage": p.get("year"),
            "latitude": lat,
            "longitude": lon,
            "area_km2": area,
        })
    dim = pd.DataFrame(rows)
    dim["district_id"] = dim["state_id"].fillna("IN-XX") + "-D" + dim["poly_idx"].astype(str).str.zfill(3)
    dim["lat_band"] = gc.latitude_band(dim["latitude"])
    dim["name_key"] = dim["district_name"].map(gc.norm_name)

    print(f"  dropped {n_state} state-outline features and {n_dup} duplicate district polygons")
    unmapped = dim["state_id"].isna().sum()
    if unmapped:
        print(f"  WARNING: {unmapped} polygons have a state name not in dim_state.csv")
    return dim, kept_geoms  # kept_geoms[i] is the polygon of dim row i (poly_idx = original index)


def geocode_groundwater(dim, geoms):
    """Median well coordinates per groundwater district -> containing polygon."""
    print(f"Reading well coordinates from {gc.GW_WELLS_RAW} ...")
    wells = pd.read_csv(gc.GW_WELLS_RAW, usecols=["State", "District", "Latitude", "Longitude"])
    wells = wells.dropna(subset=["Latitude", "Longitude"])
    # Guard against swapped / out-of-India coordinates
    ok = wells["Latitude"].between(6, 38) & wells["Longitude"].between(68, 98)
    wells = wells[ok]
    gwpts = (wells.groupby(["State", "District"])
             .agg(gw_latitude=("Latitude", "median"), gw_longitude=("Longitude", "median"),
                  gw_well_records=("Latitude", "size"))
             .reset_index()
             .rename(columns={"State": "State_Standard", "District": "District_Standard"}))

    gw = pd.read_csv(gc.GW_FEATURES)[["State_Standard", "District_Standard"]]
    gw = gw.merge(gwpts, on=["State_Standard", "District_Standard"], how="left")

    # 1) name match within state (exact spelling of polygon), 2) point-in-polygon on well median
    dim_key = dim.assign(st_key=dim.state_name.map(gc.norm_name))
    name_lookup = {(s, d): did for s, d, did in zip(dim_key.st_key, dim_key.name_key, dim_key.district_id)}
    gw["st_key"] = gw["State_Standard"].map(gc.norm_name)
    gw["d_key"] = gw["District_Standard"].map(gc.norm_name)
    gw["district_id"] = [name_lookup.get((s, d)) for s, d in zip(gw.st_key, gw.d_key)]
    gw["geocode_method"] = np.where(gw["district_id"].notna(), "name_match", None)

    need = gw["district_id"].isna() & gw["gw_latitude"].notna()
    poly = gc.points_to_polygons(gw.loc[need, "gw_latitude"], gw.loc[need, "gw_longitude"], geoms)
    ids = np.where(poly >= 0, dim["district_id"].values[np.clip(poly, 0, None)], None)
    gw.loc[need, "district_id"] = ids
    gw.loc[need & gw["district_id"].notna(), "geocode_method"] = "well_median_point_in_polygon"
    gw["geocode_method"] = gw["geocode_method"].fillna("unmatched")
    return gw.drop(columns=["st_key", "d_key"])


def geocode_substations(dim):
    sub = pd.read_csv(gc.SUBSTATIONS)
    lookup = {(s, k): (did, la, lo) for s, k, did, la, lo in
              zip(dim.state_id, dim.name_key, dim.district_id, dim.latitude, dim.longitude)}
    hits = [lookup.get((s, gc.norm_name(d))) if pd.notna(d) else None
            for s, d in zip(sub.state_id, sub.district_name)]
    sub["district_id"] = [h[0] if h else None for h in hits]
    sub["latitude"] = [h[1] if h else np.nan for h in hits]
    sub["longitude"] = [h[2] if h else np.nan for h in hits]
    sub["geocode_precision"] = np.where(sub["district_id"].notna(), "district_centroid", "none")

    if os.path.exists(gc.SUBSTATION_COORD_OVERRIDES):
        ov = pd.read_csv(gc.SUBSTATION_COORD_OVERRIDES)
        ov = ov.drop_duplicates("substation_name").set_index("substation_name")
        m = sub["substation_name"].isin(ov.index)
        sub.loc[m, "latitude"] = sub.loc[m, "substation_name"].map(ov["latitude"])
        sub.loc[m, "longitude"] = sub.loc[m, "substation_name"].map(ov["longitude"])
        sub.loc[m, "geocode_precision"] = "exact_point"
        print(f"  Applied {m.sum()} exact substation coordinates from overrides file.")
    return sub


def geocode_markets(dim, geoms):
    mk = pd.read_csv(gc.MARKETS).merge(pd.read_csv(gc.MARKET_COORDS), on="market", how="left")
    missing = mk["latitude"].isna()
    if missing.any():
        print(f"  WARNING: no coordinates for markets: {mk.loc[missing, 'market'].tolist()}")
    poly = gc.points_to_polygons(mk["latitude"].fillna(0), mk["longitude"].fillna(0), geoms)
    mk["district_id"] = np.where(poly >= 0, dim["district_id"].values[np.clip(poly, 0, None)], None)
    return mk


def main():
    print("=" * 78)
    print("SUB-STATE STEP 1: GEOCODING")
    print("=" * 78)
    dim, geoms = build_dim_district()
    gw = geocode_groundwater(dim, geoms)
    sub = geocode_substations(dim)
    mk = geocode_markets(dim, geoms)

    os.makedirs("clean", exist_ok=True)
    dim.drop(columns=["name_key"]).to_csv(gc.OUT_DIM_DISTRICT, index=False)
    gw.to_csv(gc.OUT_GW_GEOCODED, index=False)
    sub.to_csv(gc.OUT_SUB_GEOCODED, index=False)
    mk.to_csv(gc.OUT_MARKET_GEOCODED, index=False)

    # ---- Coverage report -------------------------------------------------
    ehv = sub[sub["high_voltage_kv"] >= 220]
    located = ehv["geocode_precision"] != "none"
    print(f"\nDistricts            : {len(dim)} polygons, lat {dim.latitude.min():.2f}..{dim.latitude.max():.2f} N")
    print("Latitude bands       :", dim["lat_band"].value_counts().sort_index().to_dict())
    print(f"Groundwater districts: {len(gw)}  ->", gw["geocode_method"].value_counts().to_dict())
    print(f"Substations          : {located.sum()}/{len(ehv)} EHV records located "
          f"({ehv.loc[located, 'capacity_mva'].sum() / ehv['capacity_mva'].sum():.1%} of MVA)")
    print("  by voltage (share of MVA located):")
    for v, g in ehv.groupby("voltage_class"):
        loc = g["geocode_precision"] != "none"
        print(f"    {v:<11} {g.loc[loc, 'capacity_mva'].sum() / max(g['capacity_mva'].sum(), 1):6.1%}  ({loc.sum()}/{len(g)} records)")
    print(f"DC markets           : {mk['district_id'].notna().sum()}/{len(mk)} placed in a district polygon")
    print(f"\nSaved {gc.OUT_DIM_DISTRICT}, {gc.OUT_GW_GEOCODED}, {gc.OUT_SUB_GEOCODED}, {gc.OUT_MARKET_GEOCODED}")


if __name__ == "__main__":
    main()
