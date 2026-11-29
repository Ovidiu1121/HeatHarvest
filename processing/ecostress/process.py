"""Normalize ECOSTRESS quality CSV exports into draft observations and summaries."""

import argparse
import csv
import datetime as dt
import hashlib
import json
import math
import statistics
from collections import Counter
from pathlib import Path

from .quality import (
    FAVORABLE, GEOLOCATION, OBSTRUCTION, SOLAR_CLASSES, SOLAR_POINT, image_identity,
    match_nasa, read_nasa_list, solar_class, solar_elevation, utc, utc_text,
)

FACILITIES = tuple(f"plo_{index:03d}" for index in range(1, 6))
ROOT = Path(__file__).resolve().parents[2]
COLLECTION = "NASA/ECOSTRESS/L2T_LSTE/V2"
SOURCE = {
    "id": "ecostress",
    "sensor": "ECOSTRESS",
    "product_id": "ECO_L2T_LSTE.002",
    "product_version": "002",
    "collection_id": COLLECTION,
    "doi": "10.5067/ECOSTRESS/ECO_L2T_LSTE.002",
    "nominal_resolution_m": 70,
}
METHOD = {
    "id": "rh30_ecostress_aoi_minus_built_reference",
    "version": "1",
    "contrast": "Median AOI LST minus median built-reference LST for the same scene",
    "pixel_rule": "Positive LST, separate clear cloud band, land, mandatory QC 0 or 1, 0 < LST_err <= 3 K",
    "minimum_region_coverage": 0.5,
    "reference": "ESA WorldCover 2021 v200, >= 50% built at 100 m, sampled on the ECOSTRESS grid",
    "units": {"temperature": "°C", "contrast": "°C", "retrieval_error": "K", "view_zenith": "deg"},
    "solar_thresholds_deg": {"day_minimum": 0, "night_maximum": -6},
}
SENSITIVITY_WINDOWS = {
    "instrument_noise_date_sensitivity": (dt.date(2025, 5, 15), dt.date(2025, 7, 2)),
    "lst_error_production_warning_acquisition_proxy": (dt.date(2025, 12, 16), dt.date(2026, 6, 11)),
}
COUNT_FIELDS = (
    "total", "lst_present", "cloud_known", "cloudy", "lst_clear", "clear_land",
    "qa0_before_error", "qa1_before_error", "strict_3k", "relaxed_3k", "relaxed_4k",
)
VALUE_GROUPS = ("lst_c", "err_before_cutoff_k", "err_used_k", "view_zenith_deg")
STATS = ("mean", "p50", "p90", "p99")
TIERS = ("pixel_screened", "list_screened", "conservative", "favorable_geolocation_conservative")
REQUIRED_QUALITY = {
    "facility_id", "image_id", "datetime_utc",
    *(f"{prefix}_{field}" for prefix in ("aoi", "ref") for field in ("total", "relaxed_3k", "lst_c_p50")),
}


def csv_rows(path, required):
    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.DictReader(source)
        missing = required - set(reader.fieldnames or ())
        if missing:
            raise ValueError(f"{path.name} is missing columns: {', '.join(sorted(missing))}")
        for line, row in enumerate(reader, 2):
            if None in row or None in row.values():
                raise ValueError(f"{path.name}:{line}: CSV row does not match the header")
            yield line, row


def finite(value):
    if value is None or not value.strip() or value.strip().lower() in {"nan", "null", "na"}:
        return None
    number = float(value)
    if not math.isfinite(number):
        raise ValueError(f"Non-finite number {value!r}")
    return number


def count(value):
    number = finite(value)
    if number is None:
        return None
    if number < 0 or not number.is_integer():
        raise ValueError(f"Invalid pixel count {value!r}")
    return int(number)


def fraction(numerator, denominator):
    if numerator is None or not denominator:
        return None
    if numerator > denominator:
        raise ValueError("Valid pixel count exceeds its denominator")
    return numerator / denominator


def region_stats(row, prefix):
    counts = {field: count(row.get(f"{prefix}_{field}")) for field in COUNT_FIELDS}
    return {
        "pixel_counts": counts,
        "usable_coverage_fraction": fraction(counts["relaxed_3k"], counts["total"]),
        "qc0_coverage_fraction": fraction(counts["strict_3k"], counts["total"]),
        "error_4k_coverage_fraction": fraction(counts["relaxed_4k"], counts["total"]),
        "cloud_fraction_among_known": fraction(counts["cloudy"], counts["cloud_known"]),
        **{
            group: {stat: finite(row.get(f"{prefix}_{group}_{stat}")) for stat in STATS}
            for group in VALUE_GROUPS
        },
    }


def solar_metadata(row, archived, acquired):
    provided = archived if archived is not None else row
    elevation = finite(provided.get("solar_elevation_deg"))
    label = provided.get("solar_class")
    if elevation is not None or label or archived is not None:
        if elevation is None or not -90 <= elevation <= 90 or label != solar_class(elevation):
            raise ValueError(f"Missing or inconsistent solar metadata for {row['image_id']}")
        if archived is not None:
            row_elevation = finite(row.get("solar_elevation_deg"))
            if ((row.get("solar_class") and row["solar_class"] != label)
                    or (row_elevation is not None and not math.isclose(row_elevation, elevation, abs_tol=1e-8))):
                raise ValueError(f"Quality CSV solar metadata disagrees with the inventory for {row['image_id']}")
        return {"class": label, "elevation_deg": elevation, "method": "input_classification"}
    elevation = solar_elevation(acquired)
    return {
        "class": solar_class(elevation), "elevation_deg": elevation,
        "method": "noaa_fractional_year_geometric",
        "latitude": SOLAR_POINT[0], "longitude": SOLAR_POINT[1],
    }


def normalize(row, identity, nasa, solar, provenance):
    orbit, scene, tile, acquired = identity
    aoi = region_stats(row, "aoi")
    reference = region_stats(row, "ref")
    aoi_median, ref_median = aoi["lst_c"]["p50"], reference["lst_c"]["p50"]
    contrast = None if aoi_median is None or ref_median is None else aoi_median - ref_median

    def both(field, threshold):
        return all(r[field] is not None and r[field] >= threshold for r in (aoi, reference))

    flags = {
        flag: start <= acquired.date() < end
        for flag, (start, end) in SENSITIVITY_WINDOWS.items()
    }
    favorable = nasa["geolocation_flag"] in FAVORABLE
    adverse = not favorable and nasa["geolocation_flag"] != "unknown"
    coverage = both("usable_coverage_fraction", METHOD["minimum_region_coverage"])
    pixel = coverage and contrast is not None
    list_screened = pixel and not nasa["obstruction_list_match"] and not adverse
    conservative = list_screened and not any(flags.values())
    exclusions = [
        reason for reason, excluded in (
            ("insufficient_or_missing_pixel_coverage", not coverage),
            ("missing_region_median", contrast is None),
            ("reported_obstruction", nasa["obstruction_list_match"]),
            ("unfavorable_or_conflicting_geolocation", adverse),
            *flags.items(),
        ) if excluded
    ]
    return {
        "facility_id": row["facility_id"], "image_id": row["image_id"], "acquired_at": utc_text(acquired),
        "timestamp_ms": int(row["timestamp_ms"]) if row.get("timestamp_ms") else None,
        "orbit_id": orbit, "scene_id": scene, "tile_id": tile,
        "source": SOURCE, "method_id": METHOD["id"],
        "reference_type": row.get("reference_type") or None,
        "solar": solar, "aoi": aoi, "reference": reference,
        "contrast_deg_c": contrast, "nasa_qa": nasa, "date_sensitivity_flags": flags,
        "screening": {
            "pixel_screened": pixel, "list_screened": list_screened, "conservative": conservative,
            "favorable_geolocation_conservative": conservative and favorable,
            "qc0_coverage_pass": both("qc0_coverage_fraction", 0.5),
            "coverage_80_percent_pass": both("usable_coverage_fraction", 0.8),
            "error_4k_coverage_pass": both("error_4k_coverage_fraction", 0.5),
        },
        "exclusion_reasons": exclusions, "provenance": provenance,
    }


def acquisition_key(row):
    return row["orbit_id"], row["scene_id"], row["acquired_at"]


def describe(rows, contrasts=False):
    orbits = Counter(row["orbit_id"] for row in rows)
    acquisitions = Counter(acquisition_key(row) for row in rows)
    data = {
        "observations": len(rows), "distinct_orbits": len(orbits),
        "orbits_with_multiple_rows": sum(count > 1 for count in orbits.values()),
        "distinct_acquisitions": len(acquisitions),
        "acquisitions_with_multiple_tiles": sum(count > 1 for count in acquisitions.values()),
        "first_acquired_at": rows[0]["acquired_at"] if rows else None,
        "last_acquired_at": rows[-1]["acquired_at"] if rows else None,
    }
    if contrasts:
        values = [row["contrast_deg_c"] for row in rows]
        data["contrast_deg_c"] = {
            "median": statistics.median(values) if values else None,
            "mean": statistics.fmean(values) if values else None,
            "minimum": min(values, default=None), "maximum": max(values, default=None),
        }
    return data


def summarize(rows):
    totals = {"input": len(rows)}
    totals.update({tier: sum(row["screening"][tier] for row in rows) for tier in TIERS})
    cohorts = {}
    for solar in SOLAR_CLASSES:
        group = [row for row in rows if row["solar"]["class"] == solar]
        cohorts[solar] = {"input": describe(group)}
        for tier in TIERS:
            cohorts[solar][tier] = describe([row for row in group if row["screening"][tier]], contrasts=True)
    return {"counts": totals, "cohorts": cohorts}


def process(quality_paths, facility_ids, obstruction_path, geolocation_path, acquisition_path=None):
    inventory = {}
    if acquisition_path is not None:
        for line, row in csv_rows(acquisition_path, {"image_id", "datetime_utc", "solar_class", "solar_elevation_deg"}):
            if row["image_id"] in inventory:
                raise ValueError(f"{acquisition_path.name}:{line}: duplicate image ID")
            inventory[row["image_id"]] = (image_identity(row), row, line)

    selected = []
    seen = set()
    for path in quality_paths:
        for line, row in csv_rows(path, REQUIRED_QUALITY):
            fid, image_id = row["facility_id"], row["image_id"]
            if fid not in facility_ids:
                continue
            if (fid, image_id) in seen:
                raise ValueError(f"{path.name}:{line}: duplicate facility/image {fid}/{image_id}")
            seen.add((fid, image_id))
            identity = image_identity(row)
            archived = None
            provenance = {"quality_csv": path.name, "quality_csv_row": line, "product_produced_at": None}
            for field in ("geometry_sha256", "period_start_utc", "period_end_utc_exclusive"):
                if row.get(field):
                    provenance[field] = row[field]
            if acquisition_path is not None:
                if image_id not in inventory or inventory[image_id][0] != identity:
                    raise ValueError(f"{path.name}:{line}: image missing from or inconsistent with acquisition inventory")
                _, archived, archive_line = inventory[image_id]
                provenance.update(acquisition_csv=acquisition_path.name, acquisition_csv_row=archive_line)
            selected.append((row, identity, solar_metadata(row, archived, identity[3]), provenance))

    missing = set(facility_ids) - {fid for fid, _ in seen}
    if missing:
        raise ValueError(f"No quality rows for {', '.join(sorted(missing))}")
    keys = {(identity[0], identity[1]) for _, identity, _, _ in selected}
    obstructions = read_nasa_list(obstruction_path, OBSTRUCTION, keys)
    geolocations = read_nasa_list(geolocation_path, GEOLOCATION, keys)
    observations = {fid: [] for fid in facility_ids}
    for row, identity, solar, provenance in selected:
        key = identity[:2]
        nasa = match_nasa(identity[3], obstructions[key], geolocations[key])
        try:
            observations[row["facility_id"]].append(normalize(row, identity, nasa, solar, provenance))
        except ValueError as error:
            raise ValueError(f"{provenance['quality_csv']}:{provenance['quality_csv_row']}: {error}") from error
    for rows in observations.values():
        rows.sort(key=lambda row: (utc(row["acquired_at"]), row["image_id"]))
        orbits = Counter(row["orbit_id"] for row in rows)
        acquisitions = Counter(acquisition_key(row) for row in rows)
        for row in rows:
            row["source_orbit_observation_count"] = orbits[row["orbit_id"]]
            row["source_acquisition_tile_count"] = acquisitions[acquisition_key(row)]
    return observations


def input_file(path, role):
    with path.open("rb") as stream:
        digest = hashlib.file_digest(stream, "sha256").hexdigest()
    return {"role": role, "filename": path.name, "sha256": digest}


def draft_output(path):
    path = path.resolve()
    for relative in ("data/pilot/evidence", "data/research/rh27_ecostress"):
        if path.is_relative_to(ROOT / relative):
            raise ValueError(f"Choose a separate draft output directory outside {relative}")
    return path


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--quality-csv", type=Path, action="append", required=True)
    parser.add_argument("--facility", choices=FACILITIES, action="append")
    parser.add_argument("--acquisitions", type=Path, help="Optional classified RH-27 acquisition CSV")
    parser.add_argument("--obstructions", type=Path, required=True)
    parser.add_argument("--geolocation", type=Path, required=True)
    parser.add_argument("--output", type=Path, required=True)
    args = parser.parse_args()
    facility_ids = list(dict.fromkeys(args.facility or ["plo_001"]))
    try:
        output = draft_output(args.output)
        observations = process(
            args.quality_csv, facility_ids, args.obstructions, args.geolocation, args.acquisitions
        )
        inputs = [input_file(path, "quality_csv") for path in args.quality_csv]
        inputs.extend([
            input_file(args.obstructions, "nasa_obstruction_list"),
            input_file(args.geolocation, "nasa_geolocation_list"),
        ])
        if args.acquisitions:
            inputs.append(input_file(args.acquisitions, "classified_acquisition_csv"))
        for fid, rows in observations.items():
            destination = draft_output(output / fid)
            destination.mkdir(parents=True, exist_ok=True)
            summary = {
                "facility_id": fid, "source": SOURCE, "method": METHOD, "input_files": inputs,
                "date_sensitivity_windows_utc": {
                    key: {"start": start.isoformat(), "end_exclusive": end.isoformat()}
                    for key, (start, end) in SENSITIVITY_WINDOWS.items()
                },
                **summarize(rows),
            }
            with (destination / "observations.jsonl").open("w", encoding="utf-8", newline="\n") as stream:
                for row in rows:
                    stream.write(json.dumps(row, allow_nan=False) + "\n")
            (destination / "summary.json").write_text(
                json.dumps(summary, indent=2, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
            )
            print(json.dumps({"facility_id": fid, **summary["counts"]}))
    except (OSError, ValueError) as error:
        parser.exit(2, f"ECOSTRESS: {error}\n")


if __name__ == "__main__":
    main()
