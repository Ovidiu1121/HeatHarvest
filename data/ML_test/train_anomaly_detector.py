"""Train an experimental Isolation Forest on published Landsat observations."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime, timezone
import math
from pathlib import Path

import joblib
from sklearn.ensemble import IsolationForest


REPO_ROOT = Path(__file__).resolve().parents[2]
DEFAULT_INPUT = REPO_ROOT / "data" / "pilot" / "landsat" / "plo_001_anomalies.csv"
DEFAULT_OUTPUT_DIR = Path(__file__).resolve().parent / "output"
FEATURE_COLUMNS = (
    "anomaly_median_c",
    "anomaly_p90_c",
    "anomaly_p99_c",
    "hot_fraction",
)


def _features(row: dict[str, str]) -> list[float]:
    values = []
    for column in FEATURE_COLUMNS:
        try:
            value = float(row[column])
        except (KeyError, ValueError) as exc:
            raise ValueError(
                f"Invalid {column!r} in observation {row.get('scene_id', '<unknown>')}"
            ) from exc
        if not math.isfinite(value):
            raise ValueError(
                f"Non-finite {column!r} in observation {row.get('scene_id', '<unknown>')}"
            )
        values.append(value)

    try:
        month = datetime.strptime(row["date"], "%Y-%m-%d").month
    except (KeyError, ValueError) as exc:
        raise ValueError(
            f"Invalid date in observation {row.get('scene_id', '<unknown>')}"
        ) from exc
    angle = 2 * math.pi * (month - 1) / 12
    values.extend((math.sin(angle), math.cos(angle)))
    return values


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Train and score an experimental Landsat Isolation Forest."
    )
    parser.add_argument("--facility", default="plo_001")
    parser.add_argument("--input", type=Path, default=DEFAULT_INPUT)
    parser.add_argument("--output-dir", type=Path, default=DEFAULT_OUTPUT_DIR)
    args = parser.parse_args()

    with args.input.open(encoding="utf-8", newline="") as source:
        reader = csv.DictReader(source)
        if reader.fieldnames is None:
            raise ValueError(f"Input CSV has no header: {args.input}")
        source_rows = list(reader)
        fieldnames = reader.fieldnames

    usable_rows = [
        row for row in source_rows
        if row.get("facility_id") == args.facility
        and row.get("usable", "").strip().lower() == "true"
    ]
    if len(usable_rows) < 2:
        raise ValueError(
            f"Need at least 2 usable observations for {args.facility}; "
            f"found {len(usable_rows)} in {args.input}"
        )

    features = [_features(row) for row in usable_rows]
    model = IsolationForest(
        n_estimators=300,
        contamination="auto",
        random_state=42,
    )
    model.fit(features)
    predictions = model.predict(features)
    scores = -model.decision_function(features)

    args.output_dir.mkdir(parents=True, exist_ok=True)
    model_path = args.output_dir / f"{args.facility}_isolation_forest.joblib"
    scored_path = args.output_dir / f"{args.facility}_scored.csv"
    joblib.dump(
        {
            "model": model,
            "feature_columns": list(FEATURE_COLUMNS),
            "extra_features": ["month_sin", "month_cos"],
            "facility_id": args.facility,
            "training_rows": len(usable_rows),
            "trained_at_utc": datetime.now(timezone.utc).isoformat(),
            "source_csv": args.input.name,
            "training_note": (
                "Unsupervised exploratory outlier detection; not a validated "
                "industrial-heat classifier."
            ),
        },
        model_path,
    )

    scores_by_scene = {
        row["scene_id"]: (int(prediction == -1), float(score))
        for row, prediction, score in zip(usable_rows, predictions, scores)
    }
    with scored_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(
            output,
            fieldnames=[*fieldnames, "ml_outlier", "ml_anomaly_score"],
        )
        writer.writeheader()
        for row in source_rows:
            result = scores_by_scene.get(row.get("scene_id", ""))
            writer.writerow(
                {
                    **row,
                    "ml_outlier": "" if result is None else bool(result[0]),
                    "ml_anomaly_score": "" if result is None else f"{result[1]:.6f}",
                }
            )

    outlier_count = sum(prediction == -1 for prediction in predictions)
    rh10_count = sum(row.get("anomalous", "").strip().lower() == "true" for row in usable_rows)
    overlap = sum(
        prediction == -1 and row.get("anomalous", "").strip().lower() == "true"
        for row, prediction in zip(usable_rows, predictions)
    )
    print(f"Facility: {args.facility}")
    print(f"Usable observations used to fit and score: {len(usable_rows)}")
    print(f"Isolation Forest outliers: {outlier_count}")
    print(f"RH-10 threshold-positive observations: {rh10_count}")
    print(f"Overlap (comparison only, not an accuracy metric): {overlap}")
    print(f"Model: {model_path}")
    print(f"Scored observations: {scored_path}")


if __name__ == "__main__":
    main()
