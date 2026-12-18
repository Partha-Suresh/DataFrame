#!/usr/bin/env python3
"""
Sub-State Step 2: Latitude-Driven Climate, Cooling & Solar Features

For every district centroid in clean/dim_district.csv:

  A. Pure latitude geometry (no data needed)  -> geo_common.solar_geometry_features
     extraterrestrial irradiance H0, seasonality, winter/summer noon sun elevation,
     optimal fixed PV tilt, distance from the Tropic of Cancer.

  B. Measured climatology from NASA POWER (MERRA-2 / CERES, ~0.5 deg grid, 2001-2020 normals)
     https://power.larc.nasa.gov/api/temporal/climatology/point
     Requests are de-duplicated to POWER grid cells and cached as JSON in data/cache/nasa_power/,
     so a re-run is offline. --offline skips the fetch and writes only block A.

  C. Derived cooling physics from monthly normals (T2M, T2M_RANGE, T2MWET, T2MDEW):
     a synthetic 24 h diurnal profile per month (cosine, peak 15:00) gives 8,760 hours from which:
       free_cooling_hours          airside economiser (DB <= 18 C full, 18-24 C half, dew point <= 17 C)
                                   or direct evaporative supply <= 27 C (85% effectiveness, WB <= 19 C)
       cooling_degree_hours_18c    sum of (DB - 18)+
       design_drybulb_c / design_wetbulb_c   hottest-hour monthly-normal values (NOT ASHRAE 0.4%)
       pue_proxy                   floor + overhead * mechanical_fraction * (1 + lift * excess/10)
       evap_depression_index_c     mean (DB - WB) over evaporative hours: water-use (WUE) driver
     All coefficients live in geo_common.COOLING and are assumptions to calibrate.

Output: clean/fact_district_climate.csv
Run:    .venv/bin/python scripts/substate_02_climate.py [--offline] [--limit N]
"""

import argparse
import json
import os
import sys
import time

import numpy as np
import pandas as pd
import urllib.error
import urllib.parse
import urllib.request

sys.path.insert(0, os.path.dirname(os.path.abspath(__file__)))
import geo_common as gc  # noqa: E402

POWER_URL = "https://power.larc.nasa.gov/api/temporal/climatology/point"
POWER_PARAMS = ["T2M", "T2M_RANGE", "T2MWET", "T2MDEW", "RH2M", "ALLSKY_SFC_SW_DWN",
                "CLRSKY_SFC_SW_DWN", "TOA_SW_DWN", "WS50M", "PRECTOTCORR"]
MONTHS = ["JAN", "FEB", "MAR", "APR", "MAY", "JUN", "JUL", "AUG", "SEP", "OCT", "NOV", "DEC"]
DAYS_IN_MONTH = np.array([31, 28, 31, 30, 31, 30, 31, 31, 30, 31, 30, 31])

# POWER meteorology grid is 0.5 deg lat x 0.625 deg lon: snap to cell centres to de-duplicate
LAT_STEP, LON_STEP = 0.5, 0.625


def snap(lat, lon):
    return round(round(lat / LAT_STEP) * LAT_STEP, 4), round(round(lon / LON_STEP) * LON_STEP, 4)


def fetch_power(lat, lon, retries=4):
    os.makedirs(gc.NASA_POWER_CACHE_DIR, exist_ok=True)
    path = os.path.join(gc.NASA_POWER_CACHE_DIR, f"{lat:.4f}_{lon:.4f}.json")
    if os.path.exists(path):
        with open(path) as f:
            return json.load(f)
    query = urllib.parse.urlencode({"parameters": ",".join(POWER_PARAMS), "community": "RE",
                                    "latitude": lat, "longitude": lon, "format": "JSON"})
    for attempt in range(retries):
        try:
            with urllib.request.urlopen(f"{POWER_URL}?{query}", timeout=90) as r:
                data = json.loads(r.read().decode("utf-8"))
            with open(path, "w") as f:
                json.dump(data, f)
            return data
        except urllib.error.HTTPError as e:
            if e.code in (429, 500, 502, 503, 504):
                time.sleep(5 * (attempt + 1))
                continue
            print(f"    POWER HTTP {e.code} at ({lat},{lon})")
            return None
        except (urllib.error.URLError, TimeoutError, json.JSONDecodeError) as e:
            print(f"    retry {attempt + 1} ({lat},{lon}): {e}")
            time.sleep(5 * (attempt + 1))
    return None


def cooling_features(t2m, t_range, t_wet, t_dew):
    """Hourly cooling physics reconstructed from 12 monthly normals."""
    c = gc.COOLING
    hours = np.arange(24)
    shape = np.cos(2 * np.pi * (hours - 15) / 24)                     # +1 at 15:00, -1 at 03:00
    db = t2m[:, None] + (t_range[:, None] / 2) * shape[None, :]        # (12, 24)
    wb = t_wet[:, None] + c["wb_diurnal_damping"] * (t_range[:, None] / 2) * shape[None, :]
    wb = np.minimum(wb, db)
    w = np.repeat(DAYS_IN_MONTH[:, None], 24, axis=1)                  # hours each cell represents

    # Outside air is only usable if it is dry enough (ASHRAE A1 dew-point ceiling);
    # dew point is near-constant through the day, so the monthly normal is used for all hours.
    dew_ok = (t_dew <= c["max_supply_dewpoint_c"])[:, None]
    full_air = (db <= c["airside_full_econ_max_db_c"]) & dew_ok
    part_air = (db > c["airside_full_econ_max_db_c"]) & (db <= c["airside_partial_econ_max_db_c"]) & dew_ok
    # Direct evaporative cooling saturates the air: only valid when outdoor wet-bulb is low.
    evap_supply = db - c["evap_effectiveness"] * (db - wb)
    evap_ok = (evap_supply <= c["supply_air_limit_c"]) & (wb <= c["evap_max_wetbulb_c"]) & ~full_air
    frac = np.where(full_air | evap_ok, 1.0, np.where(part_air, 0.5, 0.0))

    total = w.sum()  # 8,760
    free_h = (frac * w).sum()
    mech_frac = 1 - free_h / total
    excess = (np.maximum(0, db - c["supply_air_limit_c"]) * w).sum() / total
    pue = c["pue_floor"] + c["pue_mech_overhead"] * mech_frac * (1 + c["pue_lift_per_10c"] * excess / 10)
    evap_dep = ((db - wb) * w)[evap_ok].sum() / max(w[evap_ok].sum(), 1)

    return {
        "free_cooling_hours": free_h,
        "airside_econ_hours": ((full_air + 0.5 * part_air) * w).sum(),
        "evap_cooling_hours": (evap_ok * w).sum(),
        "mechanical_cooling_fraction": mech_frac,
        "cooling_degree_hours_18c": (np.maximum(0, db - c["cdh_base_c"]) * w).sum(),
        "hours_above_35c": ((db > 35) * w).sum(),
        "design_drybulb_c": db.max(),
        "design_wetbulb_c": wb.max(),
        "pue_proxy": pue,
        "evap_depression_index_c": evap_dep,
    }


def power_to_features(js):
    p = js["properties"]["parameter"]
    m = {k: np.array([p[k][mm] for mm in MONTHS], dtype=float) for k in POWER_PARAMS}
    ann = {k: float(p[k]["ANN"]) for k in POWER_PARAMS}
    feats = {
        "elevation_m": js["geometry"]["coordinates"][2],
        "t2m_annual_c": ann["T2M"],
        "t2m_hottest_month_c": m["T2M"].max(),
        "t2m_coldest_month_c": m["T2M"].min(),
        "t2m_diurnal_range_c": ann["T2M_RANGE"],
        "wetbulb_annual_c": ann["T2MWET"],
        "wetbulb_max_month_c": m["T2MWET"].max(),
        "dewpoint_annual_c": ann["T2MDEW"],
        "humid_months_dew_gt_17c": int((m["T2MDEW"] > gc.COOLING["max_supply_dewpoint_c"]).sum()),
        "rh_annual_pct": ann["RH2M"],
        "ghi_kwh_m2_day": ann["ALLSKY_SFC_SW_DWN"],
        "ghi_clearsky_kwh_m2_day": ann["CLRSKY_SFC_SW_DWN"],
        "clearness_index": ann["ALLSKY_SFC_SW_DWN"] / ann["TOA_SW_DWN"],
        "cloud_loss_fraction": 1 - ann["ALLSKY_SFC_SW_DWN"] / ann["CLRSKY_SFC_SW_DWN"],
        "ghi_monsoon_trough_ratio": m["ALLSKY_SFC_SW_DWN"].min() / ann["ALLSKY_SFC_SW_DWN"],
        "pv_yield_proxy_kwh_per_kwp": ann["ALLSKY_SFC_SW_DWN"] * 365 * gc.PV_PERFORMANCE_RATIO,
        "wind_speed_50m_ms": ann["WS50M"],
        "precip_mm_day": ann["PRECTOTCORR"],
    }
    feats.update(cooling_features(m["T2M"], m["T2M_RANGE"], m["T2MWET"], m["T2MDEW"]))
    return feats


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--offline", action="store_true", help="skip NASA POWER; latitude geometry only")
    ap.add_argument("--limit", type=int, default=None, help="fetch at most N new grid cells (testing)")
    ap.add_argument("--sleep", type=float, default=0.5, help="seconds between uncached requests")
    args = ap.parse_args()

    dim = pd.read_csv(gc.OUT_DIM_DISTRICT)
    out = dim[["district_id", "latitude", "longitude"]].copy()
    out = pd.concat([out, gc.solar_geometry_features(out["latitude"]).set_index(out.index)], axis=1)

    if not args.offline:
        cells = sorted({snap(a, o) for a, o in zip(dim.latitude, dim.longitude)})
        cached = sum(os.path.exists(os.path.join(gc.NASA_POWER_CACHE_DIR, f"{a:.4f}_{o:.4f}.json")) for a, o in cells)
        print(f"NASA POWER: {len(cells)} unique grid cells for {len(dim)} districts ({cached} cached)")
        feats, fetched = {}, 0
        if True:
            for i, (a, o) in enumerate(cells):
                is_cached = os.path.exists(os.path.join(gc.NASA_POWER_CACHE_DIR, f"{a:.4f}_{o:.4f}.json"))
                if not is_cached:
                    if args.limit is not None and fetched >= args.limit:
                        continue
                    fetched += 1
                    time.sleep(args.sleep)
                js = fetch_power(a, o)
                if js is not None:
                    try:
                        feats[(a, o)] = power_to_features(js)
                    except (KeyError, TypeError, ZeroDivisionError) as e:
                        print(f"    could not parse cell ({a},{o}): {e}")
                if (i + 1) % 50 == 0:
                    print(f"  {i + 1}/{len(cells)} cells processed")
        keys = [snap(a, o) for a, o in zip(dim.latitude, dim.longitude)]
        clim = pd.DataFrame([feats.get(k, {}) for k in keys], index=out.index)
        out = pd.concat([out, clim], axis=1)
        out["climate_source"] = np.where(clim.notna().any(axis=1), "nasa_power_climatology", "missing")
        print(f"Climate attached to {(out['climate_source'] != 'missing').sum()}/{len(out)} districts")

        # Is the 'higher latitude = cooler' premise true for India? Report, don't assume.
        ok = out["free_cooling_hours"].notna()
        if ok.sum() > 10:
            print("\nSpearman rho with latitude (all districts with climate data):")
            for col in ["t2m_annual_c", "t2m_hottest_month_c", "design_wetbulb_c",
                        "free_cooling_hours", "pue_proxy", "ghi_kwh_m2_day", "elevation_m"]:
                rho = out.loc[ok, ["latitude", col]].corr(method="spearman").iloc[0, 1]
                print(f"  {col:<28} {rho:+.2f}")
            rho_e = out.loc[ok, ["elevation_m", "free_cooling_hours"]].corr(method="spearman").iloc[0, 1]
            print(f"  (elevation vs free_cooling_hours: {rho_e:+.2f})")
    else:
        out["climate_source"] = "latitude_geometry_only"

    out.drop(columns=["latitude", "longitude"]).to_csv(gc.OUT_CLIMATE, index=False)
    print(f"\nSaved {gc.OUT_CLIMATE} ({len(out)} rows, {out.shape[1] - 2} feature columns)")


if __name__ == "__main__":
    main()
