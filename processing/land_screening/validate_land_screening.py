"""Validate RH-39 exported datasets without modifying any input files."""
import argparse
import json
import math
from collections import Counter
from itertools import combinations
from pathlib import Path

from pyproj import Transformer
from shapely import transform
from shapely.geometry import shape

ROOT = Path(__file__).resolve().parents[2]
PRIORITY = {"priority_recent_visual_review", "priority_historical_reference_only"}
REVIEW = {"hydrography_review_required", "infrastructure_review_required", "visual_additional_review_required"}
OTHER = "not_evaluated_infrastructure"
BASELINE = {OTHER: 158, "hydrography_review_required": 1,
            "infrastructure_review_required": 10, "visual_additional_review_required": 2,
            "priority_recent_visual_review": 4, "priority_historical_reference_only": 9}


def require(condition, message):
    if not condition:
        raise ValueError(message)


def read_collection(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    require(data["type"] == "FeatureCollection", f"Not a FeatureCollection: {path}")
    indexed = {}
    for feature in data["features"]:
        require(feature["type"] == "Feature", f"Invalid feature type: {path}")
        cid = feature["properties"]["candidate_id"]
        require(cid not in indexed, f"Duplicate candidate ID: {cid} in {path.name}")
        indexed[cid] = feature
    return data, indexed


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--data-dir", type=Path, default=ROOT / "data/pilot/land_screening")
    parser.add_argument("--pilot-baseline", action="store_true", help="Also check fixed counts for the November 2026 Ploiesti snapshot.")
    args = parser.parse_args()
    folder = args.data_dir
    data, results = read_collection(folder / "osm_land_final_results.geojson")
    _, shortlist = read_collection(folder / "osm_land_final_shortlist.geojson")
    _, review = read_collection(folder / "osm_land_final_review.geojson")
    _, previous = read_collection(folder / "osm_land_hydrography_results.geojson")
    require(results.keys() == previous.keys(), "Candidate universe changed after hydrography")
    require(not (shortlist.keys() & review.keys()), "Shortlist and review overlap")
    require(bool(results), "Empty final results")
    project = Transformer.from_crs(4326, 32635, always_xy=True).transform
    geometries, identities = {}, set()
    tiers = Counter()
    total_pairs = priority_pairs = current_reviews = 0
    for cid, feature in results.items():
        p = feature["properties"]
        old = previous[cid]
        require(feature["geometry"] == old["geometry"], f"Geometry changed: {cid}")
        require(all(k in p and p[k] == value for k, value in old["properties"].items()
                    if k != "manual_review_current_status"), f"Previous attribute changed or lost: {cid}")
        g = shape(feature["geometry"])
        require(g.geom_type in {"Polygon", "MultiPolygon"} and g.is_valid and not g.is_empty,
                f"Invalid polygon: {cid}")
        require(all(math.isfinite(v) for v in g.bounds), f"Nonfinite bounds: {cid}")
        require(abs(transform(g, project, interleaved=False).area / 10000 - p["area_ha"]) <= 0.0001,
                f"Area mismatch: {cid}")
        geometries[cid] = g
        identity = (p["osm_type"], p["osm_id"])
        require(identity not in identities, f"Duplicate OSM object: {identity}")
        identities.add(identity)
        tier = p["final_preliminary_tier"]
        tiers[tier] += 1
        require(tier in PRIORITY | REVIEW | {OTHER}, f"Unknown final tier: {cid}")
        require(p["final_preliminary_priority"] is (tier in PRIORITY), f"Priority flag mismatch: {cid}")
        require((cid in shortlist) == (tier in PRIORITY), f"Shortlist mismatch: {cid}")
        require((cid in review) == (tier in REVIEW), f"Review list mismatch: {cid}")
        for subset in (shortlist, review):
            if cid in subset:
                require(subset[cid] == feature, f"Subset feature differs: {cid}")
        require(p["final_clearance_status"] == "not_assessed_no_legal_engineering_or_flood_clearance", f"Unexpected clearance: {cid}")
        require(p["electrical_network_automated_screening"] == "not_evaluated", f"Unexpected electrical screening: {cid}")
        evidence = p.get("current_visual_review_evidence")
        current_reviews += bool(evidence)
        if tier == "priority_recent_visual_review":
            require(bool(evidence), f"Missing current evidence: {cid}")
        if tier == "priority_historical_reference_only":
            require(not evidence and p["historical_reference_reused_for_priority"] is True and
                    p["historical_review_reference"]["geometry_iou_pct"] >= 99,
                    f"Invalid historical reference: {cid}")
        if tier in PRIORITY:
            for key in ("wc_shortlist_pass", "dw_screening_pass", "road_terrain_protected_screening_pass",
                        "flood_preliminary_continue", "infrastructure_screening_pass"):
                require(p.get(key) in (True, 1), f"Priority despite failed {key}: {cid}")
            require(p["hydro_adjusted_tier"] == "preliminary_priority", f"Priority despite hydro review: {cid}")
        pairs = p["associated_facilities"]
        require(len(pairs) == p["associated_facility_count"], f"Facility count mismatch: {cid}")
        require(len({a["facility_id"] for a in pairs}) == len(pairs), f"Duplicate facility pair: {cid}")
        distances = [a["distance_to_perimeter_m"] for a in pairs]
        require(all(math.isfinite(d) and 0 <= d <= p["facility_association_radius_m"] for d in distances), f"Distance outside radius: {cid}")
        require(distances == sorted(distances), f"Unsorted facility distances: {cid}")
        if pairs:
            require(p["nearest_facility_id"] == pairs[0]["facility_id"] and
                    p["nearest_facility_perimeter_distance_m"] == distances[0], f"Nearest facility mismatch: {cid}")
        total_pairs += len(pairs)
        if tier in PRIORITY:
            priority_pairs += len(pairs)
    require((shortlist.keys() | review.keys()) <= results.keys(), "Unknown subset candidate")
    for (aid, a), (bid, b) in combinations(geometries.items(), 2):
        require(not a.equals(b), f"Duplicate geometry: {aid}, {bid}")
    require(dict(tiers) == data["final_screening"]["counts"], "Metadata counts mismatch")
    if args.pilot_baseline:
        require(dict(tiers) == BASELINE and len(results) == 184 and len(shortlist) == 13 and len(review) == 13,
                "Pilot baseline counts changed")
        require((total_pairs, priority_pairs, current_reviews) == (606, 60, 7), "Pilot baseline pair/evidence counts changed")
    print("========== RH-39 FINAL DATA VALIDATION ==========")
    print(f"Candidates: {len(results)}; priority: {len(shortlist)}; additional review: {len(review)}")
    print(f"Geographic pairs: {total_pairs}; priority pairs: {priority_pairs}; current visual observations: {current_reviews}")
    print("PASS: unique IDs and geometries, valid polygons, area, subset consistency,")
    print("      preservation of previous attributes, priority gates, geographic pairs and evidence.")
    if args.pilot_baseline:
        print("PASS: November 2026 pilot baseline")
    print("Scope: output consistency only; not a legal, engineering or flood clearance test.")


if __name__ == "__main__":
    main()
