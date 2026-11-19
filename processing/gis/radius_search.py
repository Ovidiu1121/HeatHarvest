
from math import isfinite
from .distance import haversine_km


def find_nearby_consumers(
    facility_lat: float,
    facility_lon: float,
    consumers: list[dict],
    radius_km: float = 10.0,
    *,
    round_distance: bool = True,
) -> list[dict]:

    if not isfinite(radius_km) or not 0 < radius_km <= 10:
        raise ValueError("Radius must be between 0 and 10 km")

    nearby_consumers = []

    for consumer in consumers:
        coordinates = consumer.get("coordinates", {})

        lat = coordinates.get("latitude")
        lon = coordinates.get("longitude")

        if lat is None or lon is None:
            continue

        distance = haversine_km(
            facility_lat,
            facility_lon,
            lat,
            lon
        )

        if distance <= radius_km:
            nearby_consumers.append({
                **consumer,
                "distance_km": round(distance, 3) if round_distance else distance,
            })

    nearby_consumers.sort(
        key=lambda consumer: consumer["distance_km"]
    )

    return nearby_consumers
