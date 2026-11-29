"""Build a self-contained ECOSTRESS script for the Earth Engine Code Editor."""

import argparse
import datetime as dt
import hashlib
import json
from pathlib import Path

from .process import COLLECTION, COUNT_FIELDS, FACILITIES, ROOT, STATS, VALUE_GROUPS, draft_output


def pilot_geometry(pilot):
    def read(path):
        return json.loads((pilot / path).read_text(encoding="utf-8-sig"))

    def geometry(path, fid):
        (feature,) = read(path)["features"]
        if feature["properties"]["facility_id"] != fid:
            raise ValueError(f"{path} does not belong to {fid}")
        return feature["geometry"]

    perimeters = {
        feature["properties"]["facility_id"]: feature["geometry"]
        for feature in read("perimeters.geojson")["features"]
    }
    if set(perimeters) != set(FACILITIES):
        raise ValueError("Expected a perimeter for each of the five pilot facilities")
    points = []
    for fid in FACILITIES:
        coordinates = read(f"facilities/{fid}.json")["coordinates"]
        points.append([coordinates["longitude"], coordinates["latitude"]])
    return {
        "aois": {fid: geometry(f"aoi/{fid}_aoi.geojson", fid) for fid in FACILITIES},
        "perimeters": perimeters,
        "savedRings": {fid: geometry(f"aoi/{fid}_reference_ring.geojson", fid)
                       for fid in ("plo_001", "plo_004")},
        "points": points,
    }


def build_script(start, end, facilities, pilot=ROOT / "data/pilot"):
    if start >= end:
        raise ValueError("Start date must precede the exclusive end date")
    geometry = pilot_geometry(pilot)
    digest = hashlib.sha256(json.dumps(geometry, sort_keys=True, separators=(",", ":")).encode()).hexdigest()
    fields = (*COUNT_FIELDS, *(f"{group}_{stat}" for group in VALUE_GROUPS for stat in STATS))
    config = {
        **geometry,
        "geometryHash": digest,
        "facilityIds": facilities,
        "startDate": start.isoformat(),
        "endDate": end.isoformat(),
        "collection": COLLECTION,
        "selectors": [
            "facility_id", "image_id", "timestamp_ms", "datetime_utc", "reference_type",
            "period_start_utc", "period_end_utc_exclusive", "geometry_sha256",
            *(f"{prefix}_{field}" for prefix in ("aoi", "ref") for field in fields),
        ],
    }
    script = Path(__file__).with_name("gee_quality.js").read_text(encoding="utf-8")
    return "var CONFIG = " + json.dumps(config, separators=(",", ":")) + ";\n" + script


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--start-date", type=dt.date.fromisoformat, required=True)
    parser.add_argument("--end-date", type=dt.date.fromisoformat, required=True, help="Exclusive UTC end date")
    parser.add_argument("--facility", choices=FACILITIES, action="append")
    parser.add_argument("--output", type=Path, required=True, help="Generated .js file")
    args = parser.parse_args()
    try:
        output = draft_output(args.output)
        script = build_script(args.start_date, args.end_date, list(dict.fromkeys(args.facility or ["plo_001"])))
        if output.suffix != ".js":
            raise ValueError("Choose an output .js path")
        output.parent.mkdir(parents=True, exist_ok=True)
        with output.open("x", encoding="utf-8", newline="\n") as destination:
            destination.write(script)
        print(output)
    except (OSError, ValueError) as error:
        parser.exit(2, f"ECOSTRESS: {error}\n")


if __name__ == "__main__":
    main()
