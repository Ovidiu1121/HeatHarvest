
import csv
import json
from itertools import combinations
from pathlib import Path

from pyproj import Transformer
from shapely import transform
from shapely.geometry import shape


REPO_ROOT = Path(__file__).resolve().parents[2]

DATA_DIR = REPO_ROOT / "data" / "pilot" / "land_screening"

INPUT_FILE = DATA_DIR / "osm_land_prepared.geojson"
OUTPUT_FILE = DATA_DIR / "osm_land_overlap_report.csv"

MIN_OVERLAP_M2 = 1
NEAR_DUPLICATE_THRESHOLD = 0.90
CONTAINMENT_THRESHOLD = 0.95

to_metric = Transformer.from_crs(
    "EPSG:4326",
    "EPSG:32635",
    always_xy=True
)


def load_candidates():
    data = json.loads(
        INPUT_FILE.read_text(encoding="utf-8")
    )

    candidates = []

    for feature in data["features"]:
        geometry = shape(feature["geometry"])

        metric_geometry = transform(
            geometry,
            to_metric.transform,
            interleaved=False
        )

        candidates.append({
            "candidate_id": feature["properties"]["candidate_id"],
            "landuse": feature["properties"]["landuse"],
            "geometry": metric_geometry,
            "area": metric_geometry.area
        })

    return candidates


def classify_overlap(ratio_a, ratio_b):
    if (
        ratio_a >= NEAR_DUPLICATE_THRESHOLD
        and ratio_b >= NEAR_DUPLICATE_THRESHOLD
    ):
        return "potential_duplicate"

    if (
        ratio_a >= CONTAINMENT_THRESHOLD
        or ratio_b >= CONTAINMENT_THRESHOLD
    ):
        return "near_containment"

    return "partial_overlap"


def main():
    candidates = load_candidates()

    overlaps = []

    potential_duplicates = 0
    near_containments = 0
    partial_overlaps = 0

    print("========== LAND OVERLAP ANALYSIS ==========")
    print(f"Candidates: {len(candidates)}")

    for a, b in combinations(candidates, 2):

        if not a["geometry"].intersects(b["geometry"]):
            continue

        intersection = a["geometry"].intersection(
            b["geometry"]
        )

        overlap_area = intersection.area

        if overlap_area < MIN_OVERLAP_M2:
            continue

        ratio_a = overlap_area / a["area"]
        ratio_b = overlap_area / b["area"]

        classification = classify_overlap(
            ratio_a,
            ratio_b
        )

        if classification == "potential_duplicate":
            potential_duplicates += 1

        elif classification == "near_containment":
            near_containments += 1

        else:
            partial_overlaps += 1

        overlaps.append({
            "candidate_a": a["candidate_id"],
            "candidate_b": b["candidate_id"],
            "landuse_a": a["landuse"],
            "landuse_b": b["landuse"],
            "area_a_ha": round(a["area"] / 10000, 4),
            "area_b_ha": round(b["area"] / 10000, 4),
            "overlap_area_ha": round(
                overlap_area / 10000, 4
            ),
            "overlap_a_percent": round(
                ratio_a * 100, 2
            ),
            "overlap_b_percent": round(
                ratio_b * 100, 2
            ),
            "classification": classification
        })

    overlaps.sort(
        key=lambda row: row["overlap_area_ha"],
        reverse=True
    )

    fields = [
        "candidate_a",
        "candidate_b",
        "landuse_a",
        "landuse_b",
        "area_a_ha",
        "area_b_ha",
        "overlap_area_ha",
        "overlap_a_percent",
        "overlap_b_percent",
        "classification"
    ]

    with OUTPUT_FILE.open(
        "w", newline="", encoding="utf-8"
    ) as file:

        writer = csv.DictWriter(
            file,
            fieldnames=fields
        )

        writer.writeheader()
        writer.writerows(overlaps)

    affected_candidates = {
        row[key]
        for row in overlaps
        for key in ("candidate_a", "candidate_b")
    }

    print("\n========== RESULTS ==========")

    print(f"Candidates: {len(candidates)}")
    print(f"Overlapping pairs: {len(overlaps)}")
    print(f"Affected candidates: {len(affected_candidates)}")
    print(f"Potential duplicates: {potential_duplicates}")
    print(f"Near containments: {near_containments}")
    print(f"Partial overlaps: {partial_overlaps}")
    print("Candidates removed: 0")

    print(f"\nSaved: {OUTPUT_FILE.name}")


if __name__ == "__main__":
    main()
