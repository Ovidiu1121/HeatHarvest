from datetime import date
from typing import Annotated, Literal

from pydantic import BaseModel, Field, field_validator


DevelopmentSiteStatus = Literal["priority", "review"]
DevelopmentSiteTier = Literal[
    "priority_recent_visual_review",
    "priority_historical_reference_only",
    "infrastructure_review_required",
    "hydrography_review_required",
    "visual_additional_review_required",
    "visual_review_pending",
]
Identifier = Annotated[str, Field(min_length=1, max_length=100)]
Nonnegative = Annotated[float, Field(ge=0, allow_inf_nan=False)]
Percentage = Annotated[float, Field(ge=0, le=100)]
Slope = Annotated[float, Field(ge=0, le=90)]
Count = Annotated[int, Field(ge=0)]
Position = tuple[Annotated[float, Field(ge=-180, le=180)], Annotated[float, Field(ge=-90, le=90)]]
Ring = Annotated[list[Position], Field(min_length=4)]
PolygonCoordinates = Annotated[list[Ring], Field(min_length=1)]


def validate_rings(polygon: PolygonCoordinates) -> None:
    for ring in polygon:
        if ring[0] != ring[-1] or len(set(ring)) < 3:
            raise ValueError("Polygon rings must be closed and contain at least three distinct vertices")


class DevelopmentSitePolygon(BaseModel):
    type: Literal["Polygon"]
    coordinates: PolygonCoordinates

    @field_validator("coordinates")
    @classmethod
    def validate_coordinates(cls, coordinates: PolygonCoordinates) -> PolygonCoordinates:
        validate_rings(coordinates)
        return coordinates


class DevelopmentSiteMultiPolygon(BaseModel):
    type: Literal["MultiPolygon"]
    coordinates: Annotated[list[PolygonCoordinates], Field(min_length=1)]

    @field_validator("coordinates")
    @classmethod
    def validate_coordinates(cls, coordinates: list[PolygonCoordinates]) -> list[PolygonCoordinates]:
        for polygon in coordinates:
            validate_rings(polygon)
        return coordinates


class DevelopmentSiteScreening(BaseModel):
    worldcover_status: str | None
    dynamic_world_status: str | None
    road_status: str | None
    road_access_status: str | None
    terrain_status: str | None
    flood_status: str | None
    flood_hazard_status: str | None
    infrastructure_status: str | None
    hydrography_status: str | None
    worldcover_crop_pct: Percentage | None
    worldcover_grass_pct: Percentage | None
    worldcover_bare_pct: Percentage | None
    area_at_or_below_5_deg_pct: Percentage | None
    flood_nodata_pct: Percentage | None
    road_distance_m: Nonnegative | None
    mean_slope_deg: Slope | None
    protected_areas_passed: bool | None
    protected_area_overlap_ha: Nonnegative | None
    flood_return_period_years: Count | None
    electrical_network: Literal["not_evaluated"] | None


class DevelopmentSiteCurrentReview(BaseModel):
    review_date: date | None
    sentinel2_status: str | None
    anar_f100_status: str | None
    anar_f100_layer_confirmation: str | None
    anar_exact_polygon_overlay: bool | None
    anar_model_coverage_confirmed: bool | None


class DevelopmentSiteHistoricalReview(BaseModel):
    review_date: date | None
    sentinel2_status: str | None
    anar_f100_status: str | None
    geometry_iou_pct: Percentage | None


class DevelopmentSiteAssociation(BaseModel):
    facility_id: Identifier
    distance_km: Nonnegative


class DevelopmentSiteProperties(BaseModel):
    candidate_id: Identifier
    area_ha: Nonnegative | None
    land_use: str | None
    status: DevelopmentSiteStatus
    final_preliminary_tier: DevelopmentSiteTier
    screening: DevelopmentSiteScreening
    visual_review_status: str | None
    current_visual_review: DevelopmentSiteCurrentReview | None
    historical_review: DevelopmentSiteHistoricalReview | None
    review_reasons: list[str]
    associations: list[DevelopmentSiteAssociation] | None
    final_clearance_status: Literal["not_assessed_no_legal_engineering_or_flood_clearance"] | None


class DevelopmentSiteFeature(BaseModel):
    type: Literal["Feature"]
    geometry: DevelopmentSitePolygon | DevelopmentSiteMultiPolygon
    properties: DevelopmentSiteProperties


class DevelopmentSiteCounts(BaseModel):
    priority: Count
    review: Count


class DevelopmentSiteAttribution(BaseModel):
    name: str
    url: str


class DevelopmentSiteCollection(BaseModel):
    type: Literal["FeatureCollection"]
    facility_id: Identifier | None
    radius_km: Nonnegative | None
    max_association_radius_km: Nonnegative | None
    data_status: Literal["available", "partial"]
    counts: DevelopmentSiteCounts
    distance_method: Literal["minimum_polygon_to_facility_footprint"]
    features: list[DevelopmentSiteFeature]
    notes: list[str]
    attribution: list[DevelopmentSiteAttribution]


class DevelopmentSiteError(BaseModel):
    detail: str
