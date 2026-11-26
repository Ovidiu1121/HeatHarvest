
import csv
import json
from pathlib import Path

from processing.pilot.fetch_osm_perimeters import run_overpass


REPO_ROOT = Path(__file__).resolve().parents[2]

FACILITIES_CSV = (
    REPO_ROOT / "data" / "pilot" / "facilities.csv"
)

OUTPUT_DIR = (
    REPO_ROOT / "data" / "pilot" / "land_screening"
)

OUTPUT_FILE = OUTPUT_DIR / "osm_land_raw.json"

RADIUS_METERS = 10000

LANDUSE_PATTERN = (
    "^(farmland|greenfield|brownfield|meadow|grass)$"
)


def load_facilities():
    with FACILITIES_CSV.open(
        encoding="utf-8-sig", newline=""
    ) as file:
        return list(csv.DictReader(file))


def build_query(facilities):
    parts = []

    for facility in facilities:
        lat = float(facility["latitude"])
        lon = float(facility["longitude"])

        for osm_type in ("way", "relation"):
            parts.append(
                f'{osm_type}'
                f'["landuse"~"{LANDUSE_PATTERN}"]'
                f'(around:{RADIUS_METERS},{lat},{lon});'
            )

    return (
        "[out:json][timeout:90];\n(\n"
        + "\n".join(parts)
        + "\n);\nout geom;"
    )


def main():
    OUTPUT_DIR.mkdir(parents=True, exist_ok=True)

    facilities = load_facilities()

    if not facilities:
        raise ValueError("No facilities found")

    query = build_query(facilities)

    print("========== OSM LAND EXTRACTION ==========")
    print(f"Facilities: {len(facilities)}")
    print(f"Search radius: {RADIUS_METERS} m")

    print("\nRequesting OpenStreetMap data...")

    result = run_overpass(query)

    if "remark" in result:
        raise RuntimeError(result["remark"])

    if "elements" not in result:
        raise RuntimeError("Invalid Overpass response")

    elements = result["elements"]

    unique_elements = {}

    for element in elements:
        key = (element["type"], element["id"])
        unique_elements[key] = element

    result["elements"] = list(unique_elements.values())

    result["attribution"] = (
        "OpenStreetMap contributors, ODbL 1.0"
    )

    OUTPUT_FILE.write_text(
        json.dumps(result, ensure_ascii=False, indent=2),
        encoding="utf-8"
    )

    print("\n========== RESULTS ==========")
    print(f"Retrieved elements: {len(elements)}")
    print(f"Unique elements: {len(unique_elements)}")
    print(
        f"Duplicates removed: "
        f"{len(elements) - len(unique_elements)}"
    )

    for landuse in [
        "farmland",
        "greenfield",
        "brownfield",
        "meadow",
        "grass"
    ]:
        count = sum(
            element.get("tags", {}).get("landuse") == landuse
            for element in unique_elements.values()
        )

        print(f"{landuse}: {count}")

    print(f"\nSaved: {OUTPUT_FILE.name}")


if __name__ == "__main__":
    main()
