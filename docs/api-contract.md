
# HeatHarvest - Shared Data Contract

## Overview

This document defines the shared data structure used by the HeatHarvest application.

All three development groups must follow the same format to ensure compatibility between data processing, backend and frontend.

## Data Models

### Facility
Represents an industrial facility.

Fields:
- facility_id: Unique facility identifier
- name: Facility name
- industrial_sector: Type of industrial activity
- operator: Optional operator name from the pilot facility list (`data/pilot/facilities.csv`), or `null`
- facility_source_url: Optional link to the public source that identifies the facility, or `null`
- coordinates: Geographic coordinates
- satellite_analysis: Thermal satellite information
- public_industrial_data: Public industrial information
- nearby_consumers: Potential heat consumers
- consumer_inventory_status: Effective coverage for the facility's 10 km search area in API responses
- energy_scenario: Energy simulation
- ranking: Opportunity and confidence scores

### Coordinates
- latitude: Latitude in decimal degrees
- longitude: Longitude in decimal degrees

Coordinate system: WGS84 (EPSG:4326).

### SatelliteAnalysis
- sensor: Satellite sensor
- start_date, end_date: Analysis period
- valid_observations: Number of usable observations
- mean_anomaly_c: Mean thermal anomaly in Celsius
- anomaly_frequency: Fraction of observations exceeding a defined anomaly threshold
- data_confidence: Confidence assessment
- quality_notes: Data quality limitations

### IndustrialData
- reported_electricity_mwh_per_year
- reported_heat_mwh_per_year
- report_year
- source_url

### HeatConsumer
- consumer_id
- name
- category
- coordinates
- distance_km
- source_name: Optional name of the consumer record's source
- source_url: Optional link to the consumer record's source
- certainty: `confirmed` for sites whose existence, identity and activity are supported by a cited public source, or `osm_tagged` for candidates identified through OpenStreetMap. A missing tier is `null`. Heat demand and willingness to connect require separate verification.
- notes: Optional RH-11 source and verification notes
- area_m2: Optional site area in square metres
- area_source: `polygon` for area calculated from the mapped geometry, `bbox` for an approximate bounding box, `none` for point records, or `null` when absent

### EnergyScenario
- assumed_thermal_power_mw
- hours_per_year
- delivered_fraction
- estimated_delivered_mwh_year
- assumptions_only

### OpportunityRanking

`GET /facilities` and `GET /facilities/{facility_id}` return the same `ranking`, `consumer_inventory_status` and `nearby_consumers` for a facility. The API returns matches closest first and uses the same unrounded geographic distances for filtering and ranking. Consumers exactly 10 km away are included. Missing source fields are `null`.

- `opportunity_score` is a preliminary geographic investigation priority from 0 to 100. The formula is `100 × max(0, 1 − distance_km / 10)` using the nearest identified potential consumer within 10 km. The Haversine distance is a straight-line geographic approximation. Recoverable heat and economic feasibility require separate evidence. Landsat evidence remains in `satellite_analysis`.
- `confidence_score` describes inventory coverage for the geographic result. It is `100 × coverage_fraction` when RH-11 supplies a documented coverage fraction for the search area and the data support its use. Otherwise it is `null`. A coverage claim must reference a traceable source. An explicit complete inventory may support an opportunity score without a quantified confidence score.
- `reasons` explains the result, including coverage gaps and any reported inventory coverage source. A consumer exactly 10 km away scores `0` with a reason identifying the match. A complete search with no match also scores `0` and reports that no consumer was found.

| `consumer_inventory_status` | Result |
| --- | --- |
| `unavailable` | The inventory is absent or cannot be loaded. `nearby_consumers` is empty and both scores are `null`. |
| `incomplete` | Coverage is partial, unverified or the search could not be completed. Valid matches are provisional. Without valid matches, both scores are `null`. |
| `complete` | A search with documented coverage returned its full result. An empty list confirms no matches in the radius and gives an opportunity score of `0`. |

Missing or invalid facility coordinates leave both scores `null`. Consumer records that cannot be validated are excluded and make the search incomplete. An empty `nearby_consumers` array alone does not establish inventory coverage. Thermal endpoints read the facility and observations independently of the inventory.

The RH-11 provider `get_consumer_inventory()` loads the published `data/pilot/consumers.json` once per request. RH-12 filters it independently for each facility. This publication reports `incomplete` coverage and leaves `confidence_score` as `null` because coverage is neither exhaustive nor quantified. The closest available candidate can still produce a provisional opportunity score. A missing or unreadable publication returns `unavailable`. A `complete` claim needs a traceable coverage source for the search area and any supplied coverage fraction must be between 0 and 1.

## Shared Rules

1. Missing numerical data must be represented as null, not 0.
2. Dates use the YYYY-MM-DD format.
3. Distances are expressed in kilometres.
4. Legacy energy values are expressed in MWh and thermal power in MW.
5. Legacy thermal summaries use Celsius.
6. Evidence records state the unit documented for each indicator.
7. Geographic coordinates use WGS84.
8. Satellite temperature does not directly represent recoverable heat.
9. Simulated energy values must be clearly distinguished from measured values.
10. All groups must coordinate before changing the shared structure.

## Team Responsibilities

### Data Team
Provides industrial facility information, satellite observations and geographic data.

### Backend Team
Validates the data using Pydantic, implements API endpoints and performs energy calculations.

### Frontend Team
Uses the API responses to display facilities, maps, charts and analysis results.

## Reference Files

Python models:
backend/app/models/facility.py

Example JSON:
data/sample/facility_example.json

## Notes

The example JSON contains fictional data for development and testing.

The schema may be extended as additional functionality is implemented.

## Facility evidence

`GET /facilities/{facility_id}/evidence` returns version 1 evidence summaries for a known facility. The [facility evidence OpenAPI contract](facility-evidence.openapi.json) defines the wire format and the ECOSTRESS publication file schema. The response includes one result per supported source. Today those sources are Landsat and ECOSTRESS. The legacy facility, thermal summary and thermal observation routes continue to use the canonical Landsat publication. Ranking, consumer matching, heat-source discovery, development sites, scenarios and PDF reports use their existing inputs.

The endpoint returns HTTP 200 when the facility is known, including when a source cannot be read. Unknown facilities return HTTP 404 with `{"detail":"Facility not found"}`. Facility catalog failures return HTTP 500 with `{"detail":"Could not load facility data"}`. Source failures carry a public reason in the result.

### Availability and data quality

| Source availability | Meaning |
| --- | --- |
| `missing` | The facility has no publication for the source. Records are empty and coverage is null. |
| `unavailable` | The publication exists but cannot be read, has an unsupported version, fails validation or conflicts with another record. Records are empty and coverage is null. |
| `incomplete` | The publication has usable partial results, missing or unavailable indicators, or incomplete lineage. It carries a reason and can contain zero or more records. |
| `complete` | The publisher declares the evaluated scope and all returned indicators are available. An empty record list with that declaration means the defined scope was evaluated and yielded no records. Completeness applies to the declared scope, which can be narrower than the facility's entire history or every possible time class. |

Each record describes one numeric indicator. An `available` record requires a finite value, unit and value classification. `missing` means the indicator has no supplied value and `unavailable` means a value could not be obtained or validated. Both require a null value and a reason. A documented zero is a number. An unknown observation count is null, including when the original Landsat summary omits a count and the legacy model supplies its default. Observation counts are distinct from pixel counts and counts of independent overpasses.

`publication_status` describes eligibility for application consumption. Scientific `validation_status`, `confidence`, `screening_status` and availability describe independent properties. The Landsat adapter carries over the published confidence and quality notes. Unknown quality fields are null. Retrieval uncertainty identifies its statistic, unit and target. A contrast can carry its own uncertainty when the processing documents the propagation methodology.

### Thermal indicators

| Indicator | Unit and definition |
| --- | --- |
| `mean_p99_lst_contrast` | °C. Mean over usable published RH-10 scenes of p99 facility AOI LST minus p99 built-up reference LST in the same Landsat scene. |
| `p99_lst_contrast_frequency` | Dimensionless fraction (`1`). Fraction of usable published RH-10 scenes at or above the published p99 contrast threshold, currently 1.0 °C. |
| `median_lst_contrast` | °C. RH-27 research observation with a same-scene median AOI LST minus median built-reference LST and a UTC acquisition time. |
| `median_of_scene_median_lst_contrasts` | °C. Median across usable ECOSTRESS scene contrasts within the declared cohort, with independent `day`, `night` and `twilight` records. |

Landsat uses a 500–2,000 m reference ring around the facility perimeter and a built-up mask from ESA WorldCover v200 class 50, with at least 50% built-up coverage in 100 m cells. The adapter preserves per-facility exclusions, the reference metadata, and the published date range. Thermal resolution is nominally 100 m, and the product grid is 30 m. ECOSTRESS v002 uses nominal 70 m thermal support. RH-27 sampled the 100 m WorldCover built-up mask on the 70 m grid and used a separate cloud and land mask, QC and LST retrieval error criteria. The two statistics describe different spatial and temporal supports. Surface temperature evidence can inform investigation. Recoverable heat requires separate engineering evidence.

### Publication and provenance

- **Landsat** is read from the canonical `satellite_analysis` in `data/pilot/facilities.json` and enriched from the per-facility published anomaly metadata. The catalog generated by the pilot builder and the existing RH-41 publication process are the authority for application use. Its source-level `approval_ref` is null. Missing or invalid ancillary metadata makes the source incomplete while preserving the canonical summary values. See the [source inventory](RH-26-data-source-inventory.md) for USGS Landsat, WorldCover and OpenStreetMap attribution and reuse terms.
- **ECOSTRESS** publications belong at `data/pilot/evidence/ecostress/{facility_id}.json`. RH-30 can publish a JSON `EvidencePublicationBatch` with `schema_version: 1`, `source_id: "ecostress"`, the matching `facility_id`, `publication_status: "approved"`, a repository-relative `approval_ref` and a reviewed `coverage_scope`. The coverage and primary record artifact references point to the batch. Source inputs can identify independent scene and research artifacts. Each record must be an approved, facility-scoped `ECO_L2T_LSTE.002` summary with an inclusive date range, known time class, method and reference-area definition. Complete summaries require a documented observation count and nominal resolution. Partial batches include a reason. Stage the validated artifact outside the publication location and replace the destination atomically after data-team review.
- **RH-27 research** remains under `data/research/rh27_ecostress/`. Until RH-30 supplies an eligible batch, the API returns ECOSTRESS as `missing`. The reader validates the approval marker and its reference format. The data team records and substantiates approval through repository review. An unsuccessful obstruction-list lookup leaves actual obstruction status unknown. A `verified_clear` status requires affirmative source evidence. ECOSTRESS metadata can also carry cloud/water screening, a QC value, coverage fractions with their rule, orbit and scene identifiers, and geolocation quality with its source.
- Contract, product and processing versions are independent. Acquisition, processing and product-production timestamps use UTC, and date-only source entries retain their available precision. Primary references are repository-relative. Preserve public source IDs and URLs, attribution, license terms and upstream artifact references when publishing. Any dataset-specific redistribution review belongs to the data publication process.

### Other evidence the model can represent

These repository records illustrate compatible categories. The facility endpoint currently reads the two satellite sources above.

| Repository example | Representation |
| --- | --- |
| Petrom Brazi, 2022, 5,010,000 MWh/year electricity generation | `industrial`, `reported`, facility scope. The existing [industrial CSV](../data/pilot/industrial_data.csv) leaves reported heat empty. Future EEA records need independently confirmed facility matches and exact reported metrics. |
| Hotmaps, 2015, 1,094.970032273 GWh/year total | `heat_demand`, `modeled`, combined pilot area scope. Cite the raster, 100 m grid, area, method and NoData rule. |
| sEEnergies Ploiești district area, 2015, 515.766111111 GWh/year | `heat_demand`, `modeled`, district polygon scope. Both demand examples describe historical regional context. [RH-29 summary](../data/research/RH-29-heat-demand-summary.csv) |
| FIRMS S-NPP detection, 2023-03-24 10:41 UTC, brightness 332.52 K | `thermal_detection`, `satellite_derived`, detection footprint. Preserve screening and spatial association separately from industrial causality. [RH-35 detections](../data/research/rh35_supplementary/RH-35-firms-pilot-detections.csv) |
| ERA5-Land, 2023-01-04 22:00 UTC, 2 m air temperature 276.7887115478516 K | `meteorology`, `reanalysis`, grid-cell support and matching offset. [RH-35 matched context](../data/research/rh35_supplementary/RH-35-era5-context-matched.csv) |

## Potential development sites

`GET /development-sites` serves RH-39 preliminary pilot polygons, screening evidence, and geographic facility associations to Explore. The [OpenAPI contract](development-sites.openapi.json) defines the requests, response fields, examples, and errors.

Facility coverage comes from `facility_ids` in RH-39's published `combined_search_area.geojson`. A screened facility with no matching sites returns HTTP 200 with an empty `features` array. A known facility outside the publication returns HTTP 503 with `detail: "RH-39 screening is unavailable for this facility."` Missing or invalid coverage metadata also returns HTTP 503 for facility searches. Unknown facility IDs return HTTP 404.

RH-39's final GeoJSON controls screening classification. The runtime uses saved minimum candidate-polygon-to-facility-footprint distances, while consumer discovery and ranking use their existing point-based Haversine distances. See the [RH-39 output contract, source attribution and limitations](../processing/land_screening/README.md). Public redistribution requires the licensing review described in the [data source inventory](RH-26-data-source-inventory.md).

## Energy scenario simulator

`POST /scenarios` accepts a JSON object with three required user assumptions and an optional energy price.

| Field | Unit | Accepted values |
| --- | --- | --- |
| `thermal_power_mw` | MW | At least 0 |
| `hours_per_year` | hours/year | 0 to 8760, inclusive |
| `delivered_fraction` | unitless | 0 to 1, inclusive |
| `price_eur_per_mwh` | EUR/MWh | At least 0, or omitted or `null` |

The API accepts finite JSON numbers and returns HTTP `422` for invalid inputs or results outside the supported numeric range.

`estimated_delivered_mwh_year` is the product of `thermal_power_mw`, `hours_per_year` and `delivered_fraction`, expressed in MWh/year. If supplied, `price_eur_per_mwh` is multiplied by the estimated delivered energy to obtain `indicative_gross_energy_value_eur_year` in EUR/year. When the price is omitted or `null`, both price and gross value are `null`. An explicit price of `0` yields a gross value of `0`.

Every result has `assumptions_only: true`. Landsat observes surface temperature. The simulator uses the thermal power supplied in the request as its sole power input. The gross value measures the energy at the supplied price, before costs. Profit, net savings, CAPEX, pipeline costs and economic feasibility are outside the calculation.

With the backend running locally, this PowerShell request uses fictional assumptions.

```powershell
Invoke-RestMethod -Method Post -Uri http://localhost:8000/scenarios `
  -ContentType 'application/json' `
  -Body '{"thermal_power_mw":2.5,"hours_per_year":4000,"delivered_fraction":0.8,"price_eur_per_mwh":50}'
```

Example HTTP `200` response body.

```json
{
  "thermal_power_mw": 2.5,
  "hours_per_year": 4000.0,
  "delivered_fraction": 0.8,
  "price_eur_per_mwh": 50.0,
  "estimated_delivered_mwh_year": 8000.0,
  "indicative_gross_energy_value_eur_year": 400000.0,
  "assumptions_only": true
}
```

## Opportunity report download

`POST /facilities/{facility_id}/opportunity-report` returns `application/pdf` with `Content-Disposition: attachment`. The report uses the current facility record, published Landsat evidence, and the same geographic matches and scores as the facility API. The main assessment summarizes the evidence and the appendix lists the available published observations.

Send `{}` to export without a scenario. To include one, send the RH-16 inputs under `scenario`.

```json
{
  "scenario": {
    "thermal_power_mw": 2.5,
    "hours_per_year": 4000,
    "delivered_fraction": 0.8,
    "price_eur_per_mwh": 50
  }
}
```

The figures above are fictional assumptions. The energy price is optional. If provided, the report includes indicative gross energy value. An unknown facility returns `404`. Invalid scenario inputs and numerical overflow return `422`.

ReportLab is a backend runtime dependency and uses the bundled Noto Sans fonts under the SIL Open Font License. Install `python -m pip install -r backend/requirements-dev.txt` from the repository root for the test suite, which uses `pypdf` to validate generated documents. [Noto Sans upstream source](https://github.com/notofonts/noto-fonts/tree/main/hinted/ttf/NotoSans)

## AI assistant (optional)

An optional assistant explains the platform and the data on screen. It is **off by default** and adds two routes; no existing route or response changes. Design and rationale: `docs/future/AI-Assistant-Implementation-Prompt.md`.

`GET /assistant/status` returns `{ "enabled": true | false, "reason": null | "disabled" | "not_configured" }`. The frontend hides the assistant entirely when the reason is `disabled` (the kill switch) and shows a "not configured" panel when it is `not_configured`.

`POST /assistant/messages` accepts **identifiers and the user's own text only**. The backend reads every value from the existing services; the browser never supplies a measured number.

```json
{
  "request_id": "0f6b6f3a-9d1e-4c55-a7f2-2c1d8f0e9b11",
  "message": "What does this value mean?",
  "history": [{ "role": "user", "content": "…" }, { "role": "assistant", "content": "…" }],
  "context": {
    "page": "analysis",
    "facility_id": "plo_001",
    "consumer_id": null,
    "site_id": null,
    "metric_id": "mean_p99_lst_contrast",
    "point": null,
    "filters": null,
    "compare_ids": [],
    "scenario_inputs": null,
    "selection": { "text": "+0.29°C", "metric_id": "mean_p99_lst_contrast", "facility_id": "plo_001", "source_id": null, "unit": "°C", "source_component": "thermal-card" }
  },
  "language_hint": "en"
}
```

- `page` is `explore`, `analysis` or `compare`. Ids must match `^[A-Za-z0-9_-]{1,64}$`; an unknown id is dropped with a note to the model, not an error. `consumer_id`, `site_id`, `point` and `scenario_inputs` are used on Explore only. `scenario_inputs` uses the `ScenarioRequest` model, and the backend computes the result with the scenario service.
- Limits: `message` ≤ 2,000 characters, `selection.text` ≤ 1,000, `history` ≤ 6 turns and 6,000 characters in total, body ≤ 16 KB. Unknown fields are rejected.
- `metric_id` values are the RH-10 indicator ids (`mean_p99_lst_contrast`, `p99_lst_contrast_frequency`) plus `valid_observations`, `data_confidence`, `analysis_period`, `opportunity_score`, `confidence_score`, `median_of_scene_median_lst_contrasts`, `reported_energy`, `estimated_delivered_mwh_year`, `indicative_gross_energy_value_eur_year` and `chart_point`. The legacy names `mean_anomaly_c` and `anomaly_frequency` map to the first two.

The response:

```json
{
  "request_id": "0f6b6f3a-9d1e-4c55-a7f2-2c1d8f0e9b11",
  "status": "ok",
  "answer": "…",
  "citations": [{ "id": "kb:p99", "title": "What the p99 temperature contrast means", "url": "https://github.com/…/docs/api-contract.md#thermal-indicators" }],
  "facts_used": ["plo_001.mean_p99_lst_contrast"],
  "context_echo": "Opportunity Analysis · Petrobrazi Refinery · mean p99 lst contrast"
}
```

- `status` is `ok` for a checked model answer; `fallback` when the model's answer failed the checks twice (or was malformed) and a templated summary of the published values is returned instead; `refused` for questions unrelated to HeatHarvest.
- Every answer is checked before it is returned. Each number must come from the facts sent to the model, the knowledge cards, or the user's own input. Claims HeatHarvest never makes are blocked in English and Romanian: recoverable heat or power derived from temperature, confidence percentages, ROI/profit/CO2, guarantees, feasibility or construction suitability, live data, and investment advice. Citations and `facts_used` are limited to ids the request actually supplied.
- Errors: `422` for invalid input, `413` for a body over 16 KB, `429` (`rate_limited`) for per-client or daily limits, `503` (`assistant_unavailable`) when disabled, not configured or the provider fails, `504` (`assistant_timeout`) on a provider timeout. Provider error bodies are never passed on.
- Only curated cards in `backend/app/assistant/knowledge/*.md` with `external_processing: allowed` may be sent to a provider. Nothing derived from the AIM Space package or the sEEnergies layer (RH-26) is included.
- The server keeps no conversation and does not log messages, selections or answers; it logs the request id, status, latency, token counts and the check result.
