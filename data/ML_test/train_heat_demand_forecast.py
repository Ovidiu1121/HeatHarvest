"""Train and time-test rolling monthly thermal meter forecasts on BDG2."""

from __future__ import annotations

import argparse
import csv
from datetime import datetime
import json
import math
from pathlib import Path
from collections import defaultdict

import joblib
from sklearn.compose import ColumnTransformer
from sklearn.ensemble import ExtraTreesRegressor, RandomForestRegressor
from sklearn.impute import SimpleImputer
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder


REPO_ROOT = Path(__file__).resolve().parents[2]
DATA_DIR = Path(__file__).resolve().parent / "source_data" / "bdg2"
OUTPUT_DIR = Path(__file__).resolve().parent / "output" / "heat_demand_forecast"
METER_TYPES = ("hotwater", "steam")
TRAIN_YEAR = 2016
TEST_YEAR = 2017
MIN_MONTH_COVERAGE = 0.8
CATEGORICAL_FEATURES = ("building_id", "site_id", "primaryspaceusage")
NUMERIC_FEATURES = (
    "area_sqm",
    "year_built",
    "month_sin",
    "month_cos",
    "previous_month_kwh",
)
FEATURE_COLUMNS = (*CATEGORICAL_FEATURES, *NUMERIC_FEATURES)


def _read_metadata(data_dir: Path) -> dict[str, dict[str, str]]:
    path = data_dir / "metadata.csv"
    with path.open(encoding="utf-8-sig", newline="") as source:
        rows = csv.DictReader(source)
        result = {}
        for row in rows:
            try:
                area = float(row["sqm"])
            except (KeyError, ValueError):
                continue
            if area > 0 and math.isfinite(area):
                result[row["building_id"]] = row
    return result


def _monthly_meter_use(
    meter_type: str, metadata: dict[str, dict[str, str]], data_dir: Path
) -> tuple[dict[tuple[str, int, int], float], dict[str, dict[str, str]], int]:
    path = data_dir / f"{meter_type}_cleaned.csv"
    monthly_sum: defaultdict[tuple[str, int, int], float] = defaultdict(float)
    monthly_valid: defaultdict[tuple[str, int, int], int] = defaultdict(int)
    expected_hours: defaultdict[tuple[int, int], int] = defaultdict(int)
    selected_buildings: list[str] = []

    with path.open(encoding="utf-8-sig", newline="") as source:
        reader = csv.reader(source)
        header = next(reader, None)
        if not header or header[0] != "timestamp":
            raise ValueError(f"Unexpected meter CSV header: {path}")
        selected_buildings = [
            building_id
            for building_id in header[1:]
            if building_id in metadata
            and metadata[building_id].get(meter_type, "").strip().lower() == "yes"
        ]
        if not selected_buildings:
            raise ValueError(f"No {meter_type} meters matched building metadata.")
        column_indexes = {
            header.index(building_id): building_id for building_id in selected_buildings
        }

        for line_number, row in enumerate(reader, start=2):
            if len(row) != len(header):
                raise ValueError(f"Unexpected column count at {path}:{line_number}")
            try:
                timestamp = datetime.strptime(row[0], "%Y-%m-%d %H:%M:%S")
            except ValueError as exc:
                raise ValueError(f"Invalid timestamp at {path}:{line_number}") from exc
            year_month = (timestamp.year, timestamp.month)
            expected_hours[year_month] += 1

            for column_index, building_id in column_indexes.items():
                raw_value = row[column_index].strip()
                if not raw_value:
                    continue
                try:
                    value = float(raw_value)
                except ValueError as exc:
                    raise ValueError(
                        f"Invalid meter value for {building_id} at {path}:{line_number}"
                    ) from exc
                if not math.isfinite(value) or value < 0:
                    continue
                key = (building_id, timestamp.year, timestamp.month)
                monthly_sum[key] += value
                monthly_valid[key] += 1

    monthly_use = {
        key: total
        for key, total in monthly_sum.items()
        if monthly_valid[key]
        >= MIN_MONTH_COVERAGE * expected_hours[(key[1], key[2])]
    }
    return monthly_use, {key: metadata[key] for key in selected_buildings}, len(selected_buildings)


def _previous_month(year: int, month: int) -> tuple[int, int]:
    return (year - 1, 12) if month == 1 else (year, month - 1)


def _make_examples(
    monthly_use: dict[tuple[str, int, int], float],
    metadata: dict[str, dict[str, str]],
) -> tuple[list[dict], list[dict]]:
    by_building: defaultdict[str, list[tuple[int, int]]] = defaultdict(list)
    for building_id, year, month in monthly_use:
        by_building[building_id].append((year, month))

    training = []
    testing = []
    for building_id, periods in by_building.items():
        for year, month in sorted(set(periods)):
            previous_year, previous_month = _previous_month(year, month)
            previous_key = (building_id, previous_year, previous_month)
            if previous_key not in monthly_use:
                continue
            if year not in (TRAIN_YEAR, TEST_YEAR):
                continue
            info = metadata[building_id]
            try:
                area = float(info["sqm"])
                year_built = float(info["yearbuilt"])
            except (KeyError, ValueError):
                year_built = math.nan
                area = float(info["sqm"])
            angle = 2 * math.pi * (month - 1) / 12
            example = {
                "building_id": building_id,
                "site_id": info.get("site_id") or "unknown",
                "primaryspaceusage": info.get("primaryspaceusage") or "unknown",
                "area_sqm": area,
                "year_built": year_built,
                "month_sin": math.sin(angle),
                "month_cos": math.cos(angle),
                "previous_month_kwh": monthly_use[previous_key],
                "actual_kwh": monthly_use[(building_id, year, month)],
                "year": year,
                "month": month,
            }
            (training if year == TRAIN_YEAR else testing).append(example)
    return training, testing


def _model(meter_type: str) -> Pipeline:
    preprocessing = ColumnTransformer(
        [
            (
                "categorical",
                OneHotEncoder(handle_unknown="ignore"),
                list(range(len(CATEGORICAL_FEATURES))),
            ),
            (
                "numeric",
                SimpleImputer(strategy="median"),
                list(range(len(CATEGORICAL_FEATURES), len(FEATURE_COLUMNS))),
            ),
        ]
    )
    estimator = (
        ExtraTreesRegressor(
            n_estimators=100,
            min_samples_leaf=2,
            max_depth=10,
            random_state=42,
            n_jobs=-1,
        )
        if meter_type == "hotwater"
        else RandomForestRegressor(
            n_estimators=100,
            min_samples_leaf=2,
            max_depth=12,
            random_state=42,
            n_jobs=-1,
        )
    )
    return Pipeline(
        [
            ("features", preprocessing),
            ("regressor", estimator),
        ]
    )


def _feature_rows(rows: list[dict]) -> list[list]:
    return [[row[column] for column in FEATURE_COLUMNS] for row in rows]


def _metrics(actual: list[float], predicted: list[float]) -> dict[str, float]:
    errors = [prediction - target for target, prediction in zip(actual, predicted)]
    return {
        "mae_kwh": sum(abs(error) for error in errors) / len(errors),
        "rmse_kwh": math.sqrt(sum(error * error for error in errors) / len(errors)),
    }


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Forecast next-month heat-meter use and test on year 2017."
    )
    parser.add_argument("--data-dir", type=Path, default=DATA_DIR)
    parser.add_argument("--output-dir", type=Path, default=OUTPUT_DIR)
    args = parser.parse_args()

    metadata = _read_metadata(args.data_dir)
    args.output_dir.mkdir(parents=True, exist_ok=True)

    all_metrics = {}
    all_predictions = []
    for meter_type in METER_TYPES:
        monthly_use, meter_metadata, meter_count = _monthly_meter_use(
            meter_type, metadata, args.data_dir
        )
        training, testing = _make_examples(monthly_use, meter_metadata)
        if not training or not testing:
            raise ValueError(
                f"Insufficient training or holdout examples for {meter_type}: "
                f"train={len(training)}, test={len(testing)}"
            )

        model = _model(meter_type)
        train_features = _feature_rows(training)
        test_features = _feature_rows(testing)
        if meter_type == "steam":
            for features, rows in ((train_features, training), (test_features, testing)):
                for values, row in zip(features, rows):
                    area = row["area_sqm"]
                    values[-1] /= area
            train_targets = [
                math.log1p(row["actual_kwh"] / row["area_sqm"]) for row in training
            ]
        else:
            train_targets = [row["actual_kwh"] for row in training]

        model.fit(train_features, train_targets)
        raw_predictions = model.predict(test_features)
        if meter_type == "steam":
            predictions = [
                math.expm1(max(-50, min(50, value))) * row["area_sqm"]
                for value, row in zip(raw_predictions, testing)
            ]
        else:
            predictions = [max(0.0, value) for value in raw_predictions]
        actual = [row["actual_kwh"] for row in testing]
        baseline = [row["previous_month_kwh"] for row in testing]
        model_metrics = _metrics(actual, predictions)
        baseline_metrics = _metrics(actual, baseline)
        improvement = (
            100 * (baseline_metrics["mae_kwh"] - model_metrics["mae_kwh"])
            / baseline_metrics["mae_kwh"]
            if baseline_metrics["mae_kwh"]
            else 0.0
        )
        all_metrics[meter_type] = {
            "meter_buildings": meter_count,
            "training_months": len(training),
            "test_months": len(testing),
            "model": model_metrics,
            "previous_month_baseline": baseline_metrics,
            "mae_improvement_vs_baseline_pct": improvement,
        }

        artifact = {
            "model": model,
            "meter_type": meter_type,
            "target": (
                "log1p(monthly kWh per square metre)"
                if meter_type == "steam"
                else "monthly meter reading in kWh"
            ),
            "features": list(FEATURE_COLUMNS),
            "previous_month_feature_unit": (
                "kWh per square metre" if meter_type == "steam" else "kWh"
            ),
            "last_training_year": TRAIN_YEAR,
            "data_source": "Building Data Genome Project 2, Zenodo 10.5281/zenodo.3887306",
        }
        joblib.dump(artifact, args.output_dir / f"{meter_type}_monthly_forecast.joblib")

        for row, prediction in zip(testing, predictions):
            all_predictions.append(
                {
                    "meter_type": meter_type,
                    "building_id": row["building_id"],
                    "site_id": row["site_id"],
                    "year": row["year"],
                    "month": row["month"],
                    "actual_kwh": row["actual_kwh"],
                    "predicted_kwh": prediction,
                    "previous_month_baseline_kwh": row["previous_month_kwh"],
                }
            )

    prediction_path = args.output_dir / "2017_holdout_predictions.csv"
    with prediction_path.open("w", encoding="utf-8", newline="") as output:
        writer = csv.DictWriter(output, fieldnames=list(all_predictions[0]))
        writer.writeheader()
        writer.writerows(all_predictions)

    report = {
        "dataset": "Building Data Genome Project 2 (BDG2)",
        "dataset_reference": "https://doi.org/10.5281/zenodo.3887306",
        "training_year": TRAIN_YEAR,
        "holdout_year": TEST_YEAR,
        "forecast": (
            "One month ahead for a building with meter history; previous month's "
            "actual reading is available at forecast time."
        ),
        "evaluation_status": (
            "Exploratory development result. Model variants were compared during "
            "iteration using the 2017 period, so these metrics are not a pristine "
            "untouched test."
        ),
        "monthly_coverage_threshold": MIN_MONTH_COVERAGE,
        "results": all_metrics,
        "limitations": [
            "External non-residential benchmark data, not Ploiesti meter data.",
            "This model forecasts for metered buildings with recent readings; it does not estimate demand for unmetered candidate consumers.",
            "Meter readings are in source kWh units, separate models are fit by thermal meter type.",
            "The 2017 holdout shares buildings and sites with 2016 training; it tests future-month forecasting, not transfer to unseen buildings.",
            "Model variants were compared using the 2017 period during development; independently validate before operational use.",
        ],
    }
    report_path = args.output_dir / "evaluation.json"
    report_path.write_text(json.dumps(report, indent=2) + "\n", encoding="utf-8")

    print(f"2016 training, 2017 time holdout: {report_path}")
    for meter_type, metrics in all_metrics.items():
        print(
            f"{meter_type}: train={metrics['training_months']}, "
            f"test={metrics['test_months']}, "
            f"model MAE={metrics['model']['mae_kwh']:.2f} kWh, "
            f"last-month baseline MAE="
            f"{metrics['previous_month_baseline']['mae_kwh']:.2f} kWh, "
            f"MAE improvement={metrics['mae_improvement_vs_baseline_pct']:.1f}%"
        )
    print(f"Predictions: {prediction_path}")


if __name__ == "__main__":
    main()
