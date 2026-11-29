from datetime import date
from typing import Literal

from pydantic import BaseModel, Field

from app.models.consumer_search import FilterOption
from app.models.facility import ConsumerInventoryStatus, Coordinates, IndustrialData, OpportunityRanking


class ConsumerSummary(BaseModel):
    """Existing consumers within the matching radius of one facility."""

    total: int = Field(ge=0)
    nearest_distance_km: float | None = Field(default=None, ge=0)
    verified: int = Field(ge=0, description="Consumers whose site location is confirmed by a public source")
    by_category: list[FilterOption]


class DevelopmentSiteSummary(BaseModel):
    """RH-39 candidate development sites associated with one facility."""

    availability: Literal["available", "partial", "unavailable"]
    radius_km: float | None = None
    priority: int | None = Field(default=None, ge=0)
    review: int | None = Field(default=None, ge=0)
    reason: str | None = None


class ThermalSummary(BaseModel):
    published: bool
    valid_observations: int = Field(ge=0)
    data_confidence: str
    sensor: str | None = None
    start_date: date | None = None
    end_date: date | None = None


class EvidenceSourceStatus(BaseModel):
    source_id: str
    availability: str
    reason: str | None = None


class FacilityComparison(BaseModel):
    facility_id: str
    name: str
    industrial_sector: str | None = None
    operator: str | None = None
    coordinates: Coordinates
    ranking: OpportunityRanking
    consumer_inventory_status: ConsumerInventoryStatus
    consumers: ConsumerSummary
    development_sites: DevelopmentSiteSummary
    thermal: ThermalSummary
    public_industrial_data: IndustrialData
    evidence_sources: list[EvidenceSourceStatus]
    data_gaps: list[str] = Field(description="Plain-language list of values that are missing for this facility")


class ComparisonResult(BaseModel):
    consumer_radius_km: float
    facilities: list[FacilityComparison]
    notes: list[str]
