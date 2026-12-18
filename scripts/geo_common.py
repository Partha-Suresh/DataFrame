"""
scripts/geo_common.py

Shared helpers for the latitude-aware sub-state (district-level) siting extension.
Pure numpy/pandas: no geopandas/shapely dependency, so it runs in the existing .venv.

Contents:
  - Paths and tunable constants (thresholds, archetype weights) in one place
  - Name normalisation for district/state joins
  - Polygon centroid / area and vectorised point-in-polygon for GeoJSON features
  - Haversine distance matrices
  - Latitude band classification
  - Solar geometry from latitude alone (extraterrestrial irradiance, optimal tilt)
  - min-max, Pareto dominance and TOPSIS shared by the sub-state Stage 1-3 scripts
"""

import json
import re

import numpy as np
import pandas as pd

# ----------------------------------------------------------------------------
# Paths
# ----------------------------------------------------------------------------
DISTRICT_GEOJSON = "raw/india.geojson"            # 724 districts (+34 state outlines, 2 duplicates: skipped)
GW_WELLS_RAW = "raw/groundwater/Pre-monsoon_WL_1994-2025.csv"
DIM_STATE = "clean/dim_state.csv"
GW_FEATURES = "clean/groundwater_features_final.csv"
SUBSTATIONS = "clean/fact_substation_cleaned.csv"
MARKETS = "clean/fact_market_datacentres.csv"
MASTER_STATE_PANEL = "clean/master_state_siting_panel.csv"
STATE_STAGE1 = "clean/stage1_feasibility_results.csv"

# Hand-curated reference points (editable inputs, not derived outputs)
MARKET_COORDS = "data/geo/market_coordinates.csv"
CABLE_LANDINGS = "data/geo/cable_landing_stations.csv"
SUBSTATION_COORD_OVERRIDES = "data/geo/substation_coordinate_overrides.csv"  # optional

NASA_POWER_CACHE_DIR = "data/cache/nasa_power"

# Outputs
OUT_DIM_DISTRICT = "clean/dim_district.csv"
OUT_GW_GEOCODED = "clean/groundwater_geocoded.csv"
OUT_SUB_GEOCODED = "clean/fact_substation_geocoded.csv"
OUT_MARKET_GEOCODED = "clean/fact_market_geocoded.csv"
OUT_CLIMATE = "clean/fact_district_climate.csv"
OUT_DISTRICT_PANEL = "clean/master_district_siting_panel.csv"
OUT_SUBSTATE_STAGE1 = "clean/substate_stage1_feasibility.csv"
OUT_SUBSTATE_STAGE2 = "clean/substate_stage2_ranking.csv"
OUT_LAT_BAND_SUMMARY = "clean/substate_latitude_band_summary.csv"
OUT_SUBSTATE_ML = "clean/substate_ml_predictions.csv"
OUT_SUBSTATE_ML_BENCH = "clean/substate_ml_benchmarks.csv"

# ----------------------------------------------------------------------------
# Latitude bands (user-specified zoning of India, ~6.7N to ~37N)
# ----------------------------------------------------------------------------
LAT_BAND_EDGES = [-np.inf, 15.0, 23.0, 30.0, np.inf]
LAT_BAND_LABELS = [
    "B1: <15N Southern Peninsular",
    "B2: 15-23N Central/Deccan",
    "B3: 23-30N Indo-Gangetic/Desert",
    "B4: >=30N Himalayan/Northern",
]
TROPIC_OF_CANCER_DEG = 23.44

# ----------------------------------------------------------------------------
# Cooling model assumptions (ASHRAE TC 9.9 A1 envelope; calibrate against real PUEs)
# ----------------------------------------------------------------------------
COOLING = {
    "airside_full_econ_max_db_c": 18.0,     # dry-bulb at/below which outside air alone cools the hall
    "airside_partial_econ_max_db_c": 24.0,  # partial economisation band (counted at 50%)
    "evap_effectiveness": 0.85,             # direct evaporative cooler saturation effectiveness
    "supply_air_limit_c": 27.0,             # ASHRAE recommended upper inlet temperature
    "max_supply_dewpoint_c": 17.0,         # ASHRAE A1 allowable dew-point ceiling for outside air
    "evap_max_wetbulb_c": 19.0,             # above this, direct evaporative supply air is too humid
    "wb_diurnal_damping": 0.35,             # wet-bulb swings ~1/3 of dry-bulb diurnal range
    "cdh_base_c": 18.0,                     # base temperature for cooling degree hours
    # PUE proxy = floor + overhead * mechanical_fraction * (1 + lift_per_10c * mean_excess/10)
    "pue_floor": 1.12,
    "pue_mech_overhead": 0.38,
    "pue_lift_per_10c": 0.30,
}
PV_PERFORMANCE_RATIO = 0.78  # typical fixed-tilt utility PV in India

# ----------------------------------------------------------------------------
# Sub-state Stage 1 thresholds (all editable)
# ----------------------------------------------------------------------------
FEASIBILITY = {
    "ehv_search_radius_km": 100.0,      # C1: radius for "reachable" EHV substation capacity
    "min_ehv_mva_in_radius": 1000.0,    # C1 enterprise
    "hyperscale_radius_km": 75.0,       # hyperscale: needs a 400 kV+ node within this distance
    "hyperscale_min_mva_in_radius": 5000.0,
    "min_ghi_kwh_m2_day": 4.5,          # C2 local solar resource floor (PPA/on-site viability)
    "max_gw_depth_mbgl": 40.0,          # C3 groundwater: latest pre-monsoon depth
    "max_gw_trend_mbgl_per_yr": 0.50,   # C3 groundwater: 2015-25 deepening slope
    "max_elevation_m": 2000.0,          # C5 constructability / logistics
    "max_design_wetbulb_c": 30.0,       # C5 thermal: cooling plant sizing becomes uneconomic beyond this
    "islands": ["IN-AN", "IN-LD"],      # C4 non-synchronous grids
}

# Stage 2 objectives and archetype weights (6 objectives; climate is new)
OBJECTIVES = [
    "score_grid", "score_renewable", "score_water",
    "score_land_affordability", "score_connectivity", "score_climate",
]
ARCHETYPES = {
    #                      grid  re    water land  conn  climate
    "balanced":           [0.18, 0.17, 0.17, 0.16, 0.16, 0.16],
    "green_hyperscale":   [0.30, 0.30, 0.12, 0.08, 0.05, 0.15],
    "cost_optimized":     [0.22, 0.12, 0.18, 0.30, 0.05, 0.13],
    "market_first":       [0.22, 0.10, 0.12, 0.08, 0.38, 0.10],
    "ai_thermal_first":   [0.25, 0.15, 0.15, 0.05, 0.10, 0.30],  # high-density AI: PUE/WUE dominates
}


# ----------------------------------------------------------------------------
# Name normalisation
# ----------------------------------------------------------------------------
_ALIASES = {
    # groundwater / substation spelling -> census polygon spelling (normalised keys)
    "kaimurbhabua": "kaimur",
    "pashchimchamparan": "westchamparan",
    "purbichamparan": "eastchamparan",
    "kamrupmetro": "kamrupmetropolitan",
    "marigaon": "morigaon",
    "southandamans": "southandaman",
    "pondicherry": "puducherry",
    "ananthapuramu": "anantapur",
    "ysr": "ysrkadapa",
    "kheri": "lakhimpurkheri",
    "mahrajganj": "maharajganj",
    "sripottisriramulunellore": "nellore",
}


def norm_name(s):
    """Lower-case alphabetic key used for every district/state join."""
    k = re.sub(r"[^a-z]", "", str(s).lower())
    return _ALIASES.get(k, k)


# ----------------------------------------------------------------------------
# GeoJSON polygon geometry
# ----------------------------------------------------------------------------
def _rings(geometry):
    """Yield exterior rings (as Nx2 lon/lat arrays) of a Polygon/MultiPolygon."""
    t = geometry["type"]
    coords = geometry["coordinates"]
    polys = [coords] if t == "Polygon" else coords if t == "MultiPolygon" else []
    for poly in polys:
        yield [np.asarray(r, dtype=float)[:, :2] for r in poly]  # [exterior, *holes]


def _ring_area_centroid(ring):
    """Signed planar area and centroid of a lon/lat ring (shoelace)."""
    x, y = ring[:, 0], ring[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    cross = x * y1 - x1 * y
    a = cross.sum() / 2.0
    if abs(a) < 1e-15:
        return 0.0, x.mean(), y.mean()
    cx = ((x + x1) * cross).sum() / (6 * a)
    cy = ((y + y1) * cross).sum() / (6 * a)
    return a, cx, cy


def polygon_centroid_area(geometry):
    """
    Area-weighted centroid (lat, lon) and approximate area in km2 for a GeoJSON geometry.
    Uses an equirectangular projection at the feature's latitude: <1% area error at district scale.
    """
    tot_a, sx, sy = 0.0, 0.0, 0.0
    for rings in _rings(geometry):
        for i, ring in enumerate(rings):
            a, cx, cy = _ring_area_centroid(ring)
            a = abs(a) * (1 if i == 0 else -1)  # holes subtract
            tot_a += a
            sx += a * cx
            sy += a * cy
    if tot_a == 0:
        return np.nan, np.nan, np.nan
    lon, lat = sx / tot_a, sy / tot_a
    km_per_deg = 111.32
    area_km2 = tot_a * km_per_deg**2 * np.cos(np.radians(lat))
    return lat, lon, area_km2


def load_district_polygons(path=DISTRICT_GEOJSON):
    """Return (properties DataFrame, list of geometries) from the district GeoJSON."""
    with open(path) as f:
        gj = json.load(f)
    props = pd.DataFrame([ft["properties"] for ft in gj["features"]])
    geoms = [ft["geometry"] for ft in gj["features"]]
    return props, geoms


def _points_in_ring(px, py, ring):
    """Vectorised even-odd ray casting for many points against one ring."""
    x, y = ring[:, 0], ring[:, 1]
    x1, y1 = np.roll(x, -1), np.roll(y, -1)
    inside = np.zeros(len(px), dtype=bool)
    for xa, ya, xb, yb in zip(x, y, x1, y1):
        cond = (ya > py) != (yb > py)
        if not cond.any():
            continue
        xint = (xb - xa) * (py[cond] - ya) / (yb - ya + 1e-300) + xa
        flip = np.zeros(len(px), dtype=bool)
        flip[cond] = px[cond] < xint
        inside ^= flip
    return inside


def points_to_polygons(lats, lons, geometries):
    """
    Assign each (lat, lon) point to the index of the polygon containing it (-1 if none).
    Bounding-box prefilter keeps this fast enough for ~10^3 points x ~10^3 polygons.
    """
    lats = np.asarray(lats, dtype=float)
    lons = np.asarray(lons, dtype=float)
    out = np.full(len(lats), -1, dtype=int)
    for gi, geom in enumerate(geometries):
        for rings in _rings(geom):
            ext = rings[0]
            bb = (lons >= ext[:, 0].min()) & (lons <= ext[:, 0].max()) & \
                 (lats >= ext[:, 1].min()) & (lats <= ext[:, 1].max()) & (out == -1)
            if not bb.any():
                continue
            idx = np.where(bb)[0]
            ins = _points_in_ring(lons[idx], lats[idx], ext)
            for hole in rings[1:]:
                ins &= ~_points_in_ring(lons[idx], lats[idx], hole)
            out[idx[ins]] = gi
    return out


# ----------------------------------------------------------------------------
# Distances
# ----------------------------------------------------------------------------
EARTH_RADIUS_KM = 6371.0088


def haversine_matrix(lat1, lon1, lat2, lon2):
    """Great-circle distance (km) between every point in set 1 (rows) and set 2 (cols)."""
    p1, l1 = np.radians(np.asarray(lat1))[:, None], np.radians(np.asarray(lon1))[:, None]
    p2, l2 = np.radians(np.asarray(lat2))[None, :], np.radians(np.asarray(lon2))[None, :]
    a = np.sin((p2 - p1) / 2) ** 2 + np.cos(p1) * np.cos(p2) * np.sin((l2 - l1) / 2) ** 2
    return 2 * EARTH_RADIUS_KM * np.arcsin(np.sqrt(np.clip(a, 0, 1)))


# ----------------------------------------------------------------------------
# Latitude features
# ----------------------------------------------------------------------------
def latitude_band(lat):
    return pd.cut(pd.Series(lat), bins=LAT_BAND_EDGES, labels=LAT_BAND_LABELS, right=False).astype(str).values


def extraterrestrial_daily_kwh_m2(lat_deg, day_of_year):
    """
    Daily extraterrestrial irradiation on a horizontal plane, H0 (kWh/m2/day).
    Duffie & Beckman, Solar Engineering of Thermal Processes, eq. 1.10.3.
    Depends only on latitude and date: the 'pure geometry' ceiling for solar yield.
    """
    phi = np.radians(np.asarray(lat_deg, dtype=float))[..., None]
    n = np.asarray(day_of_year, dtype=float)[None, ...]
    gsc = 1367.0  # W/m2
    decl = np.radians(23.45) * np.sin(2 * np.pi * (284 + n) / 365)
    ws = np.arccos(np.clip(-np.tan(phi) * np.tan(decl), -1, 1))
    e0 = 1 + 0.033 * np.cos(2 * np.pi * n / 365)
    h0 = (24 * 3600 * gsc / np.pi) * e0 * (
        np.cos(phi) * np.cos(decl) * np.sin(ws) + ws * np.sin(phi) * np.sin(decl)
    )
    return h0 / 3.6e6


def solar_geometry_features(lat_deg):
    """Latitude-only solar geometry features for an array of latitudes."""
    lat = np.asarray(lat_deg, dtype=float)
    days = np.arange(1, 366)
    h0 = extraterrestrial_daily_kwh_m2(lat, days)              # (n_points, 365)
    month_idx = pd.to_datetime(days - 1, unit="D", origin="2025-01-01").month.values
    monthly = np.stack([h0[:, month_idx == m].mean(axis=1) for m in range(1, 13)], axis=1)
    # Jacobson & Jadhav (2018), Solar Energy 169: optimal fixed tilt for the N hemisphere
    tilt = 1.3793 + lat * (1.2011 + lat * (-0.014404 + lat * 0.000080509))
    return pd.DataFrame({
        "lat_abs_from_tropic_deg": np.abs(lat - TROPIC_OF_CANCER_DEG),
        "solar_h0_annual_kwh_m2_day": h0.mean(axis=1),
        "solar_h0_seasonality_ratio": monthly.min(axis=1) / monthly.max(axis=1),  # 1 = flat year
        "solar_noon_elev_winter_deg": 90.0 - lat - 23.44,
        "solar_noon_elev_summer_deg": np.minimum(90.0, 90.0 - lat + 23.44),
        "pv_optimal_tilt_deg": tilt,
    })


# ----------------------------------------------------------------------------
# MCDA helpers (same maths as scripts/stage2_multiobjective_ranking.py)
# ----------------------------------------------------------------------------
def min_max(s):
    s = pd.Series(s, dtype=float)
    denom = s.max() - s.min()
    return (s - s.min()) / denom if denom > 0 else pd.Series(np.zeros(len(s)), index=s.index)


def pareto_mask(scores):
    """Non-dominated rows of an (n, d) maximisation matrix. O(n^2 d), fine for ~10^3 rows."""
    scores = np.asarray(scores, dtype=float)
    n = len(scores)
    dominated = np.zeros(n, dtype=bool)
    for i in range(n):
        ge = np.all(scores >= scores[i], axis=1)
        gt = np.any(scores > scores[i], axis=1)
        ge[i] = False
        dominated[i] = np.any(ge & gt)
    return ~dominated


def topsis(scores, weights):
    """Weighted Euclidean TOPSIS against ideal (1,...,1) and anti-ideal (0,...,0)."""
    w = np.asarray(weights, dtype=float)
    w = w / w.sum()
    s = np.asarray(scores, dtype=float)
    d_pos = np.sqrt((w * (s - 1.0) ** 2).sum(axis=1))
    d_neg = np.sqrt((w * s**2).sum(axis=1))
    return d_neg / (d_pos + d_neg)


def md_table(df, floatfmt="{:.2f}", index=False):
    """Minimal DataFrame -> GitHub markdown table (avoids the optional `tabulate` dependency)."""
    d = df.reset_index() if index else df
    fmt = lambda v: floatfmt.format(v) if isinstance(v, (float, np.floating)) else str(v)  # noqa: E731
    lines = ["| " + " | ".join(map(str, d.columns)) + " |",
             "| " + " | ".join("---" for _ in d.columns) + " |"]
    lines += ["| " + " | ".join(fmt(v) for v in row) + " |" for row in d.itertuples(index=False)]
    return "\n".join(lines)
