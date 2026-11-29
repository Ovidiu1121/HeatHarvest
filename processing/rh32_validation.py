"""Reproduce RH-17 and audit Landsat evidence without changing pilot publications."""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import math
import sys
from collections import Counter, defaultdict
from pathlib import Path
from statistics import mean

ROOT = Path(__file__).resolve().parents[1]
PILOT = ROOT / "data/pilot"
LANDSAT = PILOT / "landsat"
OUTPUT = ROOT / "data/research/rh32_satellite_validation"
TEST, CONTROL = "plo_004", "plo_001"
SEASONS = {"iarnă": "winter", "primăvară": "spring", "vară": "summer", "toamnă": "autumn"}
BEFORE = ("2023-01-01", "2025-09-30")
AFTER = ("2025-12-01", "2026-09-30")


def bounds(day, interval):
    return interval[0] <= day <= interval[1]


def geography(facilities, inventory, match):
    results = []
    for facility in facilities:
        matching = match(facility.coordinates, inventory)
        nearby = matching.nearby_consumers
        nearest = nearby[0] if nearby else None
        results.append({
            "facility_id": facility.facility_id,
            "facility_name": facility.name,
            "opportunity_score": matching.ranking.opportunity_score,
            "confidence_score": matching.ranking.confidence_score,
            "inventory_status": matching.inventory_status,
            "identified_consumer_count": len(nearby),
            "nearest_consumer": None if nearest is None else {
                "id": nearest.consumer_id, "name": nearest.name,
                "distance_km": nearest.distance_km, "certainty": nearest.certainty,
            },
            "ranking_reasons": matching.ranking.reasons,
        })
    scored = sorted({row["opportunity_score"] for row in results if row["opportunity_score"] is not None},
                    reverse=True)
    # Competition ranking shares a rank for exact ties and leaves missing scores null.
    ranks = {}
    score_counts = Counter(row["opportunity_score"] for row in results)
    rank = 1
    for score in scored:
        ranks[score] = rank
        rank += score_counts[score]
    for row in results:
        row["geographic_rank"] = ranks.get(row["opportunity_score"])
    return sorted(results, key=lambda row: (row["geographic_rank"] or math.inf, row["facility_id"]))


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as stream:
        return list(csv.DictReader(stream))


def anomaly_rows(facility_id):
    source_rows = csv_rows(LANDSAT / f"{facility_id}_observations.csv")
    observations = {r["scene_id"]: r for r in source_rows}
    if len(observations) != len(source_rows) or any(r["facility_id"] != facility_id for r in source_rows):
        raise ValueError(f"Unexpected facility or duplicate scene in {facility_id} Landsat observations")
    rows = []
    seen = set()
    for row in csv_rows(LANDSAT / f"{facility_id}_anomalies.csv"):
        key = row["scene_id"]
        if row["facility_id"] != facility_id or key in seen:
            raise ValueError(f"Unexpected facility or duplicate Landsat scene: {facility_id}/{key}")
        seen.add(key)
        observation = observations.get(key)
        anomaly = float(row["anomaly_p99_c"]) if row["anomaly_p99_c"] else None
        usable = row["usable"] == "True"
        if observation and observation["date"] != row["date"]:
            raise ValueError(f"Inconsistent Landsat acquisition date for {key}")
        if usable and (not observation or observation["usable"] != "True"):
            raise ValueError(f"Usable RH-10 scene has no usable upstream observation: {key}")
        rows.append({
            "facility_id": facility_id, "date": row["date"], "scene_id": key,
            "scene_center_time_utc": observation["scene_center_time_utc"] if observation else None,
            "season": SEASONS[row["season"]], "rh10_usable": usable,
            "anomalous": row["anomalous"] == "True",
            "anomaly_p99_c": anomaly,
            "aoi_valid_fraction": row["fac_valid_fraction"] or None,
            "reference_valid_fraction": row["ref_valid_fraction"] or None,
        })
    return sorted(rows, key=lambda row: (row["date"], row["scene_id"]))


def eligible(row):
    return row["rh10_usable"] and row["anomaly_p99_c"] is not None


def describe(rows):
    values = [row["anomaly_p99_c"] for row in rows]
    anomalous = sum(row["anomalous"] for row in rows)
    return {
        "observations": len(rows),
        "distinct_dates": len({row["date"] for row in rows}),
        "counts_by_calendar_month": dict(sorted(Counter(row["date"][5:7] for row in rows).items())),
        "mean_anomaly_p99_c": mean(values) if values else None,
        "anomalous_observations": anomalous,
        "anomaly_frequency": anomalous / len(rows) if rows else None,
    }


def published_evidence(facility, rows):
    fid = facility.facility_id
    path = LANDSAT / f"{fid}_satellite_analysis.json"
    published = json.loads(path.read_text(encoding="utf-8"))
    if facility.satellite_analysis.model_dump(mode="json") != published:
        raise ValueError(f"RH-10 publication and facility loader disagree for {fid}")
    period = (published["start_date"], published["end_date"])
    usable = [row for row in rows if eligible(row) and bounds(row["date"], period)]
    check = describe(usable)
    if (
        check["observations"] != published["valid_observations"]
        or not math.isclose(check["mean_anomaly_p99_c"], published["mean_anomaly_c"], abs_tol=0.01)
        or not math.isclose(check["anomaly_frequency"], published["anomaly_frequency"], abs_tol=0.0005)
    ):
        raise ValueError(f"Underlying RH-10 observations do not reconcile with the publication for {fid}")
    winters = defaultdict(list)
    for row in usable:
        if row["season"] == "winter":
            year = int(row["date"][:4]) + (row["date"][5:7] == "12")
            winters[year].append(row)
    return {
        "facility_id": fid, "published_rh10": published,
        "thermal_resolution_m": 100, "product_grid_spacing_m": 30,
        "underlying_csv_reconciliation": check,
        "seasonal_from_published_period_csv": {
            season: describe([row for row in usable if row["season"] == season])
            for season in SEASONS.values()
        },
        "winter_by_ending_year": {str(year): describe(group) for year, group in sorted(winters.items())},
    }


def assess_observation(row):
    day, fid = row["date"], row["facility_id"]
    context = "outside_comparison_windows"
    exclusion = None
    phase = None
    # Common exclusions keep like calendar windows for the test and regional control.
    if bounds(day, ("2025-10-01", "2025-10-16")):
        exclusion = "petrotel_pre_overhaul_transition_uncertain"
    elif bounds(day, ("2025-10-17", "2025-11-30")):
        exclusion = "petrotel_documented_overhaul"
    elif bounds(day, ("2026-10-01", "2026-10-31")):
        exclusion = "petrotel_restart_preparation_start_uncertain"
    elif bounds(day, ("2026-11-01", "2026-11-30")):
        exclusion = "petrotel_auxiliary_and_refinery_restart_transition"
    elif fid == CONTROL and bounds(day, ("2023-04-24", "2023-07-31")):
        exclusion = "petrobrazi_extended_turnaround_and_july_ramp_up"
    elif fid == CONTROL and bounds(day, ("2025-05-01", "2025-05-31")):
        exclusion = "petrobrazi_may_shutdown_and_restart_date_buffer"
    elif bounds(day, BEFORE):
        phase, context = "before", "inferred_operating_window_no_daily_confirmation"
    elif bounds(day, AFTER):
        phase = "after"
        context = (
            "refining_nonoperation_supported_by_conpet_period_report" if fid == TEST
            else "control_operation_supported_in_aggregate_no_daily_confirmation"
        )
    else:
        exclusion = "outside_comparison_windows"
    reasons = [exclusion] if exclusion else []
    if not row["rh10_usable"]:
        reasons.append("rh10_not_usable")
    if row["anomaly_p99_c"] is None:
        reasons.append("missing_rh10_p99_contrast")
    return {
        **row, "comparison_phase": phase, "operational_context": exclusion or context,
        "included": not reasons, "exclusion_reasons": ";".join(reasons),
    }


def difference(after, before):
    return after - before if after is not None and before is not None else None


def paired_period(pairs):
    by_date = defaultdict(list)
    for pair in pairs:
        by_date[pair["date"]].append(pair["test_minus_control_c"])
    return {
        "scene_pairs": pairs, "distinct_dates": len(by_date),
        "mean_daily_test_minus_control_c": mean([mean(v) for v in by_date.values()]) if by_date else None,
    }


def paired_change(periods):
    before, after = periods["before"], periods["after"]
    if min(before["distinct_dates"], after["distinct_dates"]) < 2:
        return None
    return difference(after["mean_daily_test_minus_control_c"], before["mean_daily_test_minus_control_c"])


def temporal_analysis(audit):
    results = {}
    for season in SEASONS.values():
        groups = {(fid, phase): [r for r in audit if r["included"] and r["season"] == season
                               and r["facility_id"] == fid and r["comparison_phase"] == phase]
                  for fid in (TEST, CONTROL) for phase in ("before", "after")}
        by_facility = {}
        for fid in (TEST, CONTROL):
            before, after = (describe(groups[fid, phase]) for phase in ("before", "after"))
            by_facility[fid] = {
                "before": before, "after": after,
                "change_c": difference(after["mean_anomaly_p99_c"], before["mean_anomaly_p99_c"]),
            }
        sufficient = all(cells[phase]["distinct_dates"] >= 2 for cells in by_facility.values()
                         for phase in ("before", "after"))
        matched = {}
        for phase in ("before", "after"):
            control_scenes = {(r["date"], r["scene_id"]): r["anomaly_p99_c"] for r in groups[CONTROL, phase]}
            pairs = []
            for row in groups[TEST, phase]:
                key = (row["date"], row["scene_id"])
                if key in control_scenes:
                    delta = row["anomaly_p99_c"] - control_scenes[key]
                    pairs.append({"date": key[0], "scene_id": key[1], "test_minus_control_c": delta})
            matched[phase] = paired_period(pairs)
        months = {phase: {r["date"][5:7] for r in period["scene_pairs"]} for phase, period in matched.items()}
        common_months = sorted(months["before"] & months["after"])
        month_matched = {
            phase: paired_period([r for r in period["scene_pairs"] if r["date"][5:7] in common_months])
            for phase, period in matched.items()
        }
        matched_change = paired_change(matched)
        month_matched_change = paired_change(month_matched)
        results[season] = {
            "facilities": by_facility,
            "descriptive_net_change_c": (
                difference(by_facility[TEST]["change_c"], by_facility[CONTROL]["change_c"]) if sufficient else None
            ),
            "net_change_status": "descriptive_only" if sufficient else "insufficient_distinct_dates",
            "same_scene_sensitivity": {
                **matched,
                "descriptive_net_change_c": matched_change,
                "status": "descriptive_only" if matched_change is not None else "insufficient_distinct_dates",
            },
            "same_scene_common_month_sensitivity": {
                "common_calendar_months": common_months,
                "before_dates": month_matched["before"]["distinct_dates"],
                "after_dates": month_matched["after"]["distinct_dates"],
                "descriptive_net_change_c": month_matched_change,
                "status": "descriptive_only" if month_matched_change is not None else "insufficient_distinct_dates",
            },
        }
    return results


def build_study():
    sys.path.insert(0, str(ROOT / "backend"))
    from app.main import _load_facilities, get_consumer_inventory
    from app.services.ranking import RADIUS_KM, match_consumers

    facilities = _load_facilities()
    if {f.facility_id for f in facilities} != {f"plo_{n:03d}" for n in range(1, 6)} or len(facilities) != 5:
        raise ValueError("Expected the five canonical pilot facilities")
    baseline = geography(facilities, get_consumer_inventory(), match_consumers)
    data = {f.facility_id: anomaly_rows(f.facility_id) for f in facilities}
    landsat = [published_evidence(f, data[f.facility_id]) for f in facilities]
    audit = [assess_observation(r) for fid in (TEST, CONTROL) for r in data[fid]]
    inputs = [PILOT / "facilities.json", PILOT / "consumers.json"]
    for fid in data:
        inputs.extend(LANDSAT / f"{fid}_{suffix}" for suffix in
                      ("anomalies.csv", "observations.csv", "satellite_analysis.json"))
    historical = LANDSAT / "before_after_plo_004_vs_plo_001.json"
    alternative = LANDSAT / "plo_005_anomalies_with_lagoons.csv"
    inputs.extend([historical, alternative, ROOT / "backend/app/services/ranking.py", ROOT / "backend/app/main.py",
                   ROOT / "processing/gis/radius_search.py"])
    vega = next(r["published_rh10"] for r in landsat if r["facility_id"] == "plo_005")
    lagoon_rows = [r for r in csv_rows(alternative) if r["usable"] == "True"
                   and bounds(r["date"], (vega["start_date"], vega["end_date"]))]
    return {
        "purpose": "RH-32 research validation",
        "input_sha256": {p.relative_to(ROOT).as_posix(): hashlib.sha256(p.read_bytes()).hexdigest() for p in inputs},
        "geographic_radius_km": RADIUS_KM, "geographic_baseline": baseline, "landsat_evidence": landsat,
        "vega_with_lagoons_sensitivity": {
            "usable_observations": len(lagoon_rows),
            "anomalous_observations": sum(r["anomalous"] == "True" for r in lagoon_rows),
        },
        "temporal_case_study": {
            "test_facility": TEST, "regional_control": CONTROL,
            "before_inclusive": BEFORE, "after_inclusive": AFTER,
            "minimum_distinct_dates_per_cell_for_net_change": 2,
            "seasons": temporal_analysis(audit),
        },
    }, audit


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT)
    args = parser.parse_args()
    study, audit = build_study()
    args.output_dir.mkdir(parents=True, exist_ok=True)
    (args.output_dir / "study.json").write_text(
        json.dumps(study, indent=2, ensure_ascii=False, allow_nan=False) + "\n", encoding="utf-8", newline="\n"
    )
    with (args.output_dir / "temporal_observations.csv").open("w", encoding="utf-8", newline="") as stream:
        writer = csv.DictWriter(stream, fieldnames=audit[0].keys(), lineterminator="\n")
        writer.writeheader()
        writer.writerows(audit)


if __name__ == "__main__":
    main()
