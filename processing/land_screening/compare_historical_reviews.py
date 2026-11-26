import argparse
import csv
import json
from collections import Counter
from pathlib import Path

from pyproj import Transformer
from shapely import transform
from shapely.geometry import shape

BASE = Path("data/pilot/land_screening")
TIERS = {"preliminary_priority", "infrastructure_review_required"}
IOU_THRESHOLD = 0.99  # Triage only; never automatic visual clearance.
PROJECT = Transformer.from_crs("EPSG:4326", "EPSG:32635", always_xy=True).transform


def load_features(path):
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    if data.get("type") != "FeatureCollection":
        raise ValueError(f"Expected FeatureCollection: {path}")
    return data


def unique_index(items, key):
    result = {}
    for item in items:
        k = key(item)
        if k in result:
            raise ValueError(f"Duplicate identifier: {k}")
        result[k] = item
    return result


def metric_geometry(feature):
    geom = shape(feature["geometry"])
    if geom.is_empty or not geom.is_valid or geom.geom_type not in {"Polygon", "MultiPolygon"}:
        raise ValueError("Invalid polygon geometry: " + str(feature["properties"]))
    return transform(geom, PROJECT, interleaved=False)


def write_csv(path, rows, columns):
    with path.open("w", encoding="utf-8-sig", newline="") as fp:
        writer = csv.DictWriter(fp, fieldnames=columns, extrasaction="ignore")
        writer.writeheader()
        writer.writerows(rows)


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--input", type=Path, default=BASE / "osm_land_facility_results.geojson")
    parser.add_argument("--historical", type=Path,
                        default=BASE / "petrobrazi_reference/RH39_Petrobrazi_Final_Preliminary_22.geojson")
    parser.add_argument("--reviews", type=Path,
                        default=BASE / "petrobrazi_reference/RH39_Petrobrazi_Visual_Review_22_Final.csv")
    parser.add_argument("--output-dir", type=Path, default=BASE)
    args = parser.parse_args()

    data = load_features(args.input)
    historical = load_features(args.historical)["features"]
    current = unique_index(data["features"],
                           lambda f: f"{f['properties']['osm_type']}/{f['properties']['osm_id']}")
    old = unique_index(historical, lambda f: f["properties"]["osm_id"])
    with args.reviews.open(encoding="utf-8-sig", newline="") as fp:
        reviews = unique_index(csv.DictReader(fp), lambda r: r["site_id"])
    old_sites = unique_index(historical, lambda f: f["properties"]["site_id"])
    if set(old_sites) != set(reviews):
        raise ValueError("Historical GeoJSON and review CSV contain different site IDs")
    for sid, feat in old_sites.items():
        p = feat["properties"]
        for k in ("sentinel2_review", "anar_f100_review", "review_notes", "final_preliminary_status"):
            if p[k] != reviews[sid][k]:
                raise ValueError(f"Historical review mismatch: {sid}, {k}")

    comparison = []
    queue = []
    counts = Counter()
    for osm_id, feat in current.items():
        p = feat["properties"]
        tier = p["facility_association_tier"]
        p["historical_review_match_status"] = "no_historical_osm_match"
        p["historical_review_reference"] = None
        action = "full_visual_review"
        if osm_id in old:
            previous = old[osm_id]
            prev = previous["properties"]
            row = reviews[prev["site_id"]]
            g1, g2 = metric_geometry(previous), metric_geometry(feat)
            iou = g1.intersection(g2).area / g1.union(g2).area
            exact = shape(previous["geometry"]).equals(shape(feat["geometry"]))
            match = ("exact_geometry" if exact else
                     "near_geometry_reference_only" if iou >= IOU_THRESHOLD else
                     "different_geometry_reference_only")
            p["historical_review_match_status"] = match
            reference = {
                "historical_site_id": prev["site_id"],
                "historical_review_date": prev.get("review_date"),
                "historical_sentinel2_review": row["sentinel2_review"],
                "historical_anar_f100_review": row["anar_f100_review"],
                "historical_review_notes": row["review_notes"],
                "historical_final_preliminary_status": row["final_preliminary_status"],
                "geometry_iou_pct": round(iou * 100, 6),
                "geometry_symmetric_difference_m2": round(g1.symmetric_difference(g2).area, 3),
                "geometry_current_outside_historical_m2": round(g2.difference(g1).area, 3),
                "geometry_exact": exact,
                "historical_review_limitations": prev.get("manual_review_limitations"),
            }
            p["historical_review_reference"] = reference
            comparison.append({"osm_id": osm_id, "candidate_id": p["candidate_id"],
                               "current_tier": tier, "match_status": match, **reference})
            if iou >= IOU_THRESHOLD:
                favorable = (row["sentinel2_review"] == "consistent" and
                             row["anar_f100_review"] == "no_visible_overlap")
                action = ("reconfirm_historical_favorable" if favorable else
                          "recheck_historical_concern")
            else:
                action = "full_visual_review_changed_geometry"

        if tier not in TIERS:
            p["manual_review_action"] = "not_in_current_review_queue"
            counts["not_in_queue"] += 1
            continue

        # Even exact geometry does not prove that the historical observation remains current.
        # Keep historical observations separately from the current review fields.
        p["manual_review_action"] = action
        p["manual_review_current_status"] = "pending"
        counts[(tier, action)] += 1
        pt = shape(feat["geometry"]).representative_point()
        ref = p["historical_review_reference"] or {}
        queue.append({
            "candidate_id": p["candidate_id"], "osm_id": osm_id,
            "current_tier": tier, "review_action": action,
            "latitude": round(pt.y, 7), "longitude": round(pt.x, 7),
            "area_ha": p["area_ha"], "nearest_facility": p["nearest_facility_id"],
            "nearest_perimeter_distance_m": p["nearest_facility_perimeter_distance_m"],
            "geometry_review_flags": p.get("geometry_review_flags"),
            "infrastructure_review_flags": ";".join(p.get("infrastructure_review_flags") or []),
            "osm_url": p.get("osm_url"),
            **ref,
            "current_sentinel2_review": "", "current_anar_f100_review": "",
            "current_review_notes": "", "current_review_date": "",
        })

    for osm_id in old.keys() - current.keys():
        comparison.append({"osm_id": osm_id, "historical_site_id": old[osm_id]["properties"]["site_id"],
                           "match_status": "historical_id_not_found"})
    action_order = {"full_visual_review": 0, "full_visual_review_changed_geometry": 0,
                    "recheck_historical_concern": 1, "reconfirm_historical_favorable": 2}
    queue.sort(key=lambda r: (r["current_tier"] != "preliminary_priority",
                              action_order[r["review_action"]], r["candidate_id"]))
    comparison.sort(key=lambda r: r["historical_site_id"])

    args.output_dir.mkdir(parents=True, exist_ok=True)
    reference_cols = ["historical_site_id", "historical_review_date",
                      "historical_sentinel2_review", "historical_anar_f100_review",
                      "historical_review_notes", "historical_final_preliminary_status",
                      "geometry_iou_pct", "geometry_symmetric_difference_m2",
                      "geometry_current_outside_historical_m2", "geometry_exact",
                      "historical_review_limitations"]
    write_csv(args.output_dir / "osm_land_historical_comparison.csv", comparison,
              ["osm_id", "candidate_id", "current_tier", "match_status"] + reference_cols)
    write_csv(args.output_dir / "osm_land_manual_review_queue.csv", queue,
              ["candidate_id", "osm_id", "current_tier", "review_action", "latitude", "longitude",
               "area_ha", "nearest_facility", "nearest_perimeter_distance_m", "geometry_review_flags",
               "infrastructure_review_flags", "osm_url"] + reference_cols +
              ["current_sentinel2_review", "current_anar_f100_review",
               "current_review_notes", "current_review_date"])
    path = args.output_dir / "osm_land_review_reference_results.geojson"
    path.write_text(json.dumps(data, ensure_ascii=False, allow_nan=False, indent=2), encoding="utf-8")
    print("========== HISTORICAL VISUAL REVIEW COMPARISON ==========")
    print(f"Current candidates: {len(current)}")
    print(f"Historical candidates: {len(old)}")
    print(f"Matched OSM IDs: {len(old.keys() & current.keys())}")
    for k, n in sorted(Counter(r["match_status"] for r in comparison).items()):
        print(f"{k}: {n}")
    print(f"Manual review queue: {len(queue)}")
    for (tier, action), n in sorted((k, n) for k, n in counts.items() if isinstance(k, tuple)):
        print(f"{tier}: {action}: {n}")
    print("Historical observations automatically accepted as current: 0")
    print("Saved: osm_land_historical_comparison.csv")
    print("Saved: osm_land_manual_review_queue.csv")
    print("Saved: osm_land_review_reference_results.geojson")


if __name__ == "__main__":
    main()
