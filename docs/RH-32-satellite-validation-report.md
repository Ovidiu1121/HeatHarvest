# RH-32 · Satellite evidence versus geographic-only screening

**Use Landsat as a separate research indicator for follow-up. Keep RH-17 as the geographic priority.** Across the five pilot sites, Landsat adds information about when a surface-temperature contrast is detectable and where its attribution is uncertain. It has no established predictive accuracy for heat availability, demand, or reuse feasibility. There are too few facilities and too few independent operational observations for that validation.

## Reproduction

From the repository root in Windows PowerShell, using the existing backend environment:

```powershell
.\backend\.venv\Scripts\python.exe -m processing.rh32_validation
.\backend\.venv\Scripts\python.exe -m unittest processing.test_rh32_validation -v
```

[study.json](../data/research/rh32_satellite_validation/study.json) holds unrounded results, input hashes, published RH-10 summaries, seasonal and winter-by-year statistics, and matching results. [temporal_observations.csv](../data/research/rh32_satellite_validation/temporal_observations.csv) retains 304 anomaly CSV rows for the case study, with dates, scene IDs, available UTC overpass times, inclusion flags and exclusion reasons. Temperature statistics use the values already exported by RH-10. The study runs offline against the repository and leaves the source publications intact.

## RH-17 geographic baseline

The study calls the backend's existing facility and RH-11 inventory loaders and its `match_consumers` function. The matcher uses a 10 km Haversine radius and scores the nearest identified consumer as `100 × max(0, 1 − distance_km / 10)`. Competition ranks use full precision and preserve exact ties. Missing scores remain null. The displayed numbers are rounded.

| Rank | Facility | Score | Nearest identified potential consumer | Distance (km) | Identified within 10 km |
| ---: | --- | ---: | --- | ---: | ---: |
| 1 | `plo_005` Vega Refinery | 93.14 | Complexul „Vega” · `osm_way_74662863` | 0.686 | 55 |
| 2 | `plo_004` Petrotel-Lukoil Refinery | 91.48 | S.C. UZTEL S.A. · `osm_way_883833058` | 0.852 | 50 |
| 3 | `plo_003` CET Brazi (Termo Ploiești) | 84.88 | Grain storage base · `osm_way_555937478` | 1.512 | 48 |
| 4 | `plo_002` Petrom Brazi Combined Cycle Power Plant | 76.30 | Grain storage base · `osm_way_555937478` | 2.370 | 47 |
| 5 | `plo_001` Petrobrazi Refinery | 76.06 | Grain storage base · `osm_way_555937478` | 2.394 | 46 |

The inventory is incomplete for every facility. All confidence scores are null because the loader supplies no verified coverage fraction. UZTEL has a confirmed location in the inventory, and the other nearest sites here are OSM-tagged. Location and proximity leave heat demand, suitability and pipeline routing unresolved. Scores use the live RH-17 calculation and omit the stored placeholders.

## Independent RH-10 Landsat evidence

These are the published Landsat 8/9 summaries. The contrast is the facility AOI p99 LST minus the built-up reference p99 LST on the same scene. Frequency is the share of usable scenes flagged by RH-10 at its existing +1 °C threshold. The nominal thermal resolution is about 100 m for all sites, distributed on a 30 m product grid. The study reconciles each published count, mean and frequency against the underlying anomaly CSV within the precision of the exports and verifies that each usable scene has a usable upstream observation.

| Facility | Published usable period, inclusive | Usable | Mean p99 contrast (°C) | Anomaly frequency | RH-10 confidence |
| --- | --- | ---: | ---: | ---: | --- |
| Petrobrazi | 2023-03-18 to 2026-11-13 | 147 | +0.29 | 24.5% | Low |
| Brazi CCPP | 2023-03-17 to 2026-11-13 | 142 | −2.53 | 6.3% | Low |
| CET Brazi | 2023-03-18 to 2026-10-11 | 137 | −2.12 | 2.2% | Low |
| Petrotel | 2023-02-13 to 2025-09-30 | 102 | −1.53 | 10.8% | Low |
| Vega | 2023-02-13 to 2026-11-13 | 150 | −2.13 | 0.0% | Low |

Each seasonal cell gives mean p99 contrast in °C and the number of usable observations from the published period. Seasonal frequencies and month distributions are in `study.json`.

| Facility | Winter | Spring | Summer | Autumn |
| --- | ---: | ---: | ---: | ---: |
| Petrobrazi | +1.29 (11) | +0.38 (31) | +0.47 (65) | −0.34 (40) |
| Brazi CCPP | +2.24 (9) | −2.66 (32) | −3.18 (65) | −2.45 (36) |
| CET Brazi | −0.76 (9) | −1.31 (30) | −2.31 (66) | −2.85 (32) |
| Petrotel | +1.12 (15) | −2.40 (20) | −2.53 (43) | −0.67 (24) |
| Vega | −1.18 (20) | −2.83 (31) | −2.75 (59) | −1.14 (40) |

- **Petrobrazi** ranks fifth geographically and has a recurring winter signal. Eight of 11 winter observations meet the threshold. Means were positive in the winters ending 2024, 2025 and 2026 (+1.47, +1.04 and +1.78 °C, with 3, 6 and 2 scenes). This supports follow-up under low solar heating. Day-specific process conditions remain unknown.
- **Brazi CCPP** has a positive winter contrast, but its 4.4 ha AOI is nested in the Petrobrazi perimeter and spans roughly four nominal thermal footprints by area. Mixed refinery and CCPP pixels prevent plant-level attribution. Reported electrical output is independent evidence of generation activity.
- **CET Brazi** shows no winter threshold crossings in nine usable scenes. The heating plant's documented activity and outages demonstrate why a sparse winter sample has limited ability to establish whether it was hot or operating at the sampled times.
- **Petrotel** ranks second geographically. The published RH-10 period ends before the overhaul. Its winter signal characterizes a historically inferred pre-overhaul window. Later acquisitions remain in the source CSV for research. The publication's old control-comparison note is reassessed below.
- **Vega** ranks first geographically while its 150 published scenes have no threshold crossings. The older lagoon-included run flagged 42 of 146 usable scenes in the same date range, about 29%. These are different valid-scene sets. Sun-heated acid-tar lagoons confounded the earlier signal. The excluded-lagoon result shows a non-detection for this AOI and threshold despite documented industrial processing.

The Landsat confidence labels remain low. A p99 statistic is sensitive to small hot areas, residual artifacts, solar heating, surface moisture and emissivity. Thermally mixed pixels and limited winter coverage constrain attribution. Built-up reference surfaces help by providing same-scene context while differences in materials, shading, weather response and valid-pixel coverage remain. Landsat LST and electricity or plant capacity are insufficient to quantify recoverable heat.

## Independent operational sources

All sources below were accessed **2026-11-29**. Industry reports confirm events or aggregate activity at the stated scope. Site-level daily operation, auxiliary duty, production rate and independent operating logs are generally unavailable. The current branch has no identifiable merged RH-28 work. The existing pilot industrial CSV has a 2022 CCPP electricity entry, which this study leaves unchanged. The operator's newer result is used only as independent activity context.

| Facility | Published | Operational date or period | Evidence and uncertainty | Source |
| --- | --- | --- | --- | --- |
| Petrobrazi | 2023-04-24 | Turnaround announced as started on 2023-04-24 | Operator reported a refinery stoppage planned for six weeks. The initial duration was later extended. | [OMV Petrom general turnaround announcement](https://www.omvpetrom.com/en/media/latest-news/2023/omv-petrom-has-started-the-general-turnaround-of-the-petrobrazi-refinery) |
| Petrobrazi | 2023-07-28 | Q2 stoppage and July 2023 ramp-up | Operator reports two additional weeks and slower ramp-up during July. Day-by-day operations remain unknown. | [OMV Petrom Q2/23 results conference call](https://www.omvpetrom.com/downloads/2023/07/3e0487b8-4324-4161-a73e-310104b3233c/results-presentation-with-speech-q2-2023.pdf) |
| Petrobrazi | 2025-05-29 | May 2025 and restart announced by 2025-05-29 | Operator reports the restart of fuel production following a planned 20-day shutdown. The release gives duration and announcement date, leaving exact daily boundaries uncertain. | [OMV Petrom planned maintenance and restart](https://www.omvpetrom.com/en/media/latest-news/2025/petrobrazi-refinery-was-safely-restarted-after-planned-maintenance-works) |
| Petrobrazi and Brazi CCPP | 2026-10-29 | Jan–Sep 2026 | Operator reports 98% refinery utilization and 3.4 TWh of CCPP output, with planned CCPP downtime. Aggregate activity supports using Petrobrazi as a regional comparator while leaving individual Landsat dates unverified. | [OMV Petrom group results for Jan–Sep 2026](https://www.omvpetrom.com/en/media/latest-news/2026/omv-petrom-group-results-for-january-september-2026) |
| Brazi CCPP | 2026-02-04 | 2025 | Operator reports 4.7 TWh net electricity output. This verifies activity within the year. Individual overpasses and recoverable heat remain unresolved. | [OMV Petrom 2025 group report](https://www.omvpetrom.com/downloads/2026/02/911d5bc0-6740-8995-75f5-cf354d1cad07/OMV%20Petrom%20Investor%20News%20Q4%202025.pdf) |
| CET Brazi | 2025-02-11 | 2025-02-11 | The mayor reported failure of the main boiler at Termo Ploiești and reduced heat and hot-water service. This establishes a disruption, leaving the plant's other units and outage duration unresolved. | [AGERPRES report quoting the mayor](https://agerpres.ro/administratie/2025/02/11/prahova-avarie-majora-la-termo-ploiesti-parametri-redusi-la-apa-calda-si-caldura--1421295) |
| Petrotel | 2026-03-26 and 2026-04-29 | 2025-10-17 to 2025-11-30 | Oil Terminal reports scheduled full overhaul, including auxiliary installations. The October 16 announcement cited in later reporting and the October 17 start describe different events. Installed refining capacity in the filing describes capability. | [BVB annual report](https://bvb.ro/infocont/infocont26/OIL_20260326160957_Raport-an-2025.pdf) · [Rectified filing announcement](https://bvb.ro/FinancialInstruments/SelectedData/NewsItem/OIL-Raport-anual-2025-rectificat/B1D96) · [ESEF mirror](https://financialfilings.com/filings/oil-terminal-sa/annual-report-esef/2026/59789452/) |
| Petrotel | 2026-11-12 | After the overhaul through 2026-09-30 | The crude transporter attributes lower volumes to Petrotel's non-operation and reports that refining did not resume after the overhaul. Auxiliary activity is outside this evidence. | [CONPET Q3 2026 filing, pp. 22–23 of financial notes](https://m.bvb.ro/infocont/infocont26/COTE_20261112181226_2-2026-Q3-Report-and-Financial-Statements-BVB-ASF-EN.pdf) |
| Petrotel | 2026-11-10 and 2026-11-12 | Preparations during the preceding month and into November | Reports cite refinery staff on equipment checks, an auxiliary CET already started, and plans for crude transport and deliveries. Exact October preparation dates remain uncertain. A planned fuel delivery is prospective. | [Adevărul restart preparations](https://adevarul.ro/economie/petrotel-lukoil-pregateste-repornirea-rafinariei-2570466.html) · [Mediafax special administrator interview](https://www.mediafax.ro/economic/eugene-maniakhine-administrator-special-al-rafinariei-petrotel-lukoil-primul-interviu-de-la-sosirea-in-romania-ne-dorim-ca-petrotel-sa-isi-reia-activitatea-cat-mai-curand-posibil-23816611) |
| Petrotel | 2026-11-20 | 2026-11-05, 10, 13 and 16 | The union reports auxiliary CET startup on the 5th, process startup on the 10th, crude distillation reaching normal regime on the 13th and full process units reaching normal regime on the 16th. The chief engineer separately confirmed fuel production by November 20. These are reported milestones with no verified hour of crude restart for the Landsat overpass. | [Union statement reproduced by PHonline](https://phonline.ro/sindicatul-salariatilor-din-petrotel-lukoil-anunta-finalizarea-cu-succes-a-procesului-de-repornire-a-rafinariei-din-ploiesti/) · [Observatorul Prahovean engineer interview](https://www.observatorulph.ro/exclusiv/2804542-exclusiv-rafinaria-petrotel-lukoil-din-ploiesti-a-reluat-productia) |
| Petrotel | 2026-11-23 | Crude pumping stopped 2026-11-21 and resumed 2026-11-23 at 13:45 | Digi24 and AGERPRES report the same feedstock delivery event via a union source. The delivery interruption leaves refinery-unit operating status unresolved. | [Digi24 resumed pumping report](https://www.digi24.ro/stiri/economie/oil-terminal-pompeaza-din-nou-titei-catre-rafinaria-petrotel-lukoil-ploiesti-dupa-o-intrerupere-de-doua-zile-4049565) · [AGERPRES report](https://agerpres.ro/x/2026/11/23/x--1615974) |
| Vega | 2026-11-27 | Jan–Sep 2026 | Operator reports 261,000 tonnes of raw materials processed at Vega, separate from Petromidia crude throughput. This confirms aggregate industrial activity and leaves scene-specific operation unverified. | [Rompetrol Rafinare nine-month 2026 results](https://rompetrol-rafinare.kmginternational.com/en/press-releases/articol/strong-financial-results-for-rompetrol-rafinare-in-the-first-nine-months-of-2026-id-451-cmsid-197) |

## Petrotel temporal case study

The pre-overhaul window is **2023-01-01 to 2025-09-30**, an inferred operating window for which daily operation remains unverified. The corrected post-overhaul window is **2025-12-01 to 2026-09-30**, supported for Petrotel crude refining by the CONPET report. Petrobrazi is a potential regional control, with operation supported in aggregate and unknown by scene.

Both facilities exclude October 1–16, 2025 as an uncertain transition and October 17–November 30 as the documented overhaul. October 2026 is beyond the CONPET reporting period and overlaps the approximate restart-preparation window. November 2026 is excluded as an auxiliary and refining restart transition. The one usable Petrotel November scene was November 13, the reported crude-distillation milestone date. Its status at Landsat overpass time is unknown. Petrobrazi additionally excludes April 24–July 31, 2023 to cover the extended shutdown and July ramp-up, and all of May 2025 to bracket the 20-day shutdown and restart. The exact May downtime is narrower and uncertain. These control exclusions remove eight and two otherwise usable scenes, respectively.

The comparison uses RH-10 usable scenes with a defined p99 contrast and compares each season separately. The net change subtracts the before-to-after change at Petrobrazi from the change at Petrotel. The exact-scene sensitivity pairs facilities by date and Landsat scene ID within each phase and season. It averages same-day paired differences before pooling dates, giving each date equal weight. At least two distinct dates per cell are required to show a descriptive net change. This is a display rule for sparse samples, with no inference about statistical power or independence.

| Season | Petrotel before → after mean in °C (n) | Petrobrazi before → after mean in °C (n) | Net change (°C) | Exact-scene sensitivity (°C), before / after matched dates |
| --- | --- | --- | ---: | ---: |
| Winter | +1.12 (15) → −0.31 (3) | +1.18 (9) → +1.78 (2) | −2.03 | −2.32, 9 / 2 |
| Spring | −2.40 (20) → −2.37 (10) | −0.06 (18) → +0.93 (11) | −0.97 | −1.09, 15 / 10 |
| Summer | −2.53 (43) → −3.84 (15) | +0.23 (41) → +0.83 (16) | −1.91 | −2.13, 35 / 13 |
| Autumn | −0.67 (24) → −2.43 (5) | −0.25 (26) → −0.97 (5) | −1.04 | −1.02, 23 / 5 |

The corrected winter comparison still rounds to the archived −2.03 °C because none of the revised exclusions remove usable winter scenes. Individually, Petrotel changed by −1.43 °C and Petrobrazi by +0.60 °C. The matched result rests on two post-overhaul dates, December 28 and January 20, when Petrotel was 2.06 and 2.21 °C lower than the control in p99 contrast. The dates are too few for robust validation. Unequal coverage across years and months, varying cloud and weather, low but nonzero solar heating, built-reference differences, and unobserved operations at either site limit causal interpretation. Summer contrasts remain particularly sensitive to solar heating. The study reports descriptive differences and omits significance testing that would assume exchangeable scenes.

Restricting the exact-scene comparison to calendar months represented in both periods gives −2.50 °C for December and January (6 before and 2 after dates) and −0.80 °C for September (10 before and 5 after dates). Spring and summer retain all their exact-scene pairs. These restrictions align which months are sampled. Sampling frequency within those months can still differ.

## Use of supplementary evidence

[RH-27](RH-27-ecostress-feasibility-report.md) and [RH-30](RH-30-ecostress-processing-report.md) support ECOSTRESS as separate limited-confidence research, including at night. RH-30 remains **NO-GO for production ECOSTRESS evidence** while product-level QA and the exact GEE revision are unresolved. ECOSTRESS and Landsat have different grids, overpass timing, quality filters and contrast statistics. The study keeps their indicators separate. [RH-35](RH-35-supplementary-data-feasibility-report.md) supports ERA5-Land as coarse regional weather context and FIRMS only as exploratory thermal-event context. The study uses neither to correct Landsat or infer operations, flaring or heat availability.
