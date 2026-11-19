import sys
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.models.facility import Coordinates, HeatConsumer, OpportunityRanking

# The backend also runs from backend/, while shared GIS lives at the repository root.
REPO_ROOT = str(Path(__file__).resolve().parents[3])
if REPO_ROOT not in sys.path:
    sys.path.append(REPO_ROOT)

from processing.gis.radius_search import find_nearby_consumers  # noqa: E402


RADIUS_KM = 10.0


class ConsumerInventory(BaseModel):
    """RH-11 input scoped to the facility's search area. None represents an absent inventory."""

    status: Literal["incomplete", "complete"]
    consumers: list[object]
    coverage_source: str | None = None
    coverage_fraction: float | None = Field(default=None, strict=True, ge=0, le=1)


def _coordinate_pair(coordinates: Coordinates) -> tuple[float, float] | None:
    latitude, longitude = coordinates.latitude, coordinates.longitude
    if (
        latitude is not None and -90 <= latitude <= 90
        and longitude is not None and -180 <= longitude <= 180
    ):
        return latitude, longitude
    return None


def rank_opportunity(
    coordinates: Coordinates, inventory: ConsumerInventory | None
) -> OpportunityRanking:
    ranking = OpportunityRanking()
    reasons = ranking.reasons
    location = _coordinate_pair(coordinates)
    if location is None:
        reasons.append("Facility coordinates are missing or invalid.")
    if inventory is None:
        reasons.append("RH-11 consumer inventory is unavailable.")
        return ranking

    consumers = []
    for record in inventory.consumers:
        try:
            consumer = HeatConsumer.model_validate(record, strict=True)
        except ValidationError:
            continue
        if _coordinate_pair(consumer.coordinates) is not None:
            consumers.append(consumer.model_dump(exclude={"distance_km"}))

    invalid_records = len(consumers) != len(inventory.consumers)
    if invalid_records:
        reasons.append("Some consumer records were excluded because of missing or invalid fields.")

    coverage_source = (inventory.coverage_source or "").strip()
    coverage_fraction = inventory.coverage_fraction
    complete = (
        inventory.status == "complete"
        and bool(coverage_source)
        and coverage_fraction in (None, 1.0)
        and not invalid_records
    )
    if not complete:
        reasons.append("RH-11 consumer inventory is incomplete for the search area.")
    if coverage_source:
        reasons.append(f"Inventory coverage source: {coverage_source}.")
    else:
        reasons.append("A source documenting inventory coverage is missing.")
    if coverage_fraction is None:
        reasons.append("A verified inventory coverage fraction is unavailable.")
    if inventory.status == "complete" and coverage_fraction not in (None, 1.0):
        reasons.append("The documented coverage fraction does not support complete coverage.")
    if inventory.status == "incomplete" and coverage_fraction == 1.0:
        reasons.append("The coverage fraction conflicts with the incomplete inventory status.")

    if location is None:
        return ranking

    latitude, longitude = location
    nearby = find_nearby_consumers(
        latitude, longitude, consumers, RADIUS_KM, round_distance=False,
    )
    if nearby:
        nearest = nearby[0]
        distance = nearest["distance_km"]
        ranking.opportunity_score = 100 * max(0.0, 1 - distance / RADIUS_KM)
        reasons.append(
            f"Nearest identified consumer: {nearest['consumer_id']} ({distance:.6g} km)."
        )
        if not complete:
            reasons.append("The geographic priority is provisional because coverage is incomplete.")
    elif complete:
        ranking.opportunity_score = 0.0
        reasons.append("No potential consumers were found within 10 km in the complete inventory.")
    else:
        reasons.append("Incomplete coverage prevents confirming that no consumers are within 10 km.")

    if (
        ranking.opportunity_score is not None
        and coverage_source
        and coverage_fraction is not None
        and not invalid_records
        and (coverage_fraction < 1.0 or complete)
    ):
        ranking.confidence_score = 100 * coverage_fraction

    return ranking
