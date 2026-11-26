# RH-39 — Preliminary land screening (Ploiești–Brazi pilot)

This module identifies and screens potential land parcels near industrial facilities for future waste-heat consumers. It provides geographic candidates, not existing consumers, land availability, development permission, heat demand or engineering feasibility. It is an offline/batch preprocessing workflow, not an API endpoint.

## Pilot results — November 2026

| Stage | Remaining candidates |
|---|---:|
| OSM objects extracted | 593 |
| Geometry validation and minimum area | 184 |
| ESA WorldCover shortlist | 71 |
| Dynamic World V2 | 31 |
| Road proximity | 30 |
| Road proximity and terrain | 28 |
| Protected areas | 27 |
| JRC RP100 preliminary screening | 26 |
| Mapped infrastructure screening | 16 |
| Hydrography screening | 15 |
| Integrated visual/historical review | 13 |

Of the 184 prepared candidates, 13 are preliminary priorities (4 recent visual observations, 9 historical references only), 13 require further review (10 infrastructure, 1 hydrography, 2 visual observations), and 158 did not reach the infrastructure stage. All 184 retain earlier results. The 5 facilities have 606 geographic pairs in total, 60 for the final priority candidates. A separate list of review candidates is not a list of all rejected or unevaluated candidates.

## Setup

Run commands from the repository root. The pilot was run on Windows with Python 3.13 and the direct dependencies in `requirements.txt`. The root project uses Python 3.12; use an isolated environment for RH-39 rather than changing the backend environment. Compatibility with Python 3.12 has not been tested here. The versions are the observed direct dependencies, not a complete transitive lockfile.

```powershell
py -3.13 -m venv .venv-land-screening
.\.venv-land-screening\Scripts\python.exe -m pip install -r processing/land_screening/requirements.txt
.\.venv-land-screening\Scripts\Activate.ps1
```

If PowerShell activation is blocked, use `.\.venv-land-screening\Scripts\python.exe` instead of `python` below. Keep the virtual environment outside tracked source files (ignore `.venv-land-screening/`).

## Quick validation of the saved pilot

No downloads, Earth Engine account or live Overpass requests are necessary for validation of the saved snapshot.

```powershell
python -m processing.land_screening.validate_land_screening --pilot-baseline
```

Expected: 184 candidates, 13 priority, 13 additional review, 606 geographic pairs, 60 priority pairs, 7 current visual observations. The validator checks unique IDs and geometries, valid polygons, areas, subset consistency, previous attributes, priority gates, geographic pairs and review evidence. Omit `--pilot-baseline` for the structural checks on other datasets. This is a data consistency check, not a legal, engineering or flood clearance test.

## Data and workflow

Inputs and intermediate outputs live under `data/pilot/land_screening/`; facility reference inputs are `data/pilot/facilities.csv` and `data/pilot/perimeters.geojson`. The pilot uses WGS84 GeoJSON and projected metric calculations in UTM 35N (EPSG:32635), with EPSG:3844 for protected areas. Use a suitable metric CRS when extending to other regions.

| Script (under `processing/land_screening/`) | Purpose and pilot settings |
|---|---|
| `build_search_area.py` | Union of 10 km buffers around facility reference points. |
| `fetch_osm_land.py` | OSM landuse ways/relations: farmland, meadow, grass, brownfield, greenfield. |
| `prepare_osm_land.py` | Validate/repair polygon geometry, clip to search area, remove exact duplicates; minimum area 0.5 ha. |
| `check_land_overlaps.py`, `annotate_land_geometry.py` | Record overlaps, multipart and large polygons; preserve candidates and flags. |
| `integrate_worldcover.py` | WorldCover 2021 v200, 10 m; crops + grass + bare ≥90%, built ≤5%, valid coverage ≥95%, preliminary shortlist area ≤100 ha. |
| `integrate_dynamicworld.py` | Grouped mean probabilities V2, 2026-04-01 through 2026-11-24 inclusive; minimum 3 observations, group threshold 0.6, built signal threshold 0.5; open ≥70%, grouped coverage ≥70%, built signal ≤5%. |
| `screen_road_proximity.py` | Minimum distance to eligible mapped regular road centerline ≤500 m; service/track separate. Not proof of access. |
| `integrate_terrain.py` | Copernicus DEM GLO30_2024_1 (DSM), 30 m; valid coverage ≥95%, at least 90% of area with slope ≤5 degrees. Combined with road screening. |
| `screen_protected_areas.py` | Positive-area overlap with supplied national/Natura 2000 protected areas triggers additional review. |
| `screen_flood_hazard.py` | JRC RP100 depth raster; positive-depth overlap triggers review. NoData is not verified dry land. |
| `screen_infrastructure_local.py` | Geofabrik buildings, industrial landuse and railways; existing OSM roads and facility footprints. Union polygon area and interior line length; 5 m inward diagnostic is not a legal setback. |
| `associate_facilities.py` | All facilities within 10 km of the polygon, minimum footprint distance, and separate point distance. The initial search extent remains point-buffer based. |
| `compare_historical_reviews.py` | OSM identity plus geometry intersection-over-union (IoU); ≥99% similarity allows historical reference, not current validation. |
| `screen_hydrography.py` | Geofabrik waterways and water areas; intersection/contact triggers review. Distances within 1 km are informative, not legal setbacks. |
| `finalize_land_screening.py` | Integrate automated tiers and manual observations; preserve provenance and distinguish current evidence from historical reference. |
| `validate_land_screening.py` | Validate the saved results and optional fixed pilot baseline. |

The earlier `screen_infrastructure.py` is an experimental Overpass alternative; do not run it in the main workflow or mix its incomplete checkpoints with the Geofabrik results. The initial land and road extraction still depends on Overpass unless cached inputs are reused. The local infrastructure and hydrography stages do not require it.

### Rebuild the saved downstream results

**Back up `osm_land_manual_review_queue.csv` before rerunning any upstream stage.** Historical comparison recreates the queue. Manual observations apply only to the geometry actually inspected; do not transfer them blindly to changed data. Use a separate working copy when recomputing the pilot.

The three committed Earth Engine CSV exports are inputs to their respective integration stages:

- `RH39_Pilot_WorldCover_184_Results.csv`
- `RH39_Pilot_DynamicWorld_V2_71_Results.csv`
- `RH39_Pilot_Terrain_31_Results.csv`

To regenerate them for different candidates, use the original Earth Engine scripts and upload the matching polygons, retaining stable candidate IDs and input fields. Full Earth Engine regeneration is a separate step; saving the exact final scripts used for these exports is still pending. The saved CSVs must not be applied to different geometries solely because their IDs match.

With the prepared data, overlap report and CSV exports already present, the downstream commands are:

```powershell
python -m processing.land_screening.annotate_land_geometry
python -m processing.land_screening.integrate_worldcover
python -m processing.land_screening.integrate_dynamicworld
python -m processing.land_screening.screen_road_proximity --reuse-roads
python -m processing.land_screening.integrate_terrain
python -m processing.land_screening.screen_protected_areas --protected "C:\Rospin\Limite_arii_naturale_protejate.zip" --natura "C:\Rospin\Limite_N2k.zip"
python -m processing.land_screening.screen_flood_hazard --raster "C:\Rospin\Europe_RP100_filled_depth.tif"
python -m processing.land_screening.screen_infrastructure_local --gpkg "C:\Rospin\romania.gpkg"
python -m processing.land_screening.associate_facilities
python -m processing.land_screening.compare_historical_reviews
python -m processing.land_screening.screen_hydrography --gpkg "C:\Rospin\romania.gpkg"
# Restore the completed, hydrography-adjusted manual queue for this exact snapshot.
python -m processing.land_screening.finalize_land_screening
python -m processing.land_screening.validate_land_screening --pilot-baseline
```

Replace the example external data paths with your own. A fresh OSM extraction requires the initial search, fetch, prepare and overlap scripts in that order. Full end-to-end regeneration with new inputs is not yet verified; the saved pilot passed the validator. Sources may have changed since the pilot.

## Source attribution and external files

- OpenStreetMap contributors, [copyright and ODbL 1.0](https://www.openstreetmap.org/copyright); [Geofabrik Romania extracts](https://download.geofabrik.de/europe/romania.html). Local GeoPackage (`romania.gpkg`) is a selected GIS export, not the complete raw OSM dataset. Preserve OSM attribution and applicable ODbL obligations when distributing OSM-derived data.
- [ESA WorldCover 2021 v200](https://worldcover2021.esa.int/), CC BY 4.0. Earth Engine `ESA/WorldCover/v200`.
- [Dynamic World](https://developers.google.com/earth-engine/datasets/catalog/GOOGLE_DYNAMICWORLD_V1), Google and World Resources Institute; contains modified Copernicus Sentinel data (2026); CC BY 4.0.
- [Copernicus DEM GLO-30](https://spacedata.copernicus.eu/collections/copernicus-digital-elevation-model), used as DSM, Earth Engine `COPERNICUS/DEM/GLO30_2024_1`; retain the dataset's attribution and terms.
- [Romanian Ministry of Environment protected area datasets](https://mmediu.ro/portal-gis/date-spatiale/arii-naturale-protejate-de-interes-national-si-international/): `Limite_arii_naturale_protejate.zip`, `Limite_N2k.zip` (Natura 2000 2024 layer). Check redistribution terms before publishing source archives or derived datasets.
- [JRC / Copernicus EMS EFAS river flood hazard maps v3.1.1](https://doi.org/10.2905/JRC.WPE5YRR), RP100, ODbL 1.0; © European Union, 1995–2026; file `Europe_RP100_filled_depth.tif`.
- [Copernicus Browser](https://browser.dataspace.copernicus.eu/) Sentinel-2 L2A True Color observations, summer/autumn 2026; [ANAR cycle 2](https://harticiclul2.inundatii.ro/) F100 and APSFR visual reference. Historical Petrobrazi data and current observations are stored separately.

Do not commit large regional GeoPackages, raster sources, external archives, incomplete Overpass checkpoints, credentials, restricted masterclass materials or source data whose redistribution is not permitted. Preserve source timestamps and versions where recorded; the exact Geofabrik snapshot date was not established from the filename alone. Verify license compliance before publication.

## Output contract for future application integration

| File in `data/pilot/land_screening/` | Intended usage |
|---|---|
| `osm_land_final_results.geojson` | Full auditable dataset (184 polygons). |
| `osm_land_final_shortlist.geojson` | Preliminary priority layer (13 polygons). |
| `osm_land_final_review.geojson` | Additional review layer (13 polygons that reached infrastructure screening). |
| `osm_land_facility_pairs.csv` | Geographic matches for all 184 candidates (606 rows); earlier association tier, **not** final priority classification. Join by `candidate_id` to final results to select the 60 final priority pairs. |
| `osm_land_manual_review_queue.csv` | Current manual notes and historical references. |

Use `candidate_id` as the stable key; use `final_preliminary_tier` and `final_preliminary_priority` as final classification fields. Do not substitute the earlier `facility_association_tier`, `screening_status` or `combined_screening_status` for the final tier. Retain `current_visual_review_evidence`, `historical_review_reference`, `electrical_network_automated_screening` and `final_clearance_status` for the UI or downstream analysis. API/frontend wiring has not been implemented or tested by this module.

## Limitations

- OSM completeness, agricultural classification and satellite resolution limit detection of buildings, small paths, infrastructure and water features. Overlapping polygons are not independent land supply; do not sum their areas without checking overlaps.
- No automated electrical network screening. Two recently inspected candidates have possible electrical infrastructure or access concerns and require further review.
- JRC NoData is not evidence of flood safety. ANAR visual comparison does not establish exact polygon intersection, model coverage or official clearance. Some screenshots did not explicitly show the F100 selection. Nine priority sites retain historical observations only, not current visual confirmation.
- No cadastral ownership, zoning, land acquisition, legal setbacks, road connection, heat availability/demand, pipe routing, temperature loss, costs or commercial feasibility are confirmed. The 10 km threshold is geographic only; Petrotel-Lukoil's operational status remains unconfirmed in the pilot data.
- Regional extension requires revised study bounds, appropriate coordinate reference system, refreshed input snapshots and validation of applicable thresholds. This is a pilot, not a general-purpose fully automated site approval system.
