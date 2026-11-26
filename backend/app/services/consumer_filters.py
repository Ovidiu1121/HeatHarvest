from collections import Counter
from collections.abc import Collection

from pydantic import ValidationError

from app.models.consumer_search import CertaintyFilter, ConsumerSearchResult, FilterOption
from app.models.facility import Facility, HeatConsumer
from app.services.ranking import RADIUS_KM, ConsumerInventory, match_consumers


NOTES = [
    "Verification refers to the site location only; it does not confirm heat demand.",
    "Filters only change which consumers are listed; the preliminary ranking always uses the full "
    f"{RADIUS_KM:g} km baseline.",
]
DISTANCE_NOTE = "Distances are straight-line (haversine) estimates, not validated pipeline routes."
MISSING_COORDINATES_NOTE = "Facility coordinates are missing, so no consumers can be placed within the radius."


def _certainty(consumer: HeatConsumer) -> CertaintyFilter:
    return consumer.certainty or "unknown"


def _options(values: list[str]) -> list[FilterOption]:
    return [FilterOption(value=value, count=count) for value, count in sorted(Counter(values).items())]


def _inventory_consumers(inventory: ConsumerInventory) -> list[HeatConsumer]:
    """Every valid inventory record with coordinates, validated the same way as the matching."""
    consumers = []
    for record in inventory.consumers:
        if isinstance(record, dict):
            record = {**record, "distance_km": None}
        try:
            consumer = HeatConsumer.model_validate(record, strict=True)
        except ValidationError:
            continue
        if consumer.coordinates.latitude is not None and consumer.coordinates.longitude is not None:
            consumers.append(consumer)
    return sorted(consumers, key=lambda consumer: (consumer.name, consumer.consumer_id))


def search_consumers(
    inventory: ConsumerInventory | None,
    facility: Facility | None = None,
    radius_km: float = RADIUS_KM,
    categories: Collection[str] = (),
    certainties: Collection[CertaintyFilter] = (),
) -> ConsumerSearchResult:
    """Consumers in the inventory, or near a facility (nearest first), narrowed by category and verification.

    An empty filter means "all values". Matching and ranking are reused unchanged.
    """
    notes = list(NOTES)
    if facility is None:
        status = "unavailable" if inventory is None else inventory.status
        in_area = [] if inventory is None else _inventory_consumers(inventory)
    else:
        matching = match_consumers(facility.coordinates, inventory)
        status = matching.inventory_status
        in_area = [consumer for consumer in matching.nearby_consumers if consumer.distance_km <= radius_km]
        notes.append(DISTANCE_NOTE)
        if facility.coordinates.latitude is None or facility.coordinates.longitude is None:
            notes.append(MISSING_COORDINATES_NOTE)

    consumers = [
        consumer for consumer in in_area
        if (not categories or consumer.category in categories)
        and (not certainties or _certainty(consumer) in certainties)
    ]
    return ConsumerSearchResult(
        facility_id=facility.facility_id if facility else None,
        radius_km=radius_km if facility else None,
        inventory_status=status,
        total=len(in_area),
        categories=_options([consumer.category for consumer in in_area]),
        certainties=_options([_certainty(consumer) for consumer in in_area]),
        consumers=consumers,
        notes=notes,
    )
