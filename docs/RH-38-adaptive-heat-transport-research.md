# RH-38 — Adaptive heat transport distance: research and feasibility decision

**HeatHarvest | Ploiești pilot | 26 November 2026**  
**Decision: NO-GO for automatic facility-specific radius adjustment; conditional GO for a separate scenario-based research prototype.**

## 1. Objective and scope

RH-38 evaluates whether public information supports a scientifically and economically defensible transport distance. It is a research deliverable, not an implementation of a heat supply model. Related tasks: RH-12, RH-16, RH-17 and RH-23; coordinate evidence integration with RH-28, RH-29, RH-31 and RH-34.

Retain the current 10 km geographic screening baseline and existing manual filters. Do not change the GIS matching, RH-39 publication extent, ranking or satellite analysis. A geographic match is not an engineering or commercial feasibility finding. Consumer matching uses point-based Haversine distance; RH-39 site matching uses minimum polygon-to-facility-footprint distance in the published pilot. Neither is a pipe route.

A **technical distance** depends on delivering the required heat at the required temperature and flow. An **economic distance** depends on the costs and benefits of a particular source–sink connection. Both depend on the actual connection points and route, not just a facility centre. The 10 km threshold is not a proven upper bound on either.

## 2. Evidence collection and quality

Search scope: operator pages and reports, public environmental permits, municipal heating documentation, European industrial datasets and peer-reviewed transport literature. This is a targeted public-source review, not an exhaustive industrial energy audit.

Evidence classes in the companion CSV: `operator_reported` (operator's reported metric), `official_historical` (documented equipment or historical parameter), `historical_dataset_field` (published field, potentially inconclusive), `modelled_historical` (historical process-based estimate), `derived_from_model` (unit conversion), and `not_identified`. Blank values are unknown, not zero. A reliable document does not make its data current or suitable for estimating exportable heat.

| Pilot facility | Public evidence | Critical missing inputs |
|---|---|---|
| plo_001 Petrobrazi | 4.5 million t/year refinery capacity [1]; historical modelled heat estimates [8] | Current recoverable external power, actual export temperature, flow and hourly availability |
| plo_002 Petrom Brazi CCPP | 860 MW electric installed; 4.7 TWh net electricity in 2025 [2–3]; 2012 permit describes 2 × 735 MW thermal gas turbines and heat recovery boilers [4] | Recoverable residual heat after combined-cycle operation, temperature/flow, operating profile and electricity opportunity cost |
| plo_003 CET Brazi | 2024 municipal documentation describes 26 MW electric gas turbine and 36.1 MW thermal recovery boiler, 1.255 MW thermal engine, 100 Gcal/h hot-water boiler and steam at 205°C, 17 bar, 38 t/h [5] | Surplus after existing heating obligations, available operating hours, connection conditions and network capacity |
| plo_004 Petrotel-Lukoil | 2015 permit: steam networks at 6, 16 and 35 bar; 6-bar transport capacity 60 t/h and condensate recovery [6]; historical modelled potential [8] | Current operating status and exportable heat, temperature, flow and availability. Historical steam supply is not surplus. |
| plo_005 Vega | 2025 feedstock ~395,000 t, energy intensity 2.42 GJ/t [7]; historical modelled potential [8] | Current process-specific recovery opportunity, useful export temperature, power and profile |

The evidence provides context for all five sites but does not establish present recoverable export power or a compatible demand profile for any of them. The CCPP's electric output and thermal input are different metrics; subtraction does not measure exportable waste heat. CET Brazi's thermal capacity is not uncommitted heat. Annual refinery consumption cannot be treated as annual waste heat. Operating history does not guarantee future availability.

## 3. European dataset investigation

### 3.1 Hotmaps

The original industrial CSV [9] contains Petrobrazi (SiteID 1503), Petrotel (850) and Vega (4752). All three have blank production/fuel demand fields and zero in the total excess-heat field and its temperature bands. This is an inconclusive record, not evidence of a physically zero heat potential. No distinct record for either Brazi power plant was confirmed in this review. The Vega record lacks geometry in this Hotmaps file; its identity is matched by name and address. Emissions data refer to 2014. These records cannot supply a usable current heat export input.

### 3.2 sEEnergies D5.1

The user-downloaded `D5_1_Industry_Dataset_With_Demand_Data.csv` was parsed directly. It has 1842 rows and 29 columns, including 42 Romanian records. The source file SHA-256 is `bf67225547b562559b0bd8018f690dc41506d6ebe2681e6185dbac845aee76af`. A geographic check in the Ploiești pilot region (44.75–45.10° N, 25.80–26.30° E), plus name/address/ID matching, identifies the three refinery records and no separate CCPP or CET Brazi entry. The absence of a match does not imply absence of waste heat.

The D5.1 report [10], Table 3, distinguishes six alternative scenarios. The study's historical baseline (principally 2015) and publication date must be retained. `level_1_Tj`, `level_2_Tj`, `level_3_Tj` refer to the 25°C, 55°C and 95°C cooling thresholds; `_r` denotes maximum internal recovery. The values describe process-based annual estimates, not measured site-level export power. Do not add the alternative scenarios. The threshold is not an observed supply temperature. The public dataset is not a heat supply contract.

Values below were calculated directly from the provided file: 1 GWh = 3.6 TJ. Figures rounded to two decimals for readability; original values are retained in the evidence CSV.

| Facility / SiteId | Baseline 25°C | Baseline 55°C | Baseline 95°C | Max internal 25°C | Max internal 55°C | Max internal 95°C |
|---|---:|---:|---:|---:|---:|---:|
| Petrobrazi Refinery / 1503 | 538.46 | 168.06 | 123.69 | 481.24 | 129.46 | 87.32 |
| Petrotel-Lukoil Refinery / 850 | 660.38 | 206.11 | 151.69 | 590.20 | 158.77 | 107.09 |
| Vega Refinery / 4752 | 45.10 | 14.04 | 10.32 | 40.74 | 10.96 | 7.39 |

Unit: GWh/year. Dividing annual energy by 8,760 hours yields an equivalent annual mean, **not** an instantaneous or contracted power. These values must not be automatically passed to a distance formula. Modelled fuel and electricity demand are not independent validation measurements. Site-level estimates may share process/sector assumptions.

## 4. Established transport methodology

Kavvadias & Quoilin (2018), Applied Energy 216, pp. 452–465 [11], use a techno-economic heat transmission model. Their empirical fit in equation (23) (p. 462) relates the maximum economic pipe distance to the square root of delivered heat power:

`L_max [km] = alpha * sqrt(Q_delivered [MW])`.

`alpha` has units km/sqrt(MW). Table 7 gives fitted coefficients for specific study conditions. This is a scenario-dependent approximation, not a universal physical relation or a validated local model. The paper's reference case (Table 6, p. 458) uses 40% capacity factor, 20-year lifetime, 12% discount rate, 30°C return, 15°C soil, 80 EUR/MWh wholesale electricity and 0.05 W/(m K) insulation conductivity, among other assumptions. Its central supply temperature is 100°C; sensitivity cases vary it. The authors caution against treating the methodology as a detailed assessment of a specific system.

| Heat selling price (EUR/MWh) | alpha at 50°C | alpha at 100°C | Illustrative L at 10 MW, 100°C (km) |
|---:|---:|---:|---:|
| 20 | 1.21 | 1.00 | 3.16 |
| 40 | 2.59 | 3.30 | 10.44 |
| 60 | 3.95 | 5.40 | 17.08 |
| 80 | 5.29 | 7.50 | 23.72 |

The examples are arithmetic sensitivity checks, not pilot facility estimates. A 10 MW illustrative heat delivery can produce a break-even estimate below or above the 10 km screening radius solely through changes in assumed heat value. Applying fitted curves outside their calibration domain, especially at small capacities, requires independent validation.

### 4.1 Thermal model for a future prototype

For a single-phase stream with approximately constant specific heat:

`Q_stream = m_dot * cp * (T_in - T_out)` (W, kg/s, J/(kg K), K).

For phase changes use `Q_stream = m_dot * (h_in - h_out)` with specific enthalpy in J/kg. Establish the exportable amount after internal recovery, minimum process temperatures, heat exchanger effectiveness and plant constraints. Do not count the same heat twice.

A simplified steady-state heat loss model is `Q_loss = q_pair * L_route`, with W/m of trench for the complete supply/return pair and route length in m. Actual loss depends on insulation, pipe geometry, soil, fluid temperatures and part-load operation. Check supply temperature at the consumer, not just total energy. For preliminary constant-loss cases, `Q_delivered = Q_export - Q_loss`, bounded by zero and the consumer's demand; assess the time-dependent overlap separately. If a heat pump is needed, model its electricity, COP, temperature lift and equipment cost explicitly.

### 4.2 Hydraulics and routing

For water transport, `m_dot = Q/(cp * (T_supply - T_return))`. Choose the pipe diameter using the required flow, velocity and pressure constraints. Darcy–Weisbach provides `delta_p = f*(L_pipe/D)*(rho*v^2/2)` plus local losses; sum supply and return and account for elevation/pressure constraints consistently for a closed loop. Pump input `P_pump = delta_p * V_dot / eta` (W). No double-counting of the pipe-pair costs or loss rates. Route through feasible corridors with land access, crossings, terrain, utilities and permitting; GIS proximity is only a screening input. Facility perimeter distance does not identify the actual heat extraction point.

### 4.3 Economics

For each candidate route and operating scenario, estimate annual delivered MWh using matched source availability and consumer demand. Evaluate `NPV = -CAPEX + sum((Revenue_t - OPEX_t)/(1+r)^t)`; include heat purchase/extraction, electricity opportunity cost where relevant, pumps, heat exchangers, insulation, civil works, permits, maintenance and backup supply. Compare against the consumer's alternative heat supply using consistent boundaries, currency/price year, discount rates and asset lifetimes. The maximum feasible route length is the longest tested route meeting technical constraints and nonnegative NPV under the stated scenario. Do not assume monotonicity if route costs vary discontinuously. Evaluate uncertainty and avoid presenting a single precise radius.

### 4.4 Public infrastructure benchmarks

Danish Energy Agency, Technology Data for Energy Transport [12], chapter 113, Table 11, p. 86, provides the following transmission references for 2025 (financial values in fixed 2020 EUR). The table explicitly uses trench length for a supply/return pair in unpaved areas.

| Capacity range | Indicative loss (% per trench km) |
|---|---:|
| 1–20 MW | 1.00 |
| 20–100 MW | 0.25 |
| Above 100 MW | 0.10 |

| Capacity range | Reference installed line cost (EUR/MW/m) |
|---|---:|
| 0–50 MW | 63 |
| 50–100 MW | 32 |
| 100–250 MW | 20 |
| 250–500 MW | 12 |

These are Danish planning benchmarks, not Romanian supplier quotations. Do not extrapolate indiscriminately, assume constant percentage losses under every operating condition or combine the benchmark with the fitted equation as though independent adjustments were validated. Obtain local quotations and site-specific engineering parameters; model separately the stations and costs not covered by the line estimate.

## 5. Input availability and validation requirements

| Input | Public-source status | Required validation before production use |
|---|---|---|
| Facility identity and coordinates | Available | Confirm connection point and operator |
| Production/electricity/energy context | Available in part | Confirm year, scope and units |
| Current recoverable export power, flow and temperature | Not confirmed for any pilot facility | Industrial stream measurements and heat balance, internal recovery and constraints |
| Available hours and temporal heat profile | Not confirmed | Metered time series, maintenance schedule, minimum loads, existing obligations |
| Consumer demand, temperature and profile | Categories and regional estimates only | Site survey, measured/load-design profile and commercial interest |
| Pipe diameter, insulation and loss coefficients | Public planning references | Engineer design, soil and operating conditions |
| Pumping, pressure and elevation | Generic methods and GIS context | Hydraulic design and pump curves |
| Actual route length and right-of-way | Geographic screening only | Survey, route and permitting feasibility |
| Investment, energy and heat prices | Generic benchmarks | Local offers, negotiated heat price and alternative supply costs |

The most meaningful future output is a connection-specific feasibility interval with explicit assumptions, not a uniform adaptive circle. Land suitability remains preliminary and independent of thermal feasibility. Landsat LST is evidence about surface temperature, not a fluid temperature, mass flow or exportable energy measurement. Neither LST nor energy consumption/emissions should be automatically mapped to recoverable heat or distance.

## 6. Proposed separate implementation and validation cases

A future scenario tool may accept user-provided heat power, temperatures, operating profile, demand, route length, pipe and pump assumptions and costs. Label outputs as conditional simulations, show uncertainty, and keep inputs separate from confirmed site evidence. Do not prefill unverified plant-specific power values as facts. Compare against the existing scenario feature before designing a separate module.

- **Reference calculation:** reproduce selected literature scenarios and verify units, break-even and sensitivity. Compare against the full source model within its applicable domain; the arithmetic table above is not a full reproduction.
- **CET Brazi:** use municipal district-heating documentation [5, 13] as a candidate engineering comparison. Obtain actual network segment lengths, flows, temperatures, losses and costs; existing network capacity and network-wide loss statistics cannot prove feasibility of a new connection.
- **Petrobrazi and Vega:** historical sEEnergies values provide contrasting context for hypothetical scenarios only; validate against measured external heat before making plant-specific predictions. Petrotel additionally needs operating-status confirmation.
- **Boundary tests:** zero export, incompatible source/consumer temperatures, no overlapping operation, insufficient flow, inaccessible route, zero or negative economics, missing inputs, and routes beyond the pilot extent. A tool must distinguish unavailable data from a genuine infeasible result.

No complete physical model has been implemented or validated with field measurements in RH-38. A separate Jira implementation decision requires team approval and validated inputs.

## 7. Recommendation and acceptance criteria

**NO-GO:** automatic facility-specific distance adjustment and replacement of the 10 km geographic baseline. **Conditional GO:** a separate transparent scenario-based prototype, with no plant-specific feasibility claim without measurements. Historical sEEnergies evidence may be considered for RH-31/RH-34 as a labelled model estimate after attribution and redistribution checks. No changes to operational ranking or map filters are required by RH-38.

| Acceptance criterion | Research outcome |
|---|---|
| Public energy sources investigated | Operator, government and European datasets reviewed for five facilities |
| Available and missing parameters documented | Facility table and companion CSV; no verified export parameters for any pilot |
| Credible methodology assessed | Kavvadias & Quoilin empirical fit and underlying transport economics; DEA benchmarks |
| Assumptions and limitations documented | Sections 4–6; no full engineering or economic validation |
| Geographic vs feasible distance explained | Section 1 |
| Go/no-go documented | No-go for automatic radius; conditional future prototype |
| No unsupported estimates introduced | Research files only; no runtime model or ranking changes |

## 8. Sources and reproducibility

The CSV is an evidence register, not a runtime data feed. Public source access is not automatic permission to redistribute. Confirm dataset license/attribution and source-specific terms before public release or serving records. The original sEEnergies download is not included here. Access limitations: Petrotel permit and D5.1 report text were available but page-image retrieval was not confirmed; the transport paper Tables 6 and 7 and DEA Table 11 were visually checked. No current full heat audit, local cost survey or operator confirmation was obtained. Report years for historical estimates are not measurement dates.

1. [OMV Petrom, Petrobrazi refinery overview](https://www.omvpetrom.com/en/about-us/what-we-do/refining-and-marketing/petrobrazi-refinery).
2. [OMV Petrom, Brazi power plant overview](https://www.omvpetrom.com/en/about-us/what-we-do/gas-and-power/brazi-power-plant).
3. [OMV, Annual Report 2025, Gas Marketing & Power (2026)](https://reports.omv.com/en/annual-report/2025/directors-report-management-review/energy/gas-marketing-power.html).
4. [ANPM, GHG permit 24/18.12.2012, A.3.1](https://www.mmediu.ro/app/webroot/uploads/files/OMV_Petrom_CCCC_Brazi.pdf).
5. [Ploiești HCL 291/2024, feasibility documentation](https://hcl.usr.ro/ploiesti/2024/h291).
6. [APM Prahova, Petrotel permit PH-10/10.08.2015, §8.2.2](https://www.petrotel.ro/docs/mediu/m03.pdf?dl=1).
7. [Rompetrol, Vega refinery overview, 2025 results](https://www.rompetrol.com/what-we-do/operations/refining-and-petrochemicals/vega).
8. [sEEnergies, D5.1 Industry Dataset With Demand Data (user CSV)](https://s-eenergies-open-data-euf.hub.arcgis.com/datasets/5e36c0af918040ed936b4e4c101f611d_0/about).
9. [Hotmaps, Industrial Database, CSV; SiteID 1503, 850, 4752](https://gitlab.com/hotmaps/industrial_sites/industrial_sites_Industrial_Database/-/raw/master/data/Industrial_Database.csv).
10. [sEEnergies, D5.1 Excess heat potentials of industrial sites in Europe (2020), Table 3; revised report](https://zenodo.org/records/4785411).
11. [Kavvadias, K. C. & Quoilin, S. (2018), Applied Energy 216, 452–465](https://doi.org/10.1016/j.apenergy.2018.02.080).
12. [Danish Energy Agency, Technology Data for Energy Transport, ch. 113, Table 11](https://ens.dk/media/6440/download).
13. [Ploiești HCL 8/2024, heating system documentation](https://hcl.usr.ro/ploiesti/2024/h8).
14. [Manz et al. (2021), Sustainability 13, 1439, process-based excess heat methodology](https://doi.org/10.3390/su13031439).

Original D5.1 report: https://www.seenergies.eu/wp-content/uploads/sites/25/2020/04/sEEnergies-WP5_D5.1-Excess_heat_potentials_of_industrial_sites_in_Europe.pdf

Open manuscript of transport study: https://orbi.uliege.be/bitstream/2268/226814/1/1-s2.0-S0306261918302058-main.pdf
