
from datetime import date
from typing import Literal

from pydantic import BaseModel, Field


class Coordinates(BaseModel):
    latitude: float | None = Field(default=None, ge=-90, le=90)
    longitude: float | None = Field(default=None, ge=-180, le=180)


class SatelliteAnalysis(BaseModel):
    sensor: str | None = None
    start_date: date | None = None
    end_date: date | None = None
    valid_observations: int = Field(default=0, ge=0)
    mean_anomaly_c: float | None = None
    anomaly_frequency: float | None = Field(
        default=None, ge=0, le=1
    )
    data_confidence: str = "unknown"
    quality_notes: list[str] = Field(default_factory=list)


class IndustrialData(BaseModel):
    reported_electricity_mwh_per_year: float | None = None
    reported_heat_mwh_per_year: float | None = None
    report_year: int | None = None
    source_url: str | None = None


class HeatConsumer(BaseModel):
    consumer_id: str
    name: str
    category: str
    coordinates: Coordinates
    distance_km: float | None = Field(default=None, ge=0)
    source_name: str | None = None
    source_url: str | None = None
    certainty: Literal["confirmed", "osm_tagged"] | None = None
    notes: str | None = None
    area_m2: float | None = Field(default=None, ge=0, allow_inf_nan=False)
    area_source: Literal["polygon", "bbox", "none"] | None = None


class EnergyScenario(BaseModel):
    assumed_thermal_power_mw: float | None = None
    hours_per_year: float | None = None
    delivered_fraction: float | None = Field(
        default=None, ge=0, le=1
    )
    estimated_delivered_mwh_year: float | None = None
    assumptions_only: bool = True


class OpportunityRanking(BaseModel):
    opportunity_score: float | None = None
    confidence_score: float | None = None
    reasons: list[str] = Field(default_factory=list)


class Facility(BaseModel):
    facility_id: str
    name: str
    industrial_sector: str | None = None
    operator: str | None = None
    facility_source_url: str | None = None
    coordinates: Coordinates
    satellite_analysis: SatelliteAnalysis = Field(
        default_factory=SatelliteAnalysis
    )
    public_industrial_data: IndustrialData = Field(
        default_factory=IndustrialData
    )
    nearby_consumers: list[HeatConsumer] = Field(
        default_factory=list
    )
    energy_scenario: EnergyScenario = Field(
        default_factory=EnergyScenario
    )
    ranking: OpportunityRanking = Field(
        default_factory=OpportunityRanking
    )


ConsumerInventoryStatus = Literal["unavailable", "incomplete", "complete"]


class FacilityResponse(Facility):
    consumer_inventory_status: ConsumerInventoryStatus
