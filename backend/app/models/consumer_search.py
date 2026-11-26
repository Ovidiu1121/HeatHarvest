from typing import Literal

from pydantic import BaseModel, Field

from app.models.facility import ConsumerInventoryStatus, HeatConsumer


# "unknown" stands for consumers whose verification status is missing in the data.
CertaintyFilter = Literal["confirmed", "osm_tagged", "unknown"]


class FilterOption(BaseModel):
    """A filter value present in the search area, with how many consumers have it."""

    value: str
    count: int = Field(ge=0)


class ConsumerSearchResult(BaseModel):
    facility_id: str | None = None
    radius_km: float | None = Field(default=None, description="Only set when searching around a facility")
    inventory_status: ConsumerInventoryStatus
    total: int = Field(ge=0, description="Consumers in the search area before category and verification filters")
    categories: list[FilterOption]
    certainties: list[FilterOption]
    consumers: list[HeatConsumer]
    notes: list[str]
