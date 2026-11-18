
from .radius_search import find_nearby_consumers


consumers = [
    {
        "name": "Consumer A",
        "coordinates": {
            "latitude": 44.87,
            "longitude": 26.01
        }
    },
    {
        "name": "Consumer B",
        "coordinates": {
            "latitude": 44.90,
            "longitude": 26.01
        }
    },
    {
        "name": "Consumer C",
        "coordinates": {
            "latitude": 45.07,
            "longitude": 26.01
        }
    }
]

results = find_nearby_consumers(
    facility_lat=44.87,
    facility_lon=26.01,
    consumers=consumers,
    radius_km=10
)

print("Consumers within 10 km:")

for consumer in results:
    print(
        consumer["name"],
        "-",
        consumer["distance_km"],
        "km"
    )

assert len(results) == 2
assert results[0]["name"] == "Consumer A"
assert results[1]["name"] == "Consumer B"

print("TEST PASSED")


print("\nTesting different search radii...")

results_2km = find_nearby_consumers(
    44.87, 26.01, consumers, radius_km=2
)

assert len(results_2km) == 1
assert results_2km[0]["name"] == "Consumer A"

print("2 km radius: PASSED")


results_5km = find_nearby_consumers(
    44.87, 26.01, consumers, radius_km=5
)

assert len(results_5km) == 2

print("5 km radius: PASSED")


print("\nTesting invalid radii...")

for invalid_radius in [0, -1, 11, float("nan")]:
    try:
        find_nearby_consumers(
            44.87,
            26.01,
            consumers,
            radius_km=invalid_radius
        )
    except ValueError:
        pass
    else:
        raise AssertionError(
            f"Invalid radius accepted: {invalid_radius}"
        )

print("Invalid radii: PASSED")


print("\nTesting missing coordinates...")

consumers_with_missing_data = consumers + [
    {
        "name": "Unknown Consumer",
        "coordinates": {
            "latitude": None,
            "longitude": None
        }
    }
]

results_missing = find_nearby_consumers(
    44.87,
    26.01,
    consumers_with_missing_data
)

assert len(results_missing) == 2

print("Missing coordinates: PASSED")

print("\nALL TESTS PASSED")

