# Latitude-Aware Sub-State Siting Extension

Extends the state-level pipeline (36 states → Stage 1 → Stage 2 → Stage 3) to **724 districts with
latitude/longitude**, and makes latitude an active input through measured climate, cooling physics and
solar geometry. The state pipeline is untouched; the district pipeline reads its outputs.

```
raw/india.geojson (724 districts)      ─┐
raw/groundwater/*.csv (well lat/lon)        ├─ 01 geocode ──► dim_district (centroid lat/lon, lat_band)
clean/fact_substation_cleaned.csv           │                 groundwater_geocoded / fact_substation_geocoded
data/geo/market_coordinates.csv             ┘                 fact_market_geocoded
NASA POWER climatology (cached) ──────────── 02 climate ──► fact_district_climate
master_state_siting_panel + stage1 ───────── 03 panel   ──► master_district_siting_panel (724 × ~80)
                                             04 stage 1+2 ─► substate_stage1_feasibility, substate_stage2_ranking,
                                                             substate_latitude_band_summary
                                             05 stage 3  ──► substate_ml_predictions (hybrid score, tiers)
```

Run: `.venv/bin/python scripts/run_substate_pipeline.py` (add `--offline` to skip the network).
Then `npm run dev` (or `npm run dashboard`) and open `#district-siting`. Step 6 writes
`data/web/district_siting.json`, which the page imports; `#district-siting/IN-TN` opens it filtered
to one state, and each state in the India rankings page links there.
All thresholds, weights and cooling coefficients are in [`scripts/geo_common.py`](../scripts/geo_common.py).

## 1. Spatial unit and geocoding

**Unit: district.** It is the finest level where groundwater, substations, markets and polygons all
exist. A regular lat/lon grid would add rows without adding information while substations are only
located to district level (see limitations). Swap in a 0.25° grid later by replacing `dim_district`
with grid cells: every later step only needs `district_id, latitude, longitude, area_km2, state_id`.

| Dataset | How it gets coordinates | Coverage |
|---|---|---|
| Districts | Area-weighted centroid of each polygon in `raw/india.geojson` (its 34 state outlines and 2 duplicate polygons are skipped) | 724 / 724 |
| Groundwater (`District_Standard`) | Name match to polygon; otherwise median of its CGWB wells' lat/lon → point-in-polygon. Covers post-2011 districts that have no polygon | 717 / 717 |
| Substations (`district_name`) | District centroid (`geocode_precision = district_centroid`); exact points from `data/geo/substation_coordinate_overrides.csv` take priority | 799 / 2,846 records, **~32% of EHV MVA** |
| DC markets (`market`) | City coordinates in `data/geo/market_coordinates.csv` → point-in-polygon | 34 / 34 |
| Cable landings | `data/geo/cable_landing_stations.csv` (5 sites; verify against submarinecablemap.com) | — |

## 2. Latitude-derived features

**A. Pure latitude geometry** (no data; Duffie & Beckman; Jacobson & Jadhav 2018)
`solar_h0_annual_kwh_m2_day` (extraterrestrial irradiance), `solar_h0_seasonality_ratio`,
`solar_noon_elev_winter_deg`, `pv_optimal_tilt_deg`, `lat_abs_from_tropic_deg`, `lat_band`.

**B. Measured climate at the district's lat/lon** (NASA POWER 2001–2020 normals, ~0.5° grid)
`elevation_m`, `t2m_annual_c`, `t2m_hottest_month_c`, `dewpoint_annual_c`, `wetbulb_max_month_c`,
`ghi_kwh_m2_day`, `clearness_index`, `cloud_loss_fraction`, `ghi_monsoon_trough_ratio`,
`pv_yield_proxy_kwh_per_kwp`, `wind_speed_50m_ms`, `precip_mm_day`.

**C. Cooling physics** (8,760 synthetic hours from monthly mean, diurnal range, wet-bulb, dew point)
- `free_cooling_hours`: outside air if dry-bulb ≤ 18 °C (18–24 °C counted half) and dew point ≤ 17 °C;
  direct evaporative if supply air ≤ 27 °C and wet-bulb ≤ 19 °C.
- `mechanical_cooling_fraction`, `cooling_degree_hours_18c`, `hours_above_35c`
- `design_drybulb_c`, `design_wetbulb_c`: hottest hour of the monthly normals. This is milder than the
  ASHRAE 0.4% design value, so use it for ranking, not for sizing plant.
- `pue_proxy = 1.12 + 0.38 · mech_fraction · (1 + 0.30 · excess/10)`: a heuristic. Calibrate the
  coefficients against reported PUEs from Indian facilities before quoting absolute values.
- `evap_depression_index_c`: mean (DB − WB) during evaporative hours, which drives water use (WUE).

**What latitude does and does not explain (measured, 724 districts, Spearman ρ with latitude).**
Free-cooling hours +0.85, PUE proxy −0.83, annual mean temperature −0.52, GHI −0.57; hottest-month
temperature +0.07, design wet-bulb +0.14. Northern districts gain from cool, dry winters, so annual
cooling energy falls with latitude. Peak summer heat, which sizes the cooling plant, does not fall:
the Indo-Gangetic plain is as hot in May–June as the south. Solar yield falls going north. So latitude
is a valid driver of operating energy (PUE) and a trade-off against solar, but not of peak design
conditions; elevation (ρ = +0.47 with free cooling) and dew point carry the rest.

**D. Proximity** (haversine; a district's own facilities sit at the mean intra-district distance ⅔·R)
`ehv_mva_within_{50,100,150}km`, `ehv400_mva_within_*`, `dist_nearest_ehv_km`,
`dist_nearest_400kv_km`, `grid_gravity_mva` (50 km exponential decay), `dist_nearest_dc_market_km`,
`dist_nearest_dc_hub_km` (markets with ≥10 DCs), `dc_count_within_150km`, `dist_nearest_cable_landing_km`.

**E. Inherited from the state** (prefix `st_`; no sub-state source yet)
RE headroom / installed / CAGR, land cost (only 12 states have benchmarks; the rest are regional-median
imputed), waterbody density, state MVA density, state Stage 1 flags.

## 3. Pipeline changes

**Stage 1 (district gates)**
| Gate | State version | District version |
|---|---|---|
| C1 grid | ≥1,000 MVA & ≥220 kV in state | ≥1,000 MVA *located* within 100 km, else inherits state C1 (`c1_basis` records which) |
| C2 renewable | headroom > 0, ≥50 MW | state gate **and** local GHI ≥ 4.5 kWh/m²/day |
| C3 water | state waterbodies / mean trend | district GW depth ≤ 40 mbgl **and** 2015–25 trend ≤ +0.5 m/yr |
| C4 grid sync | not AN/LD | same |
| C5 site/climate | — | elevation ≤ 2,000 m and design wet-bulb ≤ 30 °C (new) |
| Hyperscale | state MVA & headroom | located 400 kV+ node ≤ 75 km **and** ≥5,000 MVA within 100 km (no state fallback) |

**Stage 2 (6 objectives)**: grid, renewable, water and land as before, with local terms added;
ecosystem becomes **connectivity** (market distance, DC density, cable landing); **climate** is new
(PUE proxy, free-cooling hours, design wet-bulb). Pareto frontier plus TOPSIS under five archetypes
(new: `ai_thermal_first`, 30% climate weight), with ranks both national and **within each latitude band**.
With six objectives, many districts end up non-dominated, so use TOPSIS to choose and Pareto to screen.

**Stage 3 (new target, spatial CV).** The state Stage 3 regresses features onto TOPSIS, which is a
formula of those same features, so its R² mostly shows the formula can be rebuilt. The district
model instead predicts **where operators have actually built** (the 34 DC-market districts). The
features exclude market/DC-distance variables, which would leak the label. Validation is
leave-states-out (`GroupKFold` by state). Output: a market-revealed propensity, a hybrid score
`0.6·pct(TOPSIS) + 0.4·pct(propensity)`, Tiers 1–4, and **whitespace** flags (Tier-1, no DC yet).

## 4. Limitations and next steps (ordered by impact)

1. **Substation locations.** Only ~32% of EHV capacity is located, and only to district-centroid
   precision; most large 400/765 kV projects are unnamed by district. C1 therefore falls back to the
   state, and grid distances are biased against districts whose substations are unlocated. Fix: fill
   `data/geo/substation_coordinate_overrides.csv` from OpenStreetMap `power=substation` (Overpass) or a
   GeoNames place-name match restricted to the substation's state, then re-run.
2. **Land cost** exists for only 12 states and has no sub-state variation. A metro-distance premium or
   state circle-rate tables by district would differentiate it.
3. **Hazards** are missing: seismic zone, flood, cyclone (BMTPC Vulnerability Atlas) and heat-wave days.
4. **Labels** are 34 positives. Facility-level DC addresses (instead of market centroids) would sharpen
   Stage 3 and allow a count model.
5. **Cooling coefficients** are assumptions. Calibrate `pue_proxy` against published PUEs, and replace
   synthetic hours with POWER hourly data for the shortlisted districts.
