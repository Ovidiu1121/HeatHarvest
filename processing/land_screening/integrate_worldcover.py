"""Join RH-39 WorldCover results to the original candidate geometries."""
import argparse
import csv
import json
import math
from collections import Counter
from pathlib import Path

DATA_DIR = Path(__file__).resolve().parents[2] / "data" / "pilot" / "land_screening"
CLASSES = ("tree", "shrub", "grass", "crop", "built", "bare", "water", "wetland")
METADATA = {
    "wc_min_potential_pct": 90,
    "wc_max_built_pct": 5,
    "wc_min_coverage_pct": 95,
    "screening_max_area_ha": 100,
    "wc_year": 2021,
    "wc_scale_m": 10,
    "wc_crs": "EPSG:32635",
    "wc_source": "ESA WorldCover v200",
}
FLOAT_FIELDS = (
    "wc_total_ha", "wc_valid_ha", "wc_potential_ha",
    "wc_potential_pct", "wc_coverage_pct",
) + tuple(f"wc_{c}_{unit}" for c in CLASSES for unit in ("ha", "pct"))
INT_FIELDS = ("wc_screening_pass", "wc_shortlist_pass",
              "wc_min_potential_pct", "wc_max_built_pct",
              "wc_min_coverage_pct", "screening_max_area_ha",
              "wc_year", "wc_scale_m")
TEXT_FIELDS = ("wc_screening_status", "wc_source", "wc_license",
               "wc_attribution", "wc_crs", "wc_pct_denominator")


def require(condition, message):
    if not condition:
        raise ValueError(message)


def load_results(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        reader = csv.DictReader(file)
        required = {"candidate_id", "area_ha", "landuse", *FLOAT_FIELDS,
                    *INT_FIELDS, *TEXT_FIELDS}
        require(required <= set(reader.fieldnames or []), "Missing CSV columns")
        rows = {}
        for row in reader:
            cid = row["candidate_id"]
            require(bool(cid) and cid not in rows, f"Invalid/duplicate CSV ID: {cid}")
            rows[cid] = row
    return rows


def parse_metrics(row, properties):
    cid = row["candidate_id"]
    require(row["landuse"] == properties["landuse"], f"Landuse mismatch: {cid}")
    require(math.isclose(float(row["area_ha"]), float(properties["area_ha"]),
                         rel_tol=0, abs_tol=0.0001), f"Area mismatch: {cid}")
    metrics = {k: float(row[k]) for k in FLOAT_FIELDS}
    for k in INT_FIELDS:
        value = float(row[k])
        require(value.is_integer(), f"Invalid integer: {cid} {k}")
        metrics[k] = int(value)
    metrics.update({k: row[k] for k in TEXT_FIELDS})
    for k, v in METADATA.items():
        require(metrics[k] == v, f"Method mismatch: {cid} {k}")
    for k in FLOAT_FIELDS:
        require(math.isfinite(metrics[k]) and metrics[k] >= -1e-8,
                f"Invalid numeric value: {cid} {k}")
    total = metrics["wc_total_ha"]
    require(total > 0, f"Empty rasterized area: {cid}")
    for c in (*CLASSES, "potential", "valid"):
        pct = "wc_coverage_pct" if c == "valid" else f"wc_{c}_pct"
        expected = 100 * metrics[f"wc_{c}_ha"] / total
        require(math.isclose(metrics[pct], expected, abs_tol=1e-7),
                f"Percentage mismatch: {cid} {pct}")
        require(metrics[pct] <= 100.000001, f"Percentage above 100: {cid} {pct}")
    require(math.isclose(metrics["wc_potential_ha"],
                         sum(metrics[f"wc_{c}_ha"] for c in ("crop", "grass", "bare")),
                         abs_tol=1e-7), f"Potential area mismatch: {cid}")
    passed = (metrics["wc_coverage_pct"] >= 95 and
              metrics["wc_potential_pct"] >= 90 and
              metrics["wc_built_pct"] <= 5)
    shortlisted = passed and float(properties["area_ha"]) <= 100
    status = ("insufficient_coverage" if metrics["wc_coverage_pct"] < 95 else
              "worldcover_preliminary_shortlist" if shortlisted else
              "additional_large_polygon_review" if passed else
              "worldcover_thresholds_not_met")
    require(metrics["wc_screening_pass"] == int(passed) and
            metrics["wc_shortlist_pass"] == int(shortlisted) and
            metrics["wc_screening_status"] == status, f"Classification mismatch: {cid}")
    return metrics


def main():
    parser = argparse.ArgumentParser()
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    args = parser.parse_args()
    directory = args.data_dir
    source = json.loads((directory / "osm_land_geometry_review.geojson").read_text(encoding="utf-8"))
    rows = load_results(directory / "RH39_Pilot_WorldCover_184_Results.csv")
    features = source["features"]
    ids = [f["properties"]["candidate_id"] for f in features]
    require(len(ids) == len(set(ids)), "Duplicate GeoJSON candidate IDs")
    require(set(ids) == set(rows), "CSV and GeoJSON candidate IDs do not match")
    for feature in features:
        props = feature["properties"]
        metrics = parse_metrics(rows[props["candidate_id"]], props)
        props.update(metrics)
    shortlist = [f for f in features if f["properties"]["wc_shortlist_pass"] == 1]
    counts = Counter(f["properties"]["wc_screening_status"] for f in features)
    for name, subset in (
        ("osm_land_worldcover_results.geojson", features),
        ("osm_land_worldcover_shortlist.geojson", shortlist),
    ):
        output = {**source, "features": subset}
        (directory / name).write_text(json.dumps(output, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    print("========== WORLDCOVER INTEGRATION ==========")
    print(f"Candidates: {len(features)}")
    print(f"Matched IDs: {len(rows)}")
    print(f"Land-cover criteria passed: {sum(f['properties']['wc_screening_pass'] for f in features)}")
    print(f"Preliminary shortlist: {len(shortlist)}")
    print(f"Large polygon review: {counts['additional_large_polygon_review']}")
    print(f"Thresholds not met: {counts['worldcover_thresholds_not_met']}")
    print(f"Insufficient coverage: {counts['insufficient_coverage']}")
    print("Validation errors: 0")
    print("Saved: osm_land_worldcover_results.geojson")
    print("Saved: osm_land_worldcover_shortlist.geojson")


if __name__ == "__main__":
    main()
