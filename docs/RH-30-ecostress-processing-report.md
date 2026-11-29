# RH-30 · ECOSTRESS processing and publication decision

**GO for the reproducible processing module and limited-confidence Petrobrazi research. NO-GO for production evidence publication** until granule-level quality and the Earth Engine source revision are sufficiently verified. The artifacts in [data/research/rh30_ecostress](../data/research/rh30_ecostress/) are research results. Petrobrazi is the only facility evaluated in the RH-30 publication decision. The module supports all five pilot facilities.

## Inputs and method

- NASA LP DAAC `ECO_L2T_LSTE.002` via Earth Engine `NASA/ECOSTRESS/L2T_LSTE/V2`, nominal 70 m thermal grid. The full reproduction uses the frozen RH-27 quality and classified acquisition CSVs for 2023-01-01 through 2026-11-23 UTC. The [RH-27 manifest](../data/research/rh27_ecostress/RH-27-validation.json) pins the exports and the matching NASA obstruction and geolocation lists by SHA-256. The local NASA lists are separate inputs. [NASA V002 product and known issues](https://data.nasa.gov/dataset/ecostress-tiled-land-surface-temperature-and-emissivity-instantaneous-l2-global-70-m-v002-09540)
- Pilot industrial AOIs and perimeters are derived from OpenStreetMap under ODbL 1.0. The exporter uses the saved Petrobrazi and Petrotel reference rings. For other facilities it derives 500–2,000 m rings around their perimeters and excludes other pilot perimeters buffered by 100 m. A reference cell must have at least 50% built-up cover in ESA WorldCover 2021 v200 (CC BY 4.0) at 100 m, sampled on the ECOSTRESS grid.
- Usable pixels have positive LST, a clear separate cloud band, land, mandatory QC bits 1:0 equal to 0 or 1, and positive `LST_err` no greater than 3 K. Both the AOI and reference require at least 50% usable coverage and a usable median. Counts use native grid pixel centers. Temperature reducers can use fractional geometry coverage. The contrast is the same-scene median AOI LST minus median reference LST in °C, including zero and negative values.
- NASA QA matches use orbit, scene, and acquisition time. Geolocation filenames match at exact UTC seconds and obstruction start times within ±1 second. Reported obstruction and unfavorable or conflicting geolocation exclude a scene at the list tier. Unknowns remain explicit. The conservative tier applies the RH-27 date sensitivity windows for instrument noise and the acquisition-date proxy for the `LST_err` production warning. The favorable subset further requires a matched Best or Good scene-level QA flag.
- Archived solar labels use Swiss Ephemeris. Fresh exports get geometric solar elevation offline from the NOAA fractional-year approximation at 44.92° N, 26.04° E. Day is at or above 0°, night is at or below −6°, and twilight is between. Boundary classifications can differ between methods. The processor tracks individual acquisitions and repeated orbits and computes each solar cohort separately.

## Reproduce the results

The [processing README](../processing/ecostress/README.md) gives the exact Windows PowerShell commands, Earth Engine Code Editor workflow, and frozen input hashes. Run the offline processor on the RH-27 Petrobrazi quality CSV and classified inventory with the two pinned NASA lists. Use `prepare_gee.py` to generate the configurable Earth Engine script and omit the archived classification input when normalizing fresh CSVs. Phase B's [CMR lookup command and manual steps](../processing/ecostress/PHASE_B.md) document the separate metadata workflow.

| Research artifact | Contents |
| --- | --- |
| [plo_001_observations.jsonl.gz](../data/research/rh30_ecostress/plo_001_observations.jsonl.gz) | All 473 normalized input observations, including UTC and original image identity, screening, QA, coverage, uncertainty, and contrast. The decompressed SHA-256 is `d2ada4d7009f1755de9527aac279793e29ccb878a00109750405fc57e8757263`, the same input pinned by the CMR audit. |
| [plo_001_summary.json](../data/research/rh30_ecostress/plo_001_summary.json) | Independent solar cohorts, counts, contrast statistics, orbit counts, thresholds, and input hashes. |
| [plo_001_cmr_inventory.json](../data/research/rh30_ecostress/plo_001_cmr_inventory.json) | Exact producer IDs, pinned CMR records, production timestamps, processor versions, QA status, and metadata sidecar links for 26 observations. |
| [RH30_quality_plo_001.csv](../data/research/rh30_ecostress/RH30_quality_plo_001.csv) and [plo_001_gee_validation.json](../data/research/rh30_ecostress/plo_001_gee_validation.json) | Original 19-row authenticated export and comparison evidence, including the hashes, geometry digest, per-image results, and validation cohort counts. |

To check the packaged CSV hash from the repository root:

```powershell
Get-FileHash -Algorithm SHA256 data/research/rh30_ecostress/RH30_quality_plo_001.csv
```

Expected SHA-256 is `8859cf9c05a624caf211cc88f61ea8c2c819eae9bffb0f2fb4e563fcb93aea7f`. To reproduce the validation comparison, join this CSV to the archived RH-27 quality CSV by image ID over 2024-06-01 through 2024-08-31 UTC. Compare the populated common numerical fields and their missingness, excluding the Earth Engine export bookkeeping columns `system:index` and `.geo`. Normalize the fresh CSV with the pinned NASA lists and compare its solar labels to the archived labels.

## Petrobrazi results

| Screening tier | Day | Night | Twilight | Total |
| --- | ---: | ---: | ---: | ---: |
| Input | 289 | 152 | 32 | 473 |
| Pixel screened | 108 | 41 | 6 | 155 |
| After NASA list checks | 99 | 36 | 4 | 139 |
| After conservative date screening | 79 | 35 | 4 | 118 |
| Conservative with favorable geolocation | 20 | 6 | 0 | 26 |

The frozen RH-27 screening membership and scene contrasts reproduced. Conservative cohort median contrasts are **+0.795 °C by day, +1.121 °C by night, and +1.026 °C at twilight**. The 118 conservative observations span 118 distinct orbits. Geolocation is unknown for 92, and obstruction remains unknown for all 118. In the favorable subset the medians are +2.123 °C by day and +1.438 °C by night. The empty favorable twilight cohort has a null statistic.

The **authenticated GEE validation** for 2024-06-01 to 2024-09-01 exclusive matched all 19 image IDs and solar labels. All 693 populated common numerical fields matched exactly at a comparison tolerance of 1e-8. Six observations passed the pixel, list and conservative screens (five day, one night), and zero had a confirmed favorable geolocation flag.

The **NASA CMR verification** uniquely matched all 26 favorable-subset observations to V002 in tile 35TMK by orbit, scene, and UTC acquisition second. The NASA L1B list reports **22 Best and four Good**. Public CMR provides the matched NASA products' production timestamps and processor versions. It omits both product-level QA fields and input granule lineage for this set. Processing suffixes and CMR metadata revisions do not establish reprocessing history. The representative product sidecars required Earthdata Login, and the GEE exports lack an exact source revision link. All 26 match the period for which NASA describes the populated obstruction flag as generally accurate. The actual values remain unverified. [Phase B audit and access details](../processing/ecostress/PHASE_B.md)

## Scientific limitations and sensor comparison

Pixel-level `LST_err` describes retrieval uncertainty. An uncertainty interval for the AOI-minus-reference contrast requires separate propagation. Cloud edges, emissivity, viewing geometry, spatial mixing, reference selection, season and weather can affect the result. Sparse, unevenly distributed cohorts, particularly six favorable nighttime scenes and zero favorable twilight scenes, limit inference. Surface temperature contrast alone cannot establish industrial causality or recoverable thermal power.

Landsat 8/9 provides regular daytime sampling at nominal 100 m thermal resolution distributed on a 30 m product grid. ECOSTRESS provides variable ISS overpass times, including night, on a nominal 70 m grid. The reference screening concept is comparable, while spatial support, cloud and QA masks, retrieval methods and uncertainties differ. RH-27 found 23 same-day Petrobrazi pairs, six within two hours and four within two hours after conservative screening. The four conservative pairs shared the contrast sign and differed by about 0.32 °C on average in absolute terms. None had favorable ECOSTRESS geolocation. Keep Landsat as the longitudinal baseline and report the two indicators separately. [RH-27 cross-sensor evidence](RH-27-ecostress-feasibility-report.md#landsat-comparison)

## Gates before any production publication

1. Sign in to Earthdata and obtain the exact V002 product JSON sidecars linked in the inventory. Verify field-of-view obstruction, geolocation QA against NASA L1B GEO and any discrepancies, production date, build, processor and input lineage. Record the metadata hashes and retain unknown or conflicting fields. Apply the NASA `LST_err` warning against verified production dates and documented reprocessing status.
2. Retrieve the GEE asset properties and version in an authenticated project. Obtain a source manifest or equivalent record linking the exact GEE image version used for the statistics to the full NASA producer ID, version or checksum. The GEE ingestion timestamp alone cannot establish this link. If the historical revision cannot be proven, validate a fresh export with documented source lineage before using it for production.
3. Review cloud edges, AOI and reference adequacy, mixed pixels, orbital repeats, cohort coverage and minimum sample sizes. Document the uncertainty model and the limits of operational interpretation. Decide with the data team which cohorts, if any, are sufficiently supported.
4. Obtain documented data-team review and substantiated approval under the existing RH-31 evidence contract before creating any publication batch. Until then, the production directory remains unchanged and the API returns `missing` with an empty record list where there is no approved artifact. A measured zero requires an available numeric observation. [Evidence API contract](api-contract.md)

## Acceptance verification

The checks below use the RH-30 briefs and the [RH-27 decision gates](RH-27-ecostress-feasibility-report.md#rh-30-requirements-and-decision-gates). The live Jira ticket was unavailable for an independent wording check.

- [x] Separate reusable ECOSTRESS module, configurable exporter and offline processing, with all five pilot geometries supported.
- [x] Preserve original scene identity, UTC, screening and uncertainty. Produce reproducible Petrobrazi observations and separate solar cohort results with sample and orbit counts.
- [x] Match the frozen baseline, validate a fresh authenticated GEE export, and preserve its verification artifacts and hash.
- [x] Investigate all 26 favorable observations using public NASA metadata and document confirmed fields, unresolved lineage and QA, and the exact follow-up steps.
- [x] Compare with Landsat using the RH-27 exploratory evidence. Keep Landsat, ranking, UI and API contracts unchanged.
- [x] Preserve research outputs outside production. Record the accepted GO for research and NO-GO for production. Authenticated product-level QA, GEE source lineage and reviewed cohort eligibility remain publication gates.

Run the two focused modules from the repository root:

```powershell
python -m unittest processing.ecostress.test_ecostress processing.ecostress.test_verify_metadata -v
```
