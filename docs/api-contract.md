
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
- coordinates: Geographic coordinates
- satellite_analysis: Thermal satellite information
- public_industrial_data: Public industrial information
- nearby_consumers: Potential heat consumers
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

### EnergyScenario
- assumed_thermal_power_mw
- hours_per_year
- delivered_fraction
- estimated_delivered_mwh_year
- assumptions_only

### OpportunityRanking
- opportunity_score
- confidence_score
- reasons

## Shared Rules

1. Missing numerical data must be represented as null, not 0.
2. Dates use the YYYY-MM-DD format.
3. Distances are expressed in kilometres.
4. Energy values are expressed in MWh.
5. Thermal power values are expressed in MW.
6. Temperatures and anomalies are expressed in Celsius.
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
