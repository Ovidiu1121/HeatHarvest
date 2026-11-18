
from math import radians, sin, cos, sqrt, atan2, isfinite


def haversine_km(
    lat1: float,
    lon1: float,
    lat2: float,
    lon2: float
) -> float:

    coordinates = (lat1, lon1, lat2, lon2)

    if not all(isfinite(value) for value in coordinates):
        raise ValueError("Coordinates must be finite numbers")

    if not (-90 <= lat1 <= 90 and -90 <= lat2 <= 90):
        raise ValueError("Invalid latitude")

    if not (-180 <= lon1 <= 180 and -180 <= lon2 <= 180):
        raise ValueError("Invalid longitude")

    earth_radius_km = 6371.0088

    dlat = radians(lat2 - lat1)
    dlon = radians(lon2 - lon1)

    a = (
        sin(dlat / 2) ** 2
        + cos(radians(lat1))
        * cos(radians(lat2))
        * sin(dlon / 2) ** 2
    )

    a = max(0.0, min(1.0, a))

    c = 2 * atan2(sqrt(a), sqrt(1 - a))

    return earth_radius_km * c
