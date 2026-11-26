
import json
from collections import Counter
from pathlib import Path

from pyproj import Transformer
from shapely import make_valid, transform
from shapely.geometry import (
    Polygon,
    LineString,
    mapping,
    shape
)
from shapely.ops import unary_union, polygonize_full


REPO_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = REPO_ROOT / "data" / "pilot" / "land_screening"

INPUT_FILE = DATA_DIR / "osm_land_raw.json"
SEARCH_AREA_FILE = DATA_DIR / "combined_search_area.geojson"
OUTPUT_FILE = DATA_DIR / "osm_land_prepared.geojson"
REPORT_FILE = DATA_DIR / "osm_land_preparation_report.json"

MIN_AREA_HA = 0.5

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


def polygonal_part(geometry):
    if geometry.is_empty:
        return Polygon()

    if geometry.geom_type in ("Polygon", "MultiPolygon"):
        return geometry

    if hasattr(geometry, "geoms"):
        polygons = [
            polygonal_part(part)
            for part in geometry.geoms
        ]

        return unary_union([
            polygon
            for polygon in polygons
            if not polygon.is_empty
        ])

    return Polygon()


def read_coordinates(geometry):
    return [
        (point["lon"], point["lat"])
        for point in geometry
    ]


def build_way(element):
    coordinates = read_coordinates(
        element.get("geometry", [])
    )

    if len(coordinates) < 4:
        raise ValueError("Insufficient coordinates")

    if coordinates[0] != coordinates[-1]:
        raise ValueError("Open way")

    return Polygon(coordinates)


def build_rings(lines):
    if not lines:
        return []

    polygons, cuts, dangles, invalid = polygonize_full(lines)

    if any(
        not part.is_empty
        for part in (cuts, dangles, invalid)
    ):
        raise ValueError("Incomplete relation rings")

    return [
        Polygon(polygon.exterior)
        for polygon in polygons.geoms
    ]


def build_relation(element):
    outer_lines = []
    inner_lines = []

    for member in element.get("members", []):
        role = member.get("role", "")

        if role not in ("outer", "inner"):
            if member.get("type") == "way":
                raise ValueError("Unsupported relation role")
            continue

        coordinates = read_coordinates(
            member.get("geometry", [])
        )

        if len(coordinates) < 2:
            raise ValueError("Missing member geometry")

        line = LineString(coordinates)

        if role == "outer":
            outer_lines.append(line)
        else:
            inner_lines.append(line)

    outer_polygons = build_rings(outer_lines)
    inner_polygons = build_rings(inner_lines)

    if not outer_polygons:
        raise ValueError("No outer polygon")

    holes = {i: [] for i in range(len(outer_polygons))}

    for inner in inner_polygons:
        containers = [
            i for i, outer in enumerate(outer_polygons)
            if outer.covers(inner)
        ]

        if not containers:
            raise ValueError("Inner ring outside outer rings")

        index = min(
            containers,
            key=lambda i: outer_polygons[i].area
        )

        holes[index].append(inner)

    result = []

    for i, outer in enumerate(outer_polygons):
        if holes[i]:
            outer = outer.difference(
                unary_union(holes[i])
            )

        result.append(outer)

    return unary_union(result)


def build_geometry(element):
    tags = element.get("tags", {})

    if tags.get("area") == "no":
        raise ValueError("Non-area OSM object")

    if element["type"] == "way":
        geometry = build_way(element)

    elif element["type"] == "relation":
        geometry = build_relation(element)

    else:
        raise ValueError("Unsupported OSM type")

    geometry = polygonal_part(make_valid(geometry))

    if geometry.is_empty:
        raise ValueError("Empty polygon")

    return geometry


def load_search_area():
    data = json.loads(
        SEARCH_AREA_FILE.read_text(encoding="utf-8")
    )

    geometry = unary_union([
        shape(feature["geometry"])
        for feature in data["features"]
    ])

    return transform(
        geometry,
        to_metric.transform,
        interleaved=False
    )


def main():
    data = json.loads(
        INPUT_FILE.read_text(encoding="utf-8")
    )

    elements = data["elements"]
    search_area = load_search_area()

    features = []
    skipped = []
    statistics = Counter()
    landuse_counts = Counter()
    geometry_index = {}

    elements = sorted(
        elements,
        key=lambda element: (
            element["type"] != "relation",
            element["id"]
        )
    )

    print("========== OSM GEOMETRY PREPARATION ==========")
    print(f"Input elements: {len(elements)}")

    for element in elements:

        osm_type = element["type"]
        osm_id = element["id"]

        candidate_id = f"osm_{osm_type}_{osm_id}"

        tags = element.get("tags", {})
        landuse = tags.get("landuse", "unknown")

        try:
            geometry = build_geometry(element)

            metric_geometry = transform(
                geometry,
                to_metric.transform,
                interleaved=False
            )

            source_area_ha = metric_geometry.area / 10000

            clipped = metric_geometry.intersection(
                search_area
            )

            clipped = polygonal_part(
                make_valid(clipped)
            )

            if clipped.is_empty:
                statistics["outside_search_area"] += 1
                continue

            area_ha = clipped.area / 10000

            if area_ha < MIN_AREA_HA:
                statistics["below_minimum_area"] += 1
                continue

            key = tuple(clipped.bounds)

            duplicate = None

            for existing_geometry, index in geometry_index.get(
                key, []
            ):
                if clipped.equals(existing_geometry):
                    duplicate = index
                    break

            if duplicate is not None:
                statistics["duplicate_geometry"] += 1

                features[duplicate]["properties"][
                    "duplicate_osm_objects"
                ].append({
                    "osm_type": osm_type,
                    "osm_id": osm_id,
                    "landuse": landuse
                })

                continue

            geographic_geometry = transform(
                clipped,
                to_geographic.transform,
                interleaved=False
            )

            feature = {
                "type": "Feature",
                "geometry": mapping(geographic_geometry),
                "properties": {
                    "candidate_id": candidate_id,
                    "osm_type": osm_type,
                    "osm_id": osm_id,
                    "landuse": landuse,
                    "source_area_ha": round(
                        source_area_ha, 4
                    ),
                    "area_ha": round(area_ha, 4),
                    "clipped_to_search_area": (
                        not metric_geometry.equals(clipped)
                    ),
                    "duplicate_osm_objects": [],
                    "screening_status": (
                        "pending_geographic_screening"
                    ),
                    "visual_review_status": "not_reviewed",
                    "anar_review_status": "not_reviewed",
                    "source": "OpenStreetMap",
                    "osm_url": (
                        f"https://www.openstreetmap.org/"
                        f"{osm_type}/{osm_id}"
                    )
                }
            }

            geometry_index.setdefault(key, []).append(
                (clipped, len(features))
            )

            features.append(feature)

            statistics["accepted"] += 1
            landuse_counts[landuse] += 1

        except Exception as error:
            statistics["geometry_error"] += 1

            skipped.append({
                "candidate_id": candidate_id,
                "reason": str(error)
            })

    output = {
        "type": "FeatureCollection",
        "attribution": (
            "OpenStreetMap contributors, ODbL 1.0"
        ),
        "features": features
    }

    report = {
        "input_elements": len(elements),
        "minimum_area_ha": MIN_AREA_HA,
        "accepted_candidates": len(features),
        "statistics": dict(statistics),
        "landuse_counts": dict(landuse_counts),
        "geometry_errors": skipped
    }

    OUTPUT_FILE.write_text(
        json.dumps(output, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    REPORT_FILE.write_text(
        json.dumps(report, indent=2, ensure_ascii=False),
        encoding="utf-8"
    )

    print("\n========== RESULTS ==========")

    print(f"Input elements: {len(elements)}")

    print(
        "Geometry errors:",
        statistics["geometry_error"]
    )

    print(
        "Outside search area:",
        statistics["outside_search_area"]
    )

    print(
        "Below minimum area:",
        statistics["below_minimum_area"]
    )

    print(
        "Duplicate geometries:",
        statistics["duplicate_geometry"]
    )

    print(f"Prepared candidates: {len(features)}")

    print("\n========== LANDUSE ==========")

    for landuse, count in landuse_counts.items():
        print(f"{landuse}: {count}")

    print(f"\nSaved: {OUTPUT_FILE.name}")
    print(f"Saved: {REPORT_FILE.name}")


if __name__ == "__main__":
    main()
