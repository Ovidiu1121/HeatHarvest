# RH-30 · ECOSTRESS draft processing

The authenticated exporter validation is complete for the tested Petrobrazi interval. The final decision is GO for the processing module and limited-confidence research, and NO-GO for production evidence until product-level QA and exact GEE revision lineage are verified. See the [final report](../../docs/RH-30-ecostress-processing-report.md) for the acceptance checks and publication gates.

Run from the HeatHarvest repository root in Windows PowerShell. Python 3.11+ and its standard library are sufficient. The offline run uses the archived Earth Engine CSV exports and the two original local NASA text lists. Keep those global lists outside Git. The NASA URLs and frozen hashes are recorded in [the RH-27 report](../../docs/RH-27-ecostress-feasibility-report.md) and [validation manifest](../../data/research/rh27_ecostress/RH-27-validation.json).

## Reproduce the Petrobrazi draft

```powershell
Get-FileHash -Algorithm SHA256 C:\Rospin\obst_all_sort.txt, C:\Rospin\qa_20250423-present.txt
$exports = 'data/research/rh27_ecostress/exports'
python -m processing.ecostress.process `
  --quality-csv "$exports/RH27_quality_plo_001.csv" `
  --acquisitions "$exports/RH27_ECOSTRESS_Acquisition_Classified.csv" `
  --facility plo_001 `
  --obstructions C:\Rospin\obst_all_sort.txt `
  --geolocation C:\Rospin\qa_20250423-present.txt `
  --output data/processed/rh30_ecostress_draft
```

| NASA input | SHA-256 |
| --- | --- |
| `obst_all_sort.txt` | `dfceb418ba111fae4db89816442ffd540b7c57b0e1e9cc51b6163a1efee5b26a` |
| `qa_20250423-present.txt` | `90d0c526a229861cc665d55b071e0f4ab12dec53e348f37e12030837714fc16b` |

The processor supports `plo_001` through `plo_005`. Repeat `--facility` and `--quality-csv` to process multiple facilities. A quality CSV needs the facility and image IDs, UTC acquisition time, each region's total and usable counts, and each region's median LST. The supplied GEE template exports these fields along with uncertainty and other diagnostics. The archived classification CSV, when supplied, must match each selected quality row by image ID and acquisition identity. Duplicate facility/image rows and requests with no rows for a selected facility fail with an error.

Each facility gets `observations.jsonl` with one row per input image including screened-out rows, and `summary.json` with input hashes, source and method, and independent `day`, `night`, and `twilight` cohort statistics. The summary includes row counts and distinct orbit and acquisition counts by tier. Image rows remain distinct across tiles. Repeated orbits and matching acquisition times are flagged and can make scene-weighted cohort statistics sensitive to repeated sampling. Empty cohorts have null statistics. The output directory above is for local drafts under Git-ignored `data/processed/`.

| Petrobrazi tier | Day | Night | Twilight | Total |
| --- | ---: | ---: | ---: | ---: |
| Input | 289 | 152 | 32 | 473 |
| Pixel screened | 108 | 41 | 6 | 155 |
| After NASA list checks | 99 | 36 | 4 | 139 |
| Conservative date sensitivity | 79 | 35 | 4 | 118 |
| Favorable geolocation and conservative | 20 | 6 | 0 | 26 |

The four tier memberships match the frozen RH-27 rows. Conservative median contrasts are 0.795 °C by day, 1.121 °C by night, and 1.026 °C at twilight. The archived run retains the supplied Swiss Ephemeris classifications.

```powershell
python -m unittest processing.ecostress.test_ecostress -v
```

The frozen-data regression uses both NASA lists at the documented paths. It is skipped when either local file is absent.

## Generate a fresh Earth Engine export

```powershell
python -m processing.ecostress.prepare_gee `
  --start-date 2023-01-01 --end-date 2026-11-24 `
  --facility plo_001 --facility plo_004 `
  --output data/processed/rh30_ecostress_draft/export_quality.js
```

1. Sign in to the [Earth Engine Code Editor](https://code.earthengine.google.com/) and select a Cloud project registered for Earth Engine.
2. Paste the entire generated `export_quality.js` into a new script and select **Run**. The dates are UTC with an exclusive end. Check the printed candidate-image count and the AOI and reference ring layers.
3. In **Tasks**, run each `RH30_quality_plo_*` export. Download the CSVs from the Drive folder `HeatHarvest_RH30_draft`.
4. Run the offline command with the new CSV path(s) and selected facilities. Omit `--acquisitions` for fresh exports. Use a separate draft output directory to retain the frozen reproduction.

The generator reads the five current pilot AOIs, perimeters, facility points, and the saved Petrobrazi and Petrotel reference rings. The common search area is the bounds of the five facility points buffered by 3 km. The remaining references use 500–2,000 m perimeter rings that exclude neighboring pilot perimeters buffered by 100 m. The generated CSVs carry a geometry hash and the requested period. The offline processor calculates geometric solar elevation for fresh exports using the [NOAA fractional-year approximation](https://gml.noaa.gov/grad/solcalc/solareqns.PDF) at 44.92° N, 26.04° E. Day is at or above 0°, night is at or below −6°, and twilight is between. Estimates close to those thresholds can differ from Swiss Ephemeris.

### Authenticated exporter validation

The fresh Petrobrazi export (`plo_001`, 2024-06-01 to 2024-09-01 exclusive UTC) validates the exporter end to end for this interval. The same 19 candidate image IDs appear in both exports. All 693 populated common numerical fields compared exactly (tolerance 1e-8), and the normalized solar class agreed with the archived label for all 19 images. Of the 19, six passed each of the pixel, list, and conservative screens (five day, one night, zero twilight). Zero observations had confirmed favorable geolocation in the available lists for this interval.

- [Packaged authenticated CSV](../../data/research/rh30_ecostress/RH30_quality_plo_001.csv), SHA-256 `8859cf9c05a624caf211cc88f61ea8c2c819eae9bffb0f2fb4e563fcb93aea7f`
- [Validation evidence](../../data/research/rh30_ecostress/plo_001_gee_validation.json) with per-image comparisons and cohort counts. To rerun, use the packaged CSV as `--quality-csv`, omit `--acquisitions`, and use `--output data/processed/rh30_ecostress_validation`.

The [Phase B metadata audit](PHASE_B.md) documents the 26 favorable-geolocation observations from the full Petrobrazi draft, the NASA CMR inventory, and the publication decision.

## Method and publication limitations

- NASA [ECO_L2T_LSTE.002](https://doi.org/10.5067/ECOSTRESS/ECO_L2T_LSTE.002) uses a nominal 70 m thermal grid. The RH-27 mask uses positive LST, a clear cloud band, land, mandatory QC bits 1:0 of 0 or 1, and positive `LST_err` of at most 3 K. Both the AOI and built reference need at least 50% usable pixel coverage. Missing coverage or a missing median prevents a scene from entering statistical cohorts.
- Each scene contrast is AOI median LST minus reference median LST. The reference uses ESA WorldCover 2021 v200, at least 50% built-up on a 100 m grid sampled onto the ECOSTRESS grid. Positive, zero, and negative contrasts retain their signs. Pixel-level `LST_err` describes retrieval uncertainty. A contrast confidence interval would require a separate propagation method. Small AOIs, mixed pixels, cloud edges, emissivity, and unequal sampling limit interpretation.
- NASA lists match by orbit, scene, and acquisition time. Geolocation filenames use exact UTC seconds and obstruction start times use a ±1 second window. Conflicts and unfavorable flags exclude rows at the list tier. Unknown geolocation may pass provisionally. Obstruction stays unknown without a positive report. A match with Best or Good geolocation alone leaves obstruction unresolved.
- Conservative windows are date sensitivity checks. The 2025-12-16 to 2026-06-10 window approximates a production-date warning using acquisition dates because the exports lack production timestamps and reprocessing status. Granule-level geolocation, obstruction, production lineage, reference adequacy, and the treatment of repeated orbits require review before publication. The frozen reproduction runs entirely offline.
