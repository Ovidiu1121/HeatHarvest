import sys
from dataclasses import dataclass, field
from pathlib import Path
from typing import Literal

from pydantic import BaseModel, Field, ValidationError

from app.models.facility import ConsumerInventoryStatus, Coordinates, HeatConsumer, OpportunityRanking

# The backend also runs from backend/, while shared GIS lives at the repository root.
REPO_ROOT = str(Path(__file__).resolve().parents[3])
if REPO_ROOT not in sys.path:
    sys.path.append(REPO_ROOT)

from processing.gis.radius_search import find_nearby_consumers  # noqa: E402


RADIUS_KM = 10.0


class ConsumerInventory(BaseModel):
    """RH-11 records and coverage evidence scoped to a facility's 10 km search area."""

    status: Literal["incomplete", "complete"]
    consumers: list[object]
    coverage_source: str | None = None
    coverage_fraction: float | None = Field(default=None, strict=True, ge=0, le=1)


@dataclass
class ConsumerMatchingResult:
    inventory_status: ConsumerInventoryStatus = "unavailable"
    nearby_consumers: list[HeatConsumer] = field(default_factory=list)
    ranking: OpportunityRanking = field(default_factory=OpportunityRanking)


def _coordinate_pair(coordinates: Coordinates) -> tuple[float, float] | None:
    latitude, longitude = coordinates.latitude, coordinates.longitude
    if (
        latitude is not None and -90 <= latitude <= 90
        and longitude is not None and -180 <= longitude <= 180
    ):
        return latitude, longitude
    return None


def match_consumers(
    coordinates: Coordinates, inventory: ConsumerInventory | None
) -> ConsumerMatchingResult:
    result = ConsumerMatchingResult()
    ranking = result.ranking
    reasons = ranking.reasons
    location = _coordinate_pair(coordinates)
    if location is None:
        reasons.append("Facility coordinates are missing or invalid.")
    if inventory is None:
        reasons.append("RH-11 consumer inventory is unavailable.")
        return result

    consumers = []
    for record in inventory.consumers:
        if isinstance(record, dict):
            record = {**record, "distance_km": None}
        try:
            consumer = HeatConsumer.model_validate(record, strict=True)
        except ValidationError:
            continue
        if _coordinate_pair(consumer.coordinates) is not None:
            consumers.append({"coordinates": consumer.coordinates.model_dump(), "consumer": consumer})

    invalid_records = len(consumers) != len(inventory.consumers)
    if invalid_records:
        reasons.append("Some consumer records were excluded because of missing or invalid fields.")

    coverage_source = (inventory.coverage_source or "").strip()
    coverage_fraction = inventory.coverage_fraction
    complete = (
        location is not None
        and inventory.status == "complete"
        and bool(coverage_source)
        and coverage_fraction in (None, 1.0)
        and not invalid_records
    )
    result.inventory_status = "complete" if complete else "incomplete"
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
        return result

    latitude, longitude = location
    nearby = find_nearby_consumers(
        latitude, longitude, consumers, RADIUS_KM, round_distance=False,
    )
    result.nearby_consumers = [
        match["consumer"].model_copy(update={"distance_km": match["distance_km"]})
        for match in nearby
    ]
    if nearby:
        nearest = result.nearby_consumers[0]
        distance = nearby[0]["distance_km"]
        ranking.opportunity_score = 100 * max(0.0, 1 - distance / RADIUS_KM)
        reasons.append(
            f"Nearest identified consumer: {nearest.consumer_id} ({distance:.6g} km)."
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

    return result


def rank_opportunity(
    coordinates: Coordinates, inventory: ConsumerInventory | None
) -> OpportunityRanking:
    return match_consumers(coordinates, inventory).ranking
