
import csv
import json
from pathlib import Path

from shapely.geometry import Point, mapping
from shapely.ops import unary_union
from shapely import transform
from pyproj import Transformer


REPO_ROOT = Path(__file__).resolve().parents[2]

FACILITIES_CSV = REPO_ROOT / "data" / "pilot" / "facilities.csv"

OUTPUT_DIR = REPO_ROOT / "data" / "pilot" / "land_screening"

RADIUS_KM = 10

to_metric = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:32635",
    always_xy=True
)

to_geographic = Transformer.from_crs(
    "EPSG:32635",
    "EPSG:4326",
    always_xy=True
)


def load_facilities():
    with FACILITIES_CSV.open(
        encoding="utf-8-sig", newline=""
    ) as file:
        return list(csv.DictReader(file))


def save_geojson(path, features):
    data = {
        "type": "FeatureCollection",
        "features": features
    }

    path.write_text(
        json.dumps(data, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    facilities = load_facilities()

    if not facilities:
        raise ValueError("No facilities found")

    buffers = []
    buffer_features = []
    facility_ids = []

    for facility in facilities:

        facility_id = facility["facility_id"]
        latitude = float(facility["latitude"])
        longitude = float(facility["longitude"])

        point = Point(longitude, latitude)

        metric_point = transform(
    point,
    to_metric.transform,
    interleaved=False
)

        buffer = metric_point.buffer(
            RADIUS_KM * 1000,
            quad_segs=64
        )

        buffers.append(buffer)
        facility_ids.append(facility_id)

        geographic_buffer = transform(
    buffer,
    to_geographic.transform,
    interleaved=False
)

        buffer_features.append({
            "type": "Feature",
            "geometry": mapping(geographic_buffer),
            "properties": {
                "facility_id": facility_id,
                "name": facility["name"],
                "radius_km": RADIUS_KM,
                "area_km2": round(
                    buffer.area / 1_000_000, 2
                )
            }
        })

        print(f"Buffer created: {facility_id}")

    combined_area = unary_union(buffers)

    combined_geographic = transform(
    combined_area,
    to_geographic.transform,
    interleaved=False
)

    total_area = sum(
        buffer.area for buffer in buffers
    ) / 1_000_000

    combined_area_km2 = (
        combined_area.area / 1_000_000
    )

    combined_feature = {
        "type": "Feature",
        "geometry": mapping(combined_geographic),
        "properties": {
            "name": "HeatHarvest combined search area",
            "facility_ids": facility_ids,
            "facility_count": len(facilities),
            "radius_km": RADIUS_KM,
            "area_km2": round(combined_area_km2, 2),
            "status": "preliminary_geographic_search"
        }
    }

    save_geojson(
        OUTPUT_DIR / "facility_search_buffers.geojson",
        buffer_features
    )

    save_geojson(
        OUTPUT_DIR / "combined_search_area.geojson",
        [combined_feature]
    )

    print("\n========== SEARCH AREA ==========")
    print(f"Facilities: {len(facilities)}")
    print(f"Radius: {RADIUS_KM} km")
    print(f"Total buffer area: {total_area:.2f} km2")
    print(f"Combined area: {combined_area_km2:.2f} km2")
    print(f"Geometry type: {combined_area.geom_type}")

    print("\nGeoJSON files generated successfully.")


if __name__ == "__main__":
    main()
