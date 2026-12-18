# Sub-State (District) Stage 1-2 Siting Summary

- Districts evaluated: **724**
- Enterprise-feasible: **531**, hyperscale-feasible: **125**
- C1 basis among feasible: {'located_substations': 354, 'state_inherited': 177}
- Pareto-optimal districts (6 objectives): **225**

## Failure reasons

- FAIL: C2 RE/solar: 72
- FAIL: C3 groundwater: 35
- FAIL: C1 grid, C2 RE/solar: 21
- FAIL: C1 grid, C2 RE/solar, C5 elevation/wet-bulb: 12
- FAIL: C5 elevation/wet-bulb: 12
- FAIL: C1 grid: 11
- FAIL: C3 groundwater, C5 elevation/wet-bulb: 11
- FAIL: C1 grid, C3 groundwater: 9
- FAIL: C1 grid, C2 RE/solar, C4 island grid: 4
- FAIL: C2 RE/solar, C5 elevation/wet-bulb: 4
- FAIL: C2 RE/solar, C3 groundwater: 1
- FAIL: C2 RE/solar, C3 groundwater, C5 elevation/wet-bulb: 1

## Latitude bands

| lat_band | districts | enterprise_feasible | hyperscale_feasible | pareto_optimal | mean_pue_proxy | mean_free_cooling_hours | mean_design_wetbulb_c | mean_ghi_kwh_m2_day | mean_topsis_balanced | top3_balanced |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| B1: <15N Southern Peninsular | 81 | 76 | 2 | 23 | 1.48 | 869.27 | 26.88 | 5.36 | 0.47 | Bengaluru Urban (KA); Kolar (KA); Bengaluru Rural (KA) |
| B2: 15-23N Central/Deccan | 209 | 204 | 33 | 96 | 1.39 | 2891.61 | 27.69 | 5.16 | 0.49 | Pune (MH); Mumbai (MH); Indore (MP) |
| B3: 23-30N Indo-Gangetic/Desert | 366 | 222 | 84 | 96 | 1.33 | 4272.11 | 27.41 | 4.73 | 0.48 | Ujjain (MP); Bhopal (MP); Ratlam (MP) |
| B4: >=30N Himalayan/Northern | 68 | 29 | 6 | 10 | 1.22 | 6611.95 | 22.38 | 4.86 | 0.37 | S.A.S. Nagar (PB); Shimla (HP); Panchkula (HR) |

## Top 20 districts - balanced archetype

| rank_balanced | district_name | state_name | latitude | lat_band | feasibility_status | score_grid | score_renewable | score_water | score_land_affordability | score_connectivity | score_climate | topsis_balanced | is_pareto_optimal |
| --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- | --- |
| 1 | Pune | Maharashtra | 18.57 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.68 | 0.81 | 0.78 | 0.44 | 0.69 | 0.42 | 0.63 | 1 |
| 2 | Mumbai | Maharashtra | 19.09 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.68 | 0.69 | 0.93 | 0.44 | 1.00 | 0.18 | 0.62 | 1 |
| 3 | Indore | Madhya Pradesh | 22.71 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.72 | 0.68 | 0.57 | 1.00 | 0.43 | 0.40 | 0.62 | 1 |
| 4 | Bengaluru Urban | Karnataka | 12.95 | B1: <15N Southern Peninsular | PASS: Enterprise/Edge | 0.52 | 0.82 | 0.80 | 0.40 | 0.70 | 0.42 | 0.60 | 1 |
| 5 | Ujjain | Madhya Pradesh | 23.33 | B3: 23-30N Indo-Gangetic/Desert | PASS: Enterprise/Edge | 0.70 | 0.69 | 0.60 | 1.00 | 0.27 | 0.44 | 0.60 | 1 |
| 6 | Dhar | Madhya Pradesh | 22.50 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.62 | 0.68 | 0.74 | 1.00 | 0.28 | 0.39 | 0.60 | 1 |
| 7 | Bhopal | Madhya Pradesh | 23.47 | B3: 23-30N Indo-Gangetic/Desert | PASS: Enterprise/Edge | 0.65 | 0.64 | 0.64 | 1.00 | 0.28 | 0.43 | 0.59 | 1 |
| 8 | Kheda | Gujarat | 22.84 | B2: 15-23N Central/Deccan | PASS: Hyperscale | 0.73 | 0.82 | 0.78 | 0.52 | 0.41 | 0.31 | 0.59 | 1 |
| 9 | Ratlam | Madhya Pradesh | 23.50 | B3: 23-30N Indo-Gangetic/Desert | PASS: Enterprise/Edge | 0.61 | 0.69 | 0.69 | 1.00 | 0.24 | 0.43 | 0.59 | 1 |
| 10 | Hyderabad | Telangana | 17.39 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.81 | 0.63 | 0.60 | 0.52 | 0.66 | 0.33 | 0.59 | 1 |
| 11 | Vadodara | Gujarat | 22.24 | B2: 15-23N Central/Deccan | PASS: Hyperscale | 0.78 | 0.82 | 0.84 | 0.52 | 0.35 | 0.27 | 0.59 | 1 |
| 12 | Kolar | Karnataka | 13.14 | B1: <15N Southern Peninsular | PASS: Enterprise/Edge | 0.66 | 0.80 | 0.82 | 0.40 | 0.49 | 0.38 | 0.59 | 1 |
| 13 | Ahmedabad | Gujarat | 22.78 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.75 | 0.85 | 0.72 | 0.52 | 0.41 | 0.30 | 0.59 | 1 |
| 14 | Bengaluru Rural | Karnataka | 13.23 | B1: <15N Southern Peninsular | PASS: Enterprise/Edge | 0.52 | 0.82 | 0.84 | 0.40 | 0.54 | 0.42 | 0.58 | 1 |
| 15 | Ahmednagar | Maharashtra | 19.20 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.63 | 0.80 | 0.76 | 0.44 | 0.43 | 0.46 | 0.58 | 1 |
| 16 | Raipur | Chhattisgarh | 21.29 | B2: 15-23N Central/Deccan | PASS: Hyperscale | 0.75 | 0.48 | 0.72 | 1.00 | 0.31 | 0.32 | 0.58 | 1 |
| 17 | Botad | Gujarat | 22.11 | B2: 15-23N Central/Deccan | PASS: Enterprise/Edge | 0.69 | 0.86 | 0.84 | 0.52 | 0.34 | 0.28 | 0.58 | 1 |
| 18 | Chikkaballapura | Karnataka | 13.59 | B1: <15N Southern Peninsular | PASS: Enterprise/Edge | 0.53 | 0.81 | 0.92 | 0.40 | 0.48 | 0.39 | 0.58 | 1 |
| 19 | Ajmer | Rajasthan | 26.23 | B3: 23-30N Indo-Gangetic/Desert | PASS: Enterprise/Edge | 0.71 | 0.88 | 0.47 | 0.80 | 0.24 | 0.42 | 0.58 | 1 |
| 20 | Tonk | Rajasthan | 26.15 | B3: 23-30N Indo-Gangetic/Desert | PASS: Enterprise/Edge | 0.64 | 0.86 | 0.54 | 0.80 | 0.27 | 0.41 | 0.58 | 1 |

## Top 10 per archetype

| index | balanced | green_hyperscale | cost_optimized | market_first | ai_thermal_first |
| --- | --- | --- | --- | --- | --- |
| 1 | Pune / MH | Pune / MH | Indore / MP | Mumbai / MH | Pune / MH |
| 2 | Mumbai / MH | Vadodara / GJ | Ujjain / MP | Pune / MH | Ahmednagar / MH |
| 3 | Indore / MP | Pratapgarh / RJ | Dhar / MP | Chennai / TN | Bengaluru Urban / KA |
| 4 | Bengaluru Urban / KA | Ajmer / RJ | Morena / MP | Hyderabad / TG | Kolar / KA |
| 5 | Ujjain / MP | Kheda / GJ | Ratlam / MP | Bengaluru Urban / KA | Bengaluru Rural / KA |
| 6 | Dhar / MP | Ahmedabad / GJ | Bhopal / MP | Thane / MH | Indore / MP |
| 7 | Bhopal / MP | Bhilwara / RJ | Katni / MP | Raigad / MH | Kheda / GJ |
| 8 | Kheda / GJ | Botad / GJ | Bhind / MP | Medchal Malkajgiri / TG | Vadodara / GJ |
| 9 | Ratlam / MP | Indore / MP | Raipur / CT | Thiruvallur / TN | Ujjain / MP |
| 10 | Hyderabad / TG | Kolar / KA | Dhamtari / CT | Kolar / KA | Hyderabad / TG |
