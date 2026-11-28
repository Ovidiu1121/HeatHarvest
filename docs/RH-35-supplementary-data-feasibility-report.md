# RH-35 — Supplementary data feasibility assessment

**Project:** HeatHarvest | **Pilot:** Ploiești–Brazi, Romania | **Assessment date:** 28 November 2026

## Decision summary

- **ERA5-Land: GO for optional contextual enrichment.** The pilot test demonstrates high data availability and temporal compatibility with ECOSTRESS. No automatic correction of thermal anomalies is justified yet.
- **FIRMS/VIIRS: conditional GO for exploratory thermal-event context; NO-GO for automatic flaring attribution or an MVP dependency.** A small number of detections lie close to industrial perimeters. Their origin is unconfirmed.
- **Sentinel-3 SLSTR L2 LST: GO in principle for regional context; defer integration (NO-GO for individual facility detection).** Its 1 km resolution is too coarse for the intended facility-level use. This source was assessed through documentation, not a pilot imagery export.

All three are supplementary. None changes the existing ranking, search radius, energy scenarios or Landsat methodology. No recoverable thermal power is inferred from satellite temperature, brightness temperature or fire radiative power.

## 1. Source inventory, access and licensing

| Product | Resolution and cadence | Access | Reuse and limitations |
|---|---|---|---|
| NASA FIRMS VIIRS S-NPP 375 m active fire, Collection 2 | 375 m nominal at nadir; footprint varies with scan geometry; roughly two daily overpasses per satellite | FIRMS archive CSV request (authenticated); FIRMS web services for supported periods | NASA open-data policy; cite the product and FIRMS, preserve provenance and disclaimer. An active-fire detection is not an LST measurement, a confirmed fire, or proof of gas flaring. |
| Copernicus/ECMWF ERA5-Land hourly | Native model scale approximately 9 km; distributed 0.1° grid; Earth Engine lists nominal 11,132 m; hourly | `ECMWF/ERA5_LAND/HOURLY` in GEE; CDS API, DOI 10.24381/cds.e2161bac | CDS CC BY 4.0; acknowledge Copernicus Climate Change Service/ECMWF and derived processing. Reanalysis, not on-site measurements. |
| Copernicus Sentinel-3 SLSTR `SL_2_LST` | 1 km; nominal day/night observations around 10:00/22:00 local solar time | Copernicus Data Space, Browser and Sentinel Hub API (NTC L2 LST) | Free, full and open Sentinel data subject to Sentinel Data Legal Notice and attribution. Cloud, mixed pixels and retrieval uncertainty limit use. No pilot scene inventory obtained. |

GEE access requires an authorized project and applicable service terms/quotas; data licensing does not imply unlimited free processing for a commercial deployment. The FIRMS spatial analysis uses the existing RH-39 search area and facility polygons, including OSM-derived geometry. Respect existing ODbL attribution and applicable derived-database obligations before redistribution. No restricted masterclass data or credentials are required.

## 2. FIRMS pilot experiment

### Inputs and method

- Original archive `DL_FIRE_SV-C2_857632.zip`, requested for Romania, buffer 0 km, 2023-01-01 through 2025-12-31, S-NPP only; CSV contains 21,604 detections, no exact duplicate rows or missing fields. The exported `version` column is 2; it does not independently establish the precise algorithm software revision.
- First subset: longitude 25.85–26.23, latitude 44.75–45.08 (inclusive). This contains the complete RH-39 pilot polygon. Then retain points covered by `data/pilot/land_screening/combined_search_area.geojson` (590.21 km², five geographic 10 km buffers combined).
- Calculate point-to-perimeter distances in WGS84 / UTM zone 35N (EPSG:32635), using `data/pilot/perimeters.geojson`. Boundary/inside distance is zero. Test cumulative distance thresholds 250, 500 and 1,000 m. These are experimental proximity indicators, not source attribution. The center of a detection pixel is not its exact physical source; the shape and orientation of the real footprint are not reconstructed here.
- Preserve original UTC dates/times, confidence, scan/track, FRP and inferred `type`. Distinct days are descriptive, not independent event counts. Do not assign nearby events to industrial processes without corroboration.

### Results

21,604 country detections → 81 rectangular-subset detections → 48 pilot detections (22 UTC dates). Of these, 37 are daytime and 11 nighttime; confidence is nominal for 43, high for 4 and low for 1. Counts by year: 35 in 2023, 1 in 2024, 12 in 2025. All 48 have `type=0` (presumed vegetation fire). Scan/track reach 0.77 km.

| Facility | Inside/boundary | ≤250 m | ≤500 m | ≤1 km |
|---|---:|---:|---:|---:|
| plo_001 Petrobrazi | 6 | 9 | 9 | 9 |
| plo_002 Petrom Brazi CCPP | 0 | 0 | 0 | 0 |
| plo_003 CET Brazi | 0 | 0 | 0 | 0 |
| plo_004 Petrotel-Lukoil | 1 | 2 | 2 | 4 |
| plo_005 Vega | 0 | 0 | 0 | 0 |

There are 11 unique detections within 500 m and 7 within or on a perimeter. For Petrobrazi, 8 of 9 nearby detections are concentrated on 30 June–1 July 2023, with one additional detection on 21 March 2025. Petrotel has two nearby nighttime detections on 6 September and 2 December 2023. A repeated thermal signal is suggestive but does not prove a persistent flare. No verified flare coordinates, operator logs, ground observations or independent event labels were used.

NASA documents a fire-type classification bug corrected in May 2025. The exact processing revision of the exported records was not independently established, and even a corrected inferred type is not ground truth. The archive cannot reliably separate flares from vegetation fires, industrial fires, other hot sources, or detection artefacts. Other limitations include cloud cover, variable footprint, limited revisit, detection thresholds, instrument saturation and a single-satellite sample. No valid-overpass denominator was calculated; absence of detection cannot establish absence of heat or inactivity. Current facility geometries may also differ from historical conditions.

**Recommendation:** retain a research inventory of possible thermal events; do not implement mandatory FIRMS integration, infer operational status, or use FRP (radiative power in MW) as recoverable heat. Later validation could compare repeated detections with independently mapped flare stacks, higher-resolution imagery, operational records and additional VIIRS platforms.

## 3. ERA5-Land pilot experiment

### Inputs and method

Use the 473 RH-27 ECOSTRESS acquisition IDs and timestamps, with five facility reference points. The GEE script samples the native projection; it does not resample meteorological variables to 70 m. The corrected script supplies `crs: projection` to `reduceRegions`, preserving the native transform. Instantaneous variables (2 m air/dewpoint temperature, 10 m U/V wind) use the nearest UTC hour; maximum allowed time offset is 30 minutes. Hourly solar radiation and precipitation are matched to the hour containing the acquisition, labelled at the interval end. That interval can include time after the acquisition; this is descriptive historical context, not a forecast or a real-time predictor. The raw export is preserved.

Join the meteorology and RH-27 observation inventory by `(image_id, facility_id)`, requiring unique keys, identical timestamps and identical solar classification. Missing meteorological fields remain missing. Convert K to °C by subtracting 273.15, hourly J/m² to mean W/m² by dividing by 3600, precipitation m to mm by multiplying by 1000, and wind components to speed using Euclidean magnitude. Preserve negative raw accumulations and explicitly flag them; any future physical clipping must be documented. GEE's hourly accumulated bands are computed from consecutive forecast steps. Numerical packing/differencing can yield tiny nonphysical negative values.

### Coverage and quality

| Indicator | Result |
|---|---:|
| Expected and received image–facility rows | 2,365 |
| Complete meteorological rows | 2,360 (99.79%) |
| Missing rows | 5 |
| Unique ECOSTRESS images | 473 |
| Distinct ERA5-Land cells | 3 |
| RH-27 conservative-screened rows with complete meteorology | 603/603 |
| RH-27 conservative rows with favorable confirmed geolocation and complete meteorology | 130/130 |
| Maximum absolute instantaneous time offset | 29.9667 minutes |
| Negative solar accumulation rows | 18 |
| Negative precipitation accumulation rows | 19 |

The missing rows are all from acquisition `2026_11_23_125251_47545_008_35TMK` (23 November 2026 12:52:51 UTC). Both selected hourly image counts are zero. This is a source-availability gap, not zero meteorological demand or zero solar radiation.

| Facilities | Native grid indices (x, y) |
|---|---|
| Petrobrazi, Petrom Brazi CCPP, CET Brazi | 2060.5, 451.5 |
| Petrotel | 2061.5, 451.5 |
| Vega | 2060.5, 450.5 |

| Solar class | Complete rows | Median air temperature °C | Median hourly solar W/m² | Median wind m/s |
|---|---:|---:|---:|---:|
| Day | 1,440 | 18.55 | 370.62 | 1.89 |
| Twilight | 160 | 8.65 | 1.05 | 1.69 |
| Night | 760 | 8.37 | 0.00 | 1.89 |

These are descriptive image–facility row summaries, not independent meteorological samples or a regional climate climatology. The same hour/cell can occur repeatedly. Negative values are very small (minimum solar −0.0006944 W/m²; minimum hourly precipitation −0.00001931 mm); raw values remain unchanged. Solar class comes from RH-27, not from radiation thresholds.

### Scientific use and limits

Meteorological context can document ambient conditions, solar heating, wind and precipitation for a thermal observation; enable stratified comparisons across seasons/day-night classes; and explain possible confounding in surface temperature comparisons. It cannot determine on-site conditions, distinguish industrial heat from solar heating by subtraction, prove causal effects, or improve LST spatial resolution. Three Brazi facilities share one meteorological grid cell. Local station validation, temporal/seasonal confounding analysis and uncertainty assessment are needed before any weather-normalization model is used. Do not reclassify RH-27 quality or change its thermal metrics based on these data.

**Recommendation:** GO for optional context records in the future multi-source contract (RH-31); use `reanalysis/modelled` classification, source/time/grid metadata, units, availability and raw quality flags. The existing research export is sufficient for feasibility; production synchronization and frontend display are separate tasks. No requirement to implement these before MVP submission.

## 4. Sentinel-3 SLSTR feasibility

The 1 km L2 LST product is designed for regional surface temperature context. A nominal 1 km pixel can include multiple industrial and nonindustrial surfaces; the smaller pilot facilities are substantially below this scale. Day/night observations are useful in principle for regional heat patterns, but ECOSTRESS already provides finer thermal observations for facility-level analysis. Cloud filtering, view geometry, time-of-day alignment, land-cover mixture and product uncertainty remain relevant. The current assessment is based on official product documentation: no regional scene download, valid-pixel inventory or direct Landsat comparison was performed for Sentinel-3. Consequently, no numerical pilot coverage or accuracy is claimed.

**Recommendation:** defer Sentinel-3; regional-only context if later needed. NO-GO for individual facility detection and no mandatory MVP integration.

## 5. Acceptance criteria and next steps

- Potential use cases: documented separately for the three products.
- Spatial and temporal limitations: documented, including tested ERA5-Land grid sharing and FIRMS footprint variation.
- False positives/irrelevant detections: considered; no automatic flaring labels.
- Access and licensing: documented; attribution and external-service conditions retained.
- Go/no-go: documented per dataset; optional integration explicitly deferred from MVP-critical work.

Recommendation for RH-31: provide provenance and value classification for optional contextual evidence, not an additional mandatory provider or ranking dependency. No production application files were modified. Remaining validation belongs to future integration tasks, not this feasibility assessment.

## References and attribution

1. NASA FIRMS archive: https://firms.modaps.eosdis.nasa.gov/download/
2. NASA FIRMS VIIRS field definitions: https://firms.modaps.eosdis.nasa.gov/content/descriptions/FIRMS_VIIRS_Firehotspots.html
3. NASA FIRMS web services and classification notice: https://firms.modaps.eosdis.nasa.gov/web-services/
4. NASA FIRMS open-data/citation guidance: https://forum.earthdata.nasa.gov/viewtopic.php?t=5184
5. Copernicus Climate Change Service, ERA5-Land hourly data: https://cds.climate.copernicus.eu/datasets/reanalysis-era5-land — https://doi.org/10.24381/cds.e2161bac ; CC BY 4.0: https://creativecommons.org/licenses/by/4.0/
6. Google Earth Engine ERA5-Land hourly catalogue: https://developers.google.com/earth-engine/datasets/catalog/ECMWF_ERA5_LAND_HOURLY
7. Copernicus Sentinel-3 L2 LST availability: https://sentinels.copernicus.eu/web/sentinel/-/sentinel-3-level-2-land-surface-temperature-now-available-in-copernicus-browser
8. Sentinel-3 SLSTR product documentation: https://sentiwiki.copernicus.eu/web/slstr-products
9. Copernicus Data Space terms: https://dataspace.copernicus.eu/terms-and-conditions
10. OpenStreetMap contributors: https://www.openstreetmap.org/copyright
11. Internal: RH-27 observation inventory, RH-39 combined search area and RH-33 facility perimeters, repository snapshot supplied by the team.

Data acknowledgement: FIRMS active fire data supplied by NASA LANCE/FIRMS; derived meteorological context contains modified Copernicus Climate Change Service information (2023–2026), ERA5-Land, ECMWF, accessed through Earth Engine. Neither the European Commission nor ECMWF is responsible for use of this information. Spatial associations use existing HeatHarvest facility geometry, including © OpenStreetMap contributors where applicable. This report is a feasibility assessment, not an operational or engineering certification.
