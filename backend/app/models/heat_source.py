from pydantic import BaseModel, Field

from app.models.facility import Coordinates, IndustrialData


class ThermalEvidenceSummary(BaseModel):
    published: bool
    valid_observations: int = Field(ge=0)
    data_confidence: str
    mean_anomaly_c: float | None = None
    anomaly_frequency: float | None = Field(default=None, ge=0, le=1)


class NearbyHeatSource(BaseModel):
    facility_id: str
    name: str
    industrial_sector: str | None = None
    operator: str | None = None
    facility_source_url: str | None = None
    coordinates: Coordinates
    distance_km: float = Field(ge=0, description="Straight-line (haversine) distance, not a pipeline route")
    public_industrial_data: IndustrialData
    thermal_evidence: ThermalEvidenceSummary


class HeatSourceSearchResult(BaseModel):
    location: Coordinates
    radius_km: float
    heat_sources: list[NearbyHeatSource]
    notes: list[str]
