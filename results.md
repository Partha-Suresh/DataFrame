# Data Frame: A Hybrid Geospatial AI/ML and Decision Framework for Data Center Siting in India
## Technical Results & Content Update for Review Presentation


---


## 1. Executive Summary & Architecture Overview


The framework advances data center site selection in India from descriptive exploratory data analysis (EDA) into a multi-tiered engineering and predictive decision pipeline across all 36 States and Union Territories:


1. **Feature Engineering & Panel Integration:** Built a canonical 36 State/UT × 60 Feature panel integrating transmission substations, renewable potential, hydrology, land economics, and existing market presence.
2. **Stage 1 (Hard Feasibility Gates):** Screened out non-viable locations using 4 non-negotiable physical constraints (Grid, Renewable scale, Water security, Synchronous mainland connection).
3. **Stage 2 (Multi-Objective Optimization):** Evaluated trade-offs among viable locations using Pareto Dominance (10-state efficient frontier) and TOPSIS across 4 strategic archetypes.
4. **Stage 3 (Predictive Modeling — ML vs. DL vs. Ensemble):** Implemented, cross-validated, and benchmarked Machine Learning (Random Forest, XGBoost, LightGBM), Deep Learning (Deep MLP Neural Network), and a Hybrid Super-Learner Ensemble to predict continuous Siting Suitability (0–100) and rank candidate regions.


---


## 2. Bulk Power Grid & Substation Feature Integration


**Dataset:** 2,846 Extra High Voltage (EHV) substations extracted and geotagged across India.
**Standardization:** 100% mapped to ISO canonical state keys (state_id).
**Total Mapped Transformation Capacity:** 660,780 MVA across national, state, and private utilities.
**Voltage Classification:** Categorized into 765 kV+, 400 kV, and 220 kV tiers.
**Top Grid States by Total Capacity:**
  - Maharashtra: 83,230 MVA (765 kV / 400 kV dominant)
  - Gujarat: 66,970 MVA
  - Uttar Pradesh: 64,745 MVA
  - Madhya Pradesh: 55,200 MVA
  - Rajasthan: 47,890 MVA


---


## 3. Stage 1: Hard Feasibility Screening Results


### The 4 Non-Negotiable Constraints:
**$C_1$ Bulk Grid Viability:** Total transformation capacity $\ge 1,000\text{ MVA}$ and maximum voltage $\ge 220\text{ kV}$.
**$C_2$ Renewable Energy Viability:** Installed RE $\ge 50\text{ MW}$ and expansion headroom ($\text{Potential} - \text{Installed}$) $> 0$.
**$C_3$ Water Security:** Total recorded waterbodies $> 500$ or non-depleting groundwater trend.
**$C_4$ Synchronous Mainland Connection:** Direct physical synchronous tie to the national grid (excludes off-grid island territories).
### Feasibility Screening Breakdown:
**Total States/UTs Evaluated:** 36
**Passed All Constraints (Feasible Pool):** **26 States/UTs**
  - **15 Hyperscale Feasible:** Capacity $> 10,000\text{ MVA}$ and RE $> 1,000\text{ MW}$
  - **11 Enterprise / Edge Feasible:** Viable for smaller $5 - 20\text{ MW}$ edge data centers
**Failed Hard Constraints (Infeasible Pool):** **10 States/UTs**
  - Failed $C_1$ (Grid <1,000 MVA or <220 kV): Chandigarh, D&N Haveli and Daman & Diu, Ladakh, Manipur, Mizoram, Nagaland.
  - Failed $C_1, C_2, C_4$ (Island / Off-grid / Sub-scale): Andaman & Nicobar Islands, Lakshadweep.
  - Failed $C_2$ (RE <50 MW or Negative Headroom): Delhi (RE headroom exhausted, dependent on external import).
  - Failed $C_1, C_2, C_3$ (Severe Water Deficit & Grid Scale): Puducherry.


---


## 4. Stage 2: Multi-Objective Pareto Frontier & TOPSIS Rankings


### The 10-State Pareto Efficient Frontier:
These states form the non-dominated Pareto frontier where no state can improve in one objective without sacrificing another:
1. **Maharashtra** (High grid capacity, existing DC ecosystem)
2. **Gujarat** (Balanced grid, heavy RE addition, industrial land availability)
3. **Tamil Nadu** (Subsea cable landings, high installed RE, balanced grid)
4. **Karnataka** (Tech ecosystem, high RE penetration, moderate land costs)
5. **Rajasthan** (Highest national RE headroom: >1M MW, solar leader, low land cost)
6. **Madhya Pradesh** (Central transit hub, massive grid expansion, low land cost, high waterbodies)
7. **Uttar Pradesh** (Extensive 765 kV grid corridors, water abundance)
8. **Telangana** (Rapidly growing tech core, active state policy incentives)
9. **Andhra Pradesh** (Long coastline, high RE potential, low industrial land rates)
10. **West Bengal** (Eastern gateway, surface water abundance, unconstrained grid capacity)


### TOPSIS Siting Ranks Across 4 Strategic Archetypes:


| State | Balanced Rank | Green Hyperscale Rank | Cost-Optimized Rank | Market-First Rank |
| :--- | :---: | :---: | :---: | :---: |
| **Maharashtra** | 1 | 4 | 7 | 1 |
| **Gujarat** | 2 | 2 | 3 | 4 |
| **Madhya Pradesh**| 3 | 3 | 1 | 9 |
| **Tamil Nadu** | 4 | 5 | 6 | 2 |
| **Rajasthan** | 5 | 1 | 2 | 8 |
| **Telangana** | 6 | 7 | 8 | 3 |
| **Karnataka** | 7 | 6 | 5 | 5 |
| **Uttar Pradesh** | 8 | 8 | 4 | 6 |
| **Chhattisgarh** | 9 | 10 | 9 | 14 |
| **Andhra Pradesh**| 10 | 9 | 10 | 10 |
| **West Bengal** | 11 | 12 | 11 | 7 |
| **Odisha** | 12 | 11 | 12 | 12 |
| **Bihar** | 13 | 14 | 13 | 15 |
| **Jharkhand** | 14 | 15 | 14 | 16 |
| **Haryana** | 15 | 16 | 15 | 11 |


---


## 5. Stage 3: Predictive Modeling Benchmark (ML vs. DL vs. Ensemble)


A unified prediction script was trained and evaluated on identical out-of-fold **5-Fold Cross-Validation** (with strict pipeline isolation to prevent data leakage).


### Out-of-Fold 5-Fold Cross-Validation Metrics:


| Model Architecture | Model Family | $R^2$ Score | RMSE | MAE | Pearson $r$ | Spearman Rank $\rho$ |
| :--- | :--- | :---: | :---: | :---: | :---: | :---: |
| **Ridge Baseline** | Linear Model | 0.6338 | 10.86 | 8.13 | 0.8641 | 0.9070 |
| **Deep Neural Net (MLP)** | **Deep Learning (DL)** | **0.8471** | **7.02** | **5.40** | **0.9257** | **0.8961** |
| **XGBoost Regressor** | **Machine Learning (ML)** | **0.8841** | **6.11** | **5.51** | **0.9447** | **0.9070** |
| **Random Forest Regressor** | **Machine Learning (ML)** | **0.9183** | **5.13** | **4.48** | **0.9649** | **0.9303** |
| **LightGBM Regressor** | **Machine Learning (ML)** | **0.9236** | **4.96** | **4.08** | **0.9618** | **0.9494** |
| **Hybrid Super-Learner** | **Ensemble (ML + DL)** | **0.9222** | **5.01** | **4.22** | **0.9634** | **0.9255** |


**Architecture Details:**
  - Deep MLP Neural Net: 3 hidden layers (64, 32, 16), ReLU activations, L-BFGS optimizer, $L_2$ regularization ($\alpha = 1.0$), standardized target scaling.
  - Random Forest: 150 trees, max depth = 5, bootstrap sampling.
  - XGBoost: 100 trees, max depth = 3, $\eta = 0.05$, subsample = 0.85, colsample = 0.85.
  - LightGBM: 100 trees, max depth = 3, min_child_samples = 3, $\eta = 0.05$.
  - Hybrid Ensemble: Blended weighted ensemble: $0.30 \times \text{RF} + 0.30 \times \text{XGB} + 0.20 \times \text{LGBM} + 0.20 \times \text{Deep MLP}$.


---


## 6. Feature Importance & Strategic Drivers


Quantified by mean feature importance across ensemble tree models:


| Rank | Feature Name | Strategic Pillar | RF Imp (%) | XGB Imp (%) | Mean Imp (%) |
| :---: | :--- | :--- | :---: | :---: | :---: |
| **1** | transformation_capacity_400kv_plus_mva | Bulk Transmission Infrastructure | 23.64% | 25.21% | **24.42%** |
| **2** | renewable_headroom_mw | Clean Energy Abatement Scale | 3.73% | 30.88% | **17.30%** |
| **3** | waterbody_count_total | Surface Water Cooling Security | 10.41% | 18.27% | **14.34%** |
| **4** | large_waterbodies_count ($\ge 100\text{ ha}$) | Industrial Water Reservoir Availability | 17.08% | 7.27% | **12.17%** |
| **5** | area_km2 | Land Scalability & Campus Expansion | 18.44% | 1.04% | **9.74%** |
| **6** | substation_count_400kv | High-Voltage Bulk Grid Nodes | 3.41% | 3.92% | **3.67%** |
| **7** | capacity_added_last_5yr_mva | Grid Modernization Pace | 2.54% | 2.72% | **2.63%** |
| **8** | substation_count_total | Regional Substation Density | 2.95% | 1.96% | **2.46%** |


---


## 7. Final Siting Suitability Rankings & Tier Classifications


Top 15 ranked states generated by the unified predictive pipeline:


| Rank | State | Region | Hybrid (ML+DL) Score | Deep MLP (DL) | XGBoost (ML) | Random Forest | TOPSIS Benchmark | Suitability Classification Tier |
| :---: | :--- | :--- | :---: | :---: | :---: | :---: | :---: | :--- |
| **1** | **Maharashtra** | Western | **72.41** | 73.45 | 72.33 | 72.30 | 74.8 | **Tier-1: National Hyperscale Core** |
| **2** | **Gujarat** | Western | **70.01** | 69.67 | 70.78 | 68.89 | 71.2 | **Tier-1: National Hyperscale Core** |
| **3** | **Tamil Nadu** | Southern | **69.16** | 69.69 | 69.46 | 68.32 | 69.7 | **Tier-1: National Hyperscale Core** |
| **4** | **Madhya Pradesh**| Central | **68.69** | 67.19 | 69.71 | 67.90 | 70.2 | **Tier-1: National Hyperscale Core** |
| **5** | **Rajasthan** | Northern | **67.97** | 69.75 | 67.66 | 67.14 | 67.9 | **Tier-1: National Hyperscale Core** |
| **6** | **Karnataka** | Southern | **66.39** | 66.53 | 66.19 | 66.50 | 66.2 | **Tier-1: National Hyperscale Core** |
| **7** | **Uttar Pradesh** | Northern | **65.44** | 66.49 | 65.13 | 65.38 | 65.0 | **Tier-1: National Hyperscale Core** |
| **8** | **Telangana** | Southern | **64.85** | 60.36 | 66.75 | 64.71 | 66.9 | **Tier-2: Regional Growth Core** |
| **9** | **Chhattisgarh** | Central | **61.28** | 59.35 | 62.16 | 61.34 | 62.4 | **Tier-2: Regional Growth Core** |
| **10** | **Andhra Pradesh**| Southern | **60.68** | 62.21 | 59.00 | 62.46 | 58.9 | **Tier-2: Regional Growth Core** |
| **11** | **West Bengal** | Eastern | **57.83** | 59.62 | 57.44 | 57.32 | 57.9 | **Tier-2: Regional Growth Core** |
| **12** | **Odisha** | Eastern | **57.24** | 58.13 | 56.73 | 57.37 | 56.8 | **Tier-2: Regional Growth Core** |
| **13** | **Bihar** | Eastern | **55.60** | 57.53 | 54.59 | 55.93 | 54.6 | **Tier-2: Regional Growth Core** |
| **14** | **Jharkhand** | Eastern | **46.11** | 42.09 | 47.54 | 46.29 | 47.5 | **Tier-3: Edge & Distributed Siting** |
| **15** | **Haryana** | Northern | **45.57** | 44.54 | 46.65 | 44.60 | 46.5 | **Tier-3: Edge & Distributed Siting** |


---


## 8. Slide-by-Slide PPT Update Suggestions


### Slide A: Substation & Grid Infrastructure Integration
**Header:** Engineering Application: 2,846 Substation Geo-Tagging & Capacity Profiling
**Key Bullets:**
  - Integrated 2,846 EHV substations ($220\text{ kV}$, $400\text{ kV}$, $765\text{ kV}+$) totaling $660,780\text{ MVA}$ across India.
  - Linked transmission grid capacity directly to state-level administrative boundaries.
  - Identified top grid corridors in Maharashtra ($83.2\text{k MVA}$), Gujarat ($67.0\text{k MVA}$), and Uttar Pradesh ($64.7\text{k MVA}$).


### Slide B: Stage 1 — Engineering Feasibility Screening
**Header:** Stage 1: Hard Infrastructure Constraints & Feasibility Screening
**Key Bullets:**
  - Formulated 4 hard physical gates: $C_1$ (Grid $\ge 1,000\text{ MVA}$ & $\ge 220\text{ kV}$), $C_2$ (RE $\ge 50\text{ MW}$ & Headroom $> 0$), $C_3$ (Surface water $> 500$ bodies), $C_4$ (Mainland synchronous connection).
  - Out of 36 States/UTs: **26 Qualified** (15 Hyperscale, 11 Edge/Enterprise), **10 Eliminated** (due to grid isolation, island status, or zero RE headroom).


### Slide C: Stage 2 — Multi-Objective Pareto Frontier & Sensitivity
**Header:** Stage 2: Pareto Efficiency & TOPSIS Siting Ranks
**Key Bullets:**
  - Identified the **10-State Pareto Efficient Frontier** where multi-objective trade-offs are optimized.
  - Demonstrated sensitivity analysis across 4 personas: Green Hyperscale (Rajasthan leads), Cost-Optimized (Madhya Pradesh leads), and Market-First (Maharashtra leads).


### Slide D: Stage 3 — ML vs Deep Learning Predictive Benchmarking
**Header:** Stage 3: Unified ML, Deep Learning & Hybrid Ensemble Modeling
**Key Bullets:**
  - Evaluated on strict out-of-fold 5-Fold Cross-Validation.
  - Tree-based models (LightGBM $R^2 = 0.924$, Random Forest $R^2 = 0.918$) and the Hybrid Super-Learner ($R^2 = 0.922$, Spearman $\rho = 0.926$) demonstrate high rank-order stability.
  - Deep Learning MLP achieves strong non-linear fit ($R^2 = 0.847$, Pearson $r = 0.926$) using L-BFGS optimization.


### Slide E: Decision Drivers & Final State Classification Tiers
**Header:** Siting Decision Drivers & Final National Siting Classification
**Key Bullets:**
  - **Key Drivers:** Bulk $400\text{ kV}+$ capacity ($24.4\%$), RE headroom ($17.3\%$), and surface water cooling security ($26.5\%$) represent $>68\%$ of siting influence.
  - **Key Finding:** While coastal hubs (Maharashtra, TN) lead on legacy connectivity, central/inland states (**Madhya Pradesh, Rajasthan, Gujarat**) emerge as Tier-1 powerhouses for next-generation, land-rich, green hyperscale AI clusters.