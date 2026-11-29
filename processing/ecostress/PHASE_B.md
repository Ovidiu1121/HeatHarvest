# RH-30 Phase B · Petrobrazi V002 metadata audit

**No-Go for production publication.** The exporter is validated for the tested interval and the public NASA metadata identifies the acquisitions. The original delivered product revision behind the GEE exports and its obstruction status remain unresolved. A limited-confidence research report is justified as a description of the selected ECOSTRESS observations, with day and night reported separately. This evidence is insufficient for a production facility indicator, an operational inference, or a heat-recovery estimate.

## NASA inventory

The lookup started with the earliest favorable observation, a representative `Good` observation, and the latest favorable observation. All three matched uniquely, so the same exact identity check was run on the full 26-observation set. NASA–GEE matching used V002 collection `C2076090826-LPCLOUD`, orbit, scene, UTC acquisition second, and MGRS tile. CMR records preserve the fractional acquisition start, which the GEE IDs express at whole-second precision. All matches were in tile `35TMK`.

| UTC acquisition second | Orbit / scene | NASA producer ID after `ECOv002_L2T_LSTE_` | CMR production timestamp (UTC) | QA from NASA L1B list |
| --- | --- | --- | --- | --- |
| 2025-04-25 01:46:29 | 38557 / 011 | `38557_011_35TMK_20250425T014629_0713_01` | 2025-04-26 10:06:26.852 | Best |
| 2025-09-01 03:47:19 | 40569 / 014 | `40569_014_35TMK_20250901T034719_0713_01` | 2025-09-03 18:22:39.363 | Good |
| 2026-10-10 06:49:56 | 46857 / 008 | `46857_008_35TMK_20261010T064956_0713_02` | 2026-10-11 14:17:05.598 | Best |

[First CMR record](https://cmr.earthdata.nasa.gov/search/concepts/G3510039841-LPCLOUD/1.umm_json) · [Second CMR record](https://cmr.earthdata.nasa.gov/search/concepts/G4209900778-LPCLOUD/1.umm_json) · [Third CMR record](https://cmr.earthdata.nasa.gov/search/concepts/G4357935294-LPCLOUD/1.umm_json)

The [full inventory](../../data/research/rh30_ecostress/plo_001_cmr_inventory.json) records each exact producer ID, pinned CMR concept and metadata revision, acquisition and production timestamps, processor version, known QA sources, unresolved fields, and links to the small NASA metadata sidecars. To repeat the public metadata query from PowerShell, choose a new output path.

```powershell
python -m processing.ecostress.verify_metadata `
  --observations data/processed/rh30_ecostress_draft/plo_001/observations.jsonl `
  --output data/processed/rh30_ecostress_validation/plo_001/cmr_recheck.json
python -m unittest processing.ecostress.test_verify_metadata -v
```

| Field | Verified | Unresolved |
| --- | --- | --- |
| Granule identity | 26 unique V002 matches. Public CMR gave a production timestamp for each. | Earlier, replaced, or withdrawn products fall outside this current-granule lookup. |
| Processing lineage | CMR reports PGE v1.14.0 for two granules and v1.14.1 for 24. Nineteen names end in `0713_01` and seven in `0713_02`. All current CMR concepts report metadata revision 1. | Input granules and reprocessing history remain unknown. On 2025-09-01 the matched product's production time is 2025-09-03, while the CMR revision date is 2026-06-07. Retain those timestamps separately. |
| `GeolocationAccuracyQA` | NASA's scene-level L1B list reports 22 Best and four Good. NASA recommends these flags for spatially sensitive work. | Public CMR has no product-level QA value for these records. NASA warns that higher-level products can omit the L1B assessment. |
| `FieldOfViewObstruction` | All 26 acquisitions postdate orbit 35724 and lie outside the late December 2024 false-positive window. NASA describes the populated flag as generally accurate for this period. | The field is missing from public CMR for these granules. The archived obstruction list lacks a positive report for these scenes. Obstruction remains unknown. |
| GEE revision | The GEE collection and acquisition identities align with NASA V002. | Archived and fresh CSVs lack the NASA producer suffix or checksum and the GEE asset version. Current CMR production dates apply to the matched NASA granules. Their use to interpret the GEE `LST_err` production warning requires a source revision link. |

Sources for the metadata interpretation include the [CMR search API](https://cmr.earthdata.nasa.gov/search/site/docs/search/api.html), [NASA V002 known issues](https://data.nasa.gov/dataset/ecostress-tiled-land-surface-temperature-and-emissivity-instantaneous-l2-global-70-m-v002-09540), and the [Collection 2 tiled product user guide](https://lpdaac.usgs.gov/documents/1655/ECO_L1C-4_Grid_Tile_User_Guide_V2.pdf).

## Verify the remaining metadata

An unauthenticated request for each metadata sidecar of the first granule returned HTTP 401 at Earthdata Login. The public CMR UMM and ECHO10 views lacked both QA fields for that example. The public Earthdata STAC item confirmed the same acquisition start and end.

1. Sign in to [Earthdata Login](https://urs.earthdata.nasa.gov/). Under **Applications → Authorized Apps**, approve **LP DAAC Data Pool** if prompted. Open the inventory's `metadata_sidecars.product_json` HTTPS URL in the signed-in browser, starting with the three table entries. Save the small JSON files locally. The adjacent `cmr_xml` is optional for catalog comparison. [NASA access instructions](https://forum.earthdata.nasa.gov/viewtopic.php?t=6664)
2. In each product JSON, locate the standard and product metadata groups. Record the exact local granule ID, production timestamp, build ID, PGE version, input lineage, `GeolocationAccuracyQA`, and `FieldOfViewObstruction` where present. Preserve null or absent values and save the sidecar URL and hash. For missing L2 geolocation QA, retain the matched NASA L1B GEO summary flag and its scene-level provenance.
3. In an authenticated [Earth Engine Code Editor](https://code.earthengine.google.com/) project, run this read-only inspection for each of the three IDs. Save the properties and the asset metadata with the retrieval date. Look for an original NASA granule URI, versioned producer ID, or matching checksum attributable to that exact GEE image version. Earth Engine defines `system:version` as its ingestion timestamp. Even a match on the current asset leaves the historical export revision unresolved without a record from the export. If identifiers are absent, obtain the ingestion manifest or written provenance from Earth Engine or the data provider. [Earth Engine metadata documentation](https://developers.google.com/earth-engine/guides/image_info)

```javascript
var id = 'NASA/ECOSTRESS/L2T_LSTE/V2/2025_04_25_014629_38557_011_35TMK';
var image = ee.Image(id);
print('Current asset properties', image.toDictionary(image.propertyNames()));
print('Current Earth Engine ingestion version', image.get('system:version'));
print('Current catalog asset metadata', ee.data.getAsset('projects/earthengine-public/assets/' + id));
```

## Interpret alongside Landsat

Keep Landsat as the longitudinal baseline. Its regular daytime sampling and nominal 100 m thermal observations distributed on a 30 m product grid differ from ECOSTRESS's nominal 70 m thermal grid and variable ISS overpass times, including night. The AOI-minus-built-reference concept is comparable, while spatial support, masks, reference sampling, retrieval and emissivity, and uncertainties differ. RH-27 found 23 same-day Petrobrazi pairs, six within 120 minutes, and four within 120 minutes after conservative screening. These four shared the contrast sign and had a mean absolute difference of about 0.32 °C. None belonged to the favorable-geolocation tier. Report both indicators separately and retain the temporal and QA qualifications. The comparison supports exploratory follow-up on nighttime sampling and does not establish cross-sensor agreement. [RH-27 Landsat comparison](../../docs/RH-27-ecostress-feasibility-report.md#landsat-comparison)
