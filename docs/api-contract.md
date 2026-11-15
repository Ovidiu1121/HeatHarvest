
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
