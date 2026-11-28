# RH-27 — ECOSTRESS Collection 2 feasibility assessment

Assessment date: 2026-11-28. Study area: Ploiești–Brazi, Romania. Scope: research and observation inventory, not production integration.

## Executive decision

**Conditional GO for RH-30**: implement an independent, quality-aware ECOSTRESS processing pipeline, starting with Petrobrazi and Petrotel. The exports demonstrate substantial complementary daytime and nighttime sampling. Production publication must distinguish preliminary pixel-screened evidence from scenes with confirmed favorable geolocation and reviewed obstruction/processing metadata. Do not replace Landsat, merge unqualified sensor statistics, change ranking, or derive recoverable heat/power from LST. The small CCPP AOI is particularly sensitive to geolocation and mixed pixels. These results do not demonstrate industrial heat recovery feasibility.

## Product and access

NASA LP DAAC ECO_L2T_LSTE.002, accessed in Google Earth Engine (GEE) as `NASA/ECOSTRESS/L2T_LSTE/V2`. Native nominal resolution: 70 m. Tiled Collection 2 LST is atmospherically corrected and retrieved with a temperature/emissivity separation algorithm. GEE exposes LST, LST_err (both K), QC, cloud, water, EmisWB, height and view_zenith (degrees). LST in °C = LST in K − 273.15. Do not reapply raw-product scale factors to the already scaled GEE LST bands. Research exports used the user's authenticated GEE account. This is an export-based feasibility assessment; no direct ground measurements or raw NASA granule reprocessing were performed.

The time window is 2023-01-01 through 2026-11-23 inclusive (UTC; exclusive end 2026-11-24). Initial search used the bounding rectangle of the five facility points plus a 3 km buffer. 473 unique image IDs and UTC timestamps were returned, all in tile 35TMK, from 439 distinct orbit IDs. The same tile intersects all five facilities; this is not proof of valid pixel coverage. Adjacent scenes within an orbit are not independent passes. Earliest: 2023-01-04 22:29:19 UTC; latest: 2026-11-23 12:52:51 UTC.

| Year | Day | Twilight | Night | Total |
|---|---:|---:|---:|---:|
| 2023 | 88 | 10 | 40 | 138 |
| 2024 | 45 | 7 | 33 | 85 |
| 2025 | 82 | 7 | 44 | 133 |
| 2026 | 74 | 8 | 35 | 117 |
| Total | 289 | 32 | 152 | 473 |

Solar classification is preserved from the preceding RH-27 classified inventory, based on geometric solar elevation at the pilot coordinates (Swiss Ephemeris, day ≥ 0°, night ≤ −6°, twilight otherwise); these are project definitions, not NASA product flags. UTC timestamps are the join key in combination with orbit/scene identifiers. Local time uses Europe/Bucharest. This offline postprocessing run reused the supplied classified inventory rather than independently recalculating solar position. The original and classified CSVs are retained.

## Spatial and pixel quality methodology

Use the industrial AOIs from the project archive (including exclusions previously applied in the Landsat analysis). Reuse saved priority reference rings for plo_001 and plo_004; for the other facilities construct 500–2,000 m rings around the respective perimeter and exclude other industrial perimeters buffered by 100 m. Reference built-up mask uses ESA WorldCover 2021 (v200): built-up fraction ≥ 50% at 100 m, sampled on the 70 m ECOSTRESS grid. This is a comparable reference concept, not identical raster sampling to Landsat. The exact executed GEE script, with geometries and solar metadata, is included under `processing/ecostress_research/`. Counts are unweighted native-grid pixel-center counts; temperature reducers can use fractional geometry coverage. No missing LST values are imputed.

Pixel screen: positive LST, clear separate cloud band, land (water=0), positive available LST_err ≤ 3 K and NASA mandatory QC bits 1:0 equal to 0 or 1. QC=1 may have reduced retrieval quality. Do not decode the old Collection 1 cloud bits in Collection 2. NASA's Collection 2 product notes take precedence over the differing QC bit descriptions in the GEE catalog. A scene/facility combination passes when ≥50% of BOTH AOI and built reference pixel counts pass. Sensitivity tests: QC=0 only; ≥80% coverage in both areas; uncertainty ≤4 K. These thresholds are project screening choices, not universal validation thresholds.

| Facility | AOI pixels | Reference pixels | Scenes with no AOI LST | Pixel-pass | Night pixel-pass | Median of mean AOI LST_err (K) |
|---|---:|---:|---:|---:|---:|---:|
| plo_001 Petrobrazi | 623 | 615 | 274 | 155 | 41 | 1.368 |
| plo_002 Petrom Brazi CCPP | 10 | 247 | 297 | 153 | 41 | 1.400 |
| plo_003 CET Brazi | 47 | 298 | 298 | 156 | 40 | 1.368 |
| plo_004 Petrotel-Lukoil | 297 | 925 | 281 | 159 | 43 | 1.320 |
| plo_005 Vega | 33 | 1384 | 292 | 163 | 44 | 1.325 |

All 2,365 image/facility records were exported. 786 passed the pixel screen (209 night); 1,579 failed. QC=0 retains 686 (175 night), the 80% coverage criterion retains 710 (194 night), and the 4 K alternative retains 786. Counts are facility-scene combinations, not independent acquisitions. 185 distinct scene IDs pass for at least one facility. All accepted records have AOI/reference median LST. Raw coverage, known-cloud counts, cloudy counts, valid pixel counts, uncertainty summaries and view zenith are available per record. Cloud fractions are computed among pixels with known cloud classification; no LST is not synonymous with cloud. Product LST_err is a retrieval uncertainty indicator, not independent accuracy against field measurements and not directly an uncertainty interval for the AOI-minus-reference median.

## Additional NASA scene-level quality checks

Two official lists supplied on 2026-11-28 were parsed in full:

- `obst_all_sort.txt`: 71,556 nonblank records, dates 2018-08-07 to 2025-04-10. This is a list of reported obstructions, not a full list of clear scenes.
- `qa_20250423-present.txt`: 133,368 nonblank records (including entries without flags), dates 2025-04-23 to 2026-10-18. The actual supplied list does not cover the full study period, despite the general product documentation describing broader coverage.

Join by orbit AND scene, verify acquisition time (within 1 second for fractional-second obstruction timestamps; exact seconds for geolocation filenames). Six matching geolocation keys have duplicate entries with identical flags. One key (43133/010; 2026-02-13) has a different timestamp and is not treated as a match. Missing flags remain unknown. Historical geolocation values in the obstruction list are used only for matching scenes. 28 scenes have a reported obstruction (12 day, 5 twilight, 11 night). Combined geolocation flags: 132 Best, 37 Good, 40 Suspect, 3 Poor, 261 unknown (some favorable flags belong to obstructed scenes). NASA recommends Best/Good for spatially precise work. The absence of a match does not establish good geolocation or an unobstructed scene.

The list-screen tier excludes all reported obstructions and unfavorable/conflicting geolocation flags; unknown geolocation is retained only provisionally. A conservative sensitivity tier additionally excludes acquisitions from 2025-05-15 to 2025-07-01 (instrument noise warning) and 2025-12-16 to 2026-06-10 (acquisition-date proxy for a **production-date** LST_err omission warning). Production dates are unavailable in these GEE exports; the proxy is intentionally a sensitivity test, not a determination that each excluded product was affected or that products outside the window are unaffected. Positive LST_err was already required. The favorable-geolocation subset further requires a matched Best/Good flag. Even that subset is provisional because complete per-granule obstruction and production metadata have not been verified.

| Facility | Pixel-pass | After list checks | After date sensitivity | Favorable geolocation + date sensitivity | Night in date sensitivity | Night with favorable geolocation + date sensitivity |
|---|---:|---:|---:|---:|---:|---:|
| plo_001 | 155 | 139 | 118 | 26 | 35 | 6 |
| plo_002 | 153 | 138 | 116 | 26 | 35 | 6 |
| plo_003 | 156 | 141 | 119 | 27 | 34 | 6 |
| plo_004 | 159 | 144 | 123 | 24 | 37 | 6 |
| plo_005 | 163 | 148 | 127 | 27 | 37 | 6 |
| Total | 786 | 710 | 603 | 130 | 178 | 30 |

The 603 conservative combinations correspond to 141 distinct images. The 130 favorable-geolocation conservative combinations correspond to 31 distinct images. Without the date sensitivity exclusions, 237 combinations (35 nocturnal) pass the list screen with Best/Good. Each facility has six nocturnal observations in the strictest listed subset. These are not necessarily six independent overpasses and the strictest subset does not constitute ground validation. See the observation inventory for individual status and rejection flags; both screening and metadata columns are preserved.

## Exploratory thermal evidence

For each usable preliminary combination, contrast is the median LST inside the industrial AOI minus the median LST of the built reference for that same scene. The following are medians across observations surviving the list and date sensitivity screens (unknown geolocation allowed):

| Facility | Day median contrast (°C) | Night median contrast (°C) |
|---|---:|---:|
| plo_001 | +0.80 | +1.12 |
| plo_002 | +0.84 | +0.91 |
| plo_003 | −0.07 | +0.74 |
| plo_004 | +0.05 | +0.33 |
| plo_005 | −0.41 | −0.08 |

The magnitude and sign can change with screening; for example, in the much smaller favorable-geolocation/date subset the Petrotel night median is approximately +0.01°C. The differences are modest relative to retrieval uncertainty. Neither statistical significance nor industrial causality has been established. Thermal inertia, emissivity, season, weather, spatial mixing, sensor geometry and operational changes (particularly Petrotel) may influence observations. Do not use nocturnal temperature alone to infer industrial activity or heat availability. No verified operational schedule was joined to this research inventory; compare operating and nonoperating periods separately in RH-30 where supported.

## Landsat comparison

Compare with the archived project files `data/pilot/landsat/{facility}_anomalies.csv` and `{facility}_observations.csv`. Join usable Landsat anomaly rows by scene ID to UTC center time, then match each pixel-pass ECOSTRESS row to each usable Landsat row on the same UTC calendar date. Count pairs (not unique dates), and separately retain pairs within 120 minutes. These are exploratory comparisons of AOI-minus-built-reference median LST, not collocated sensor calibration. The archive is the supplied `HeatHarvest_current.zip` snapshot; if Landsat outputs change, rerun the comparison. Earlier rough same-day counts are superseded by the explicit all-pairs join in this report.

| Facility | Same-day pairs | Within 2h | Within 2h + conservative | Within 2h + favorable geo conservative |
|---|---:|---:|---:|---:|
| plo_001 | 23 | 6 | 4 | 0 |
| plo_002 | 25 | 7 | 5 | 1 |
| plo_003 | 19 | 6 | 5 | 1 |
| plo_004 | 17 | 6 | 4 | 0 |
| plo_005 | 18 | 7 | 5 | 1 |
| Total | 102 | 32 | 23 | 3 |

For Petrobrazi, the four conservative pairs have the same contrast sign and mean absolute contrast difference ~0.32°C, but none of these four has favorable geolocation verified in the available lists. This small sample cannot establish sensor agreement. ECOSTRESS adds observations at variable local times including night and has nominal 70 m thermal resolution; Landsat 8/9 has nominal 100 m thermal sampling distributed on a 30 m product grid and regular daytime acquisitions in the current project. The spatial support, time of observation, cloud masks, emissivity/retrieval and uncertainties differ. Landsat remains the primary longitudinal evidence source.

## RH-30 requirements and decision gates

1. Build a separate ECOSTRESS module using the GEE collection, preserve raw scene IDs, UTC, solar classification, pixel-level quality, both spatial coverage fractions, uncertainty and source/version/provenance.
2. Fetch/verify actual granule-level geolocation and obstruction metadata where available, especially for small AOIs; use Best/Good as the preferred site-specific publication criterion. Preserve unknown and mismatch statuses, never label them as confirmed good. Track production version/date and reprocessing status for LST_err; do not replace missing values with zero.
3. Publish day/night/twilight statistics separately, with sample size, acquisition distribution and limitations; avoid duplicate-orbit overrepresentation. Require documented minimum pixel/coverage and observation count decisions. Validate reference geometry consistency, cloud edges, QC interpretation and mixed-pixel sensitivity; do not claim that every AOI is adequately resolved.
4. Use time-matched Landsat pairs only as exploratory cross-sensor evidence; evaluate operating periods and weather, and consider independent validation. Do not make a positive contrast a guarantee of recoverable heat; do not convert LST into MW or alter ranking or search radius.
5. Coordinate the source-specific contract and provenance with RH-31 and eventual UI with RH-34. No application or existing Landsat changes in RH-27.

**Conclusion:** GO for implementation research and a separate complementary processing pipeline; NO-GO for unqualified automated publication or replacement of Landsat. Sufficient provisional observations exist to justify RH-30. Robust facility-specific scientific conclusions require further scene metadata and quality validation during RH-30.

## Sources and attribution

- Hook, Simon, et al. ECOSTRESS Land Surface Temperature and Emissivity L2 Global 70 m v002. NASA LP DAAC, 2023. https://doi.org/10.5067/ECOSTRESS/ECO_L2T_LSTE.002
- GEE catalog and terms, accessed 2026-11-28: https://developers.google.com/earth-engine/datasets/catalog/NASA_ECOSTRESS_L2T_LSTE_V2
- NASA product notes and known issues, accessed 2026-11-28: https://data.nasa.gov/dataset/ecostress-tiled-land-surface-temperature-and-emissivity-instantaneous-l2-global-70-m-v002-09540
- NASA obstruction list: https://lpdaac.usgs.gov/documents/2249/obst_all_sort.txt
- NASA geolocation list: https://lpdaac.usgs.gov/documents/2253/qa_20250423-present.txt
- ESA WorldCover 2021 v200, CC BY 4.0: https://developers.google.com/earth-engine/datasets/catalog/ESA_WorldCover_v200
- Industrial geometry: HeatHarvest pilot AOIs/perimeters and reference rings; underlying OpenStreetMap contributors, ODbL 1.0, https://www.openstreetmap.org/copyright. Preserve existing project geometry provenance and applicable attribution/redistribution requirements.

NASA data are freely accessible and the provider requests citation. Earth Engine service access is separate from product reuse permissions; commercial use requires checking applicable service terms. Full global NASA QA lists are kept outside the repository; input SHA-256 digests are in the validation JSON. The included exports contain no raw satellite raster files. This assessment does not resolve other project dataset licensing issues.

## Deliverable and reproduction

See `data/research/rh27_ecostress/` for the original classified acquisition inventory, five raw facility exports, enriched scene and observation inventories, facility summary, Landsat comparison and source checksums/validation totals. See `processing/ecostress_research/README.md` for rerunning the offline analysis. The GEE quality script was executed by the project user; the offline analyzer was run successfully against those exports and the supplied NASA lists and Landsat archive. Re-running the entire authenticated GEE workflow and independent solar calculation is not part of this offline validation. No production API, frontend or ranking changes were made.
