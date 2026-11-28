import csv
import io
import json
from copy import deepcopy
from pathlib import Path
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError
from pypdf import PdfReader

from app.main import app
from app.models.evidence import EvidencePublicationBatch, EvidenceRecord, EvidenceResponse
from app.models.facility import Facility


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "data/pilot"
RESEARCH = ROOT / "data/research"
FACILITY_ID = "plo_001"
ROUTE = "/facilities/{facility_id}/evidence"
URL = ROUTE.format(facility_id=FACILITY_ID)
FACILITIES = json.loads((PILOT / "facilities.json").read_text(encoding="utf-8"))
PUBLICATION_PATH = f"data/pilot/evidence/ecostress/{FACILITY_ID}.json"


def csv_rows(path):
    with path.open(encoding="utf-8-sig", newline="") as file:
        return list(csv.DictReader(file))


def schema_shape(value):
    """Ignore display annotations and null defaults omitted by FastAPI."""
    if isinstance(value, dict):
        return {
            key: sorted(item) if key == "required" and isinstance(item, list) else schema_shape(item)
            for key, item in value.items()
            if key not in {"title", "description"} and not (key == "default" and item is None)
        }
    if isinstance(value, list):
        return [schema_shape(item) for item in value]
    return value


def ecostress_fixture():
    """Build test summaries of one actual screened RH-27 row per time class."""
    artifact = "rh27_ecostress/RH-27-observation-inventory.csv"
    candidates = csv_rows(RESEARCH / artifact)
    records = []
    for time_class in ("day", "night", "twilight"):
        row = next(
            row for row in candidates if row["facility_id"] == FACILITY_ID
            and row["solar_class"] == time_class and row["pass_conservative"] == "True"
        )
        date = row["datetime_utc"][:10]
        records.append({
            "evidence_id": f"test-ecostress-{time_class}",
            "category": "thermal",
            "level": "summary",
            "source": {
                "id": "ecostress", "name": "NASA ECOSTRESS", "product_id": "ECO_L2T_LSTE.002",
                "product_version": "002", "record_id": row["image_id"],
                "collection_ids": ["NASA/ECOSTRESS/L2T_LSTE/V2"],
            },
            "scope": {"kind": "facility", "id": FACILITY_ID, "nominal_resolution_m": 70},
            "time": {"start_date": date, "end_date": date},
            "indicator": "median_of_scene_median_lst_contrasts",
            "value": float(row["delta_median_c"]),
            "unit": "°C",
            "value_class": "satellite_derived",
            "availability": "available",
            "valid_observation_count": 1,
            "processing": {
                "method_id": "RH-27",
                "definition": "Median across the cohort of same-scene AOI median LST minus built-reference median LST.",
                "reference_area": {"definition": row["reference_type"]},
            },
            "quality": {"screening_profile": "RH-27 conservative", "screening_status": "passed",
                        "validation_status": "provisional"},
            "thermal": {"time_class": time_class, "ecostress": {
                "aoi_coverage_fraction": float(row["aoi_relaxed_3k_fraction"]),
                "reference_coverage_fraction": float(row["ref_relaxed_3k_fraction"]),
                "coverage_rule": "Relaxed 3 K valid-pixel fraction",
                "obstruction_list_match": row["obstruction_list_match"] == "True",
            }},
            "provenance": {"artifact_ref": PUBLICATION_PATH, "inputs": [f"data/research/{artifact}"]},
            "publication_status": "approved",
        })
    return {
        "schema_version": 1,
        "source_id": "ecostress",
        "facility_id": FACILITY_ID,
        "publication_status": "approved",
        "approval_ref": "docs/RH-30-test-approval.md",
        "coverage_scope": {"description": "Test scope of three screened scene summaries",
                           "artifact_ref": PUBLICATION_PATH},
        "availability": "complete",
        "records": records,
    }


class FacilityEvidenceTests(TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def sources(self, url=URL):
        response = self.client.get(url)
        self.assertEqual(response.status_code, 200, response.text)
        self.assertEqual(response.json()["schema_version"], 1)
        return {item["source_id"]: item for item in response.json()["sources"]}

    def publication_file(self):
        directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        self.enterContext(patch("app.services.evidence.ECOSTRESS_DIR", directory))
        return directory / f"{FACILITY_ID}.json"

    def test_all_five_landsat_publications_retain_values_and_quality(self):
        self.assertEqual(len(FACILITIES), 5)
        for facility in FACILITIES:
            facility_id = facility["facility_id"]
            with self.subTest(facility_id=facility_id):
                sources = self.sources(ROUTE.format(facility_id=facility_id))
                landsat = sources["landsat"]
                legacy = facility["satellite_analysis"]
                self.assertEqual(landsat["availability"], "complete")
                self.assertIsNotNone(landsat["coverage_scope"])
                self.assertIsNone(landsat["approval_ref"])
                records = {item["indicator"]: item for item in landsat["records"]}
                mean = records["mean_p99_lst_contrast"]
                frequency = records["p99_lst_contrast_frequency"]
                self.assertEqual((mean["value"], mean["unit"]), (legacy["mean_anomaly_c"], "°C"))
                self.assertEqual((frequency["value"], frequency["unit"]), (legacy["anomaly_frequency"], "1"))
                self.assertEqual(frequency["thermal"]["threshold_c"], 1.0)
                self.assertIn("p99", mean["processing"]["definition"])
                self.assertIn(">=", frequency["processing"]["definition"])
                self.assertEqual(mean["processing"]["reference_area"]["inner_m"], 500)
                for record in records.values():
                    self.assertEqual(record["time"]["start_date"], legacy["start_date"])
                    self.assertEqual(record["time"]["end_date"], legacy["end_date"])
                    self.assertEqual(record["valid_observation_count"], legacy["valid_observations"])
                    self.assertEqual(record["quality"]["limitations"], legacy["quality_notes"])
                    self.assertEqual(record["quality"]["confidence"], legacy["data_confidence"])
                    self.assertIsNone(record["quality"]["validation_status"])
                    self.assertEqual(record["quality"]["uncertainty"], [])
                    self.assertEqual(record["publication_status"], "approved")
                    self.assertEqual(record["scope"]["nominal_resolution_m"], 100)
                    self.assertEqual(record["scope"]["grid_spacing_m"], 30)

    def test_missing_ecostress_is_explicit_even_with_research_data_present(self):
        self.publication_file()
        self.assertTrue((RESEARCH / "rh27_ecostress/RH-27-observation-inventory.csv").is_file())
        source = self.sources()["ecostress"]
        self.assertEqual(source["availability"], "missing")
        self.assertIn("RH-30", source["reason"])
        self.assertEqual(source["records"], [])
        self.assertIsNone(source["coverage_scope"])

    def test_independent_published_ecostress_cohorts(self):
        batch = ecostress_fixture()
        self.publication_file().write_text(json.dumps(batch), encoding="utf-8")
        sources = self.sources()
        self.assertEqual(sources["landsat"]["records"][0]["value"], 0.29)
        source = sources["ecostress"]
        self.assertEqual(source["availability"], "complete")
        self.assertEqual(source["approval_ref"], batch["approval_ref"])
        self.assertEqual(len(source["records"]), 3)
        results = {record["thermal"]["time_class"]: record for record in source["records"]}
        self.assertEqual(set(results), {"day", "night", "twilight"})
        for original in batch["records"]:
            record = results[original["thermal"]["time_class"]]
            self.assertEqual(record["value"], original["value"])
            self.assertEqual(record["indicator"], "median_of_scene_median_lst_contrasts")
            self.assertEqual(record["scope"]["nominal_resolution_m"], 70)
            self.assertIsNone(record["scope"]["grid_spacing_m"])
            self.assertIsNone(record["thermal"]["ecostress"]["geolocation_quality"])
            self.assertIsNone(record["thermal"]["ecostress"]["obstruction_status"])
            self.assertEqual(record["quality"]["validation_status"], "provisional")

    def test_invalid_publications_are_isolated_and_sanitized(self):
        path = self.publication_file()
        batch = ecostress_fixture()
        expected_landsat = self.sources()["landsat"]
        duplicate_record = deepcopy(batch["records"][0])
        invalid = {
            "malformed": "{unparseable",
            "unsupported version": json.dumps({**batch, "schema_version": 2}),
            "wrong facility": json.dumps({**batch, "facility_id": "plo_002"}),
            "wrong source": json.dumps({**batch, "source_id": "landsat"}),
            "wrong record facility": json.dumps({**batch, "records": [
                {**duplicate_record, "scope": {"kind": "facility", "id": "plo_002"}}]}),
            "wrong record source": json.dumps({**batch, "records": [
                {**duplicate_record, "source": {**duplicate_record["source"], "id": "landsat"}}]}),
            "duplicate record": json.dumps({**batch, "records": [*batch["records"], duplicate_record]}),
            "cross-source ID collision": json.dumps({**batch, "records": [
                {**duplicate_record, "evidence_id": expected_landsat["records"][0]["evidence_id"]}]}),
            "research batch": json.dumps({**batch, "publication_status": "research"}),
            "draft record": json.dumps({**batch, "records": [{**duplicate_record, "publication_status": "draft"}]}),
            "research record": json.dumps({**batch, "records": [{**duplicate_record, "publication_status": "research"}]}),
            "research artifact": json.dumps({**batch, "records": [
                {**duplicate_record, "provenance": {"artifact_ref": "data/research/rh27_ecostress/example.json"}}]}),
            "other facility artifact": json.dumps({**batch, "records": [
                {**duplicate_record, "provenance": {"artifact_ref": "data/pilot/evidence/ecostress/plo_002.json"}}]}),
            "absolute approval path": json.dumps({**batch, "approval_ref": "C:/private/publication.md"}),
            "missing declared scope": json.dumps({**batch, "coverage_scope": None}),
        }
        for case, contents in invalid.items():
            with self.subTest(case=case):
                path.write_text(contents, encoding="utf-8")
                sources = self.sources()
                self.assertEqual(sources["landsat"], expected_landsat)
                self.assertEqual(sources["ecostress"]["availability"], "unavailable")
                self.assertEqual(sources["ecostress"]["records"], [])
                self.assertNotIn(str(path.parent), sources["ecostress"]["reason"])

    def test_empty_complete_and_partial_batches_have_distinct_meanings(self):
        path = self.publication_file()
        batch = ecostress_fixture()
        path.write_text(json.dumps({**batch, "records": []}), encoding="utf-8")
        source = self.sources()["ecostress"]
        self.assertEqual(source["availability"], "complete")
        self.assertEqual(source["records"], [])
        self.assertEqual(source["coverage_scope"], batch["coverage_scope"])

        record = {**batch["records"][0], "availability": "missing", "value": None,
                  "reason": "This cohort has no valid coverage.", "valid_observation_count": 0}
        partial = {**batch, "availability": "incomplete", "reason": "Coverage is partial.",
                   "records": [record, batch["records"][1]]}
        path.write_text(json.dumps(partial), encoding="utf-8")
        source = self.sources()["ecostress"]
        self.assertEqual(source["availability"], "incomplete")
        self.assertEqual([item["availability"] for item in source["records"]], ["missing", "available"])
        path.write_text(json.dumps({**batch, "records": [record]}), encoding="utf-8")
        self.assertEqual(self.sources()["ecostress"]["availability"], "unavailable")

    def test_landsat_incomplete_lineage_preserves_values_and_unknown_count(self):
        legacy = FACILITIES[0]
        summary = dict(legacy["satellite_analysis"])
        summary.pop("valid_observations")
        facility = Facility.model_validate({**legacy, "satellite_analysis": summary})
        directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        with patch("app.main._find_facility", return_value=facility), patch("app.services.evidence.LANDSAT_DIR", directory):
            source = self.sources()["landsat"]
        self.assertEqual(source["availability"], "incomplete")
        mean = source["records"][0]
        self.assertEqual(mean["value"], 0.29)
        self.assertIsNone(mean["valid_observation_count"])
        self.assertIsNone(mean["processing"]["reference_area"])

    def test_landsat_catalog_default_zero_needs_original_publication_count(self):
        legacy = FACILITIES[0]
        summary = {
            **legacy["satellite_analysis"], "valid_observations": 0,
            "mean_anomaly_c": None, "anomaly_frequency": None,
        }
        facility = Facility.model_validate({**legacy, "satellite_analysis": summary})
        directory = Path(self.enterContext(TemporaryDirectory())).resolve()
        original = directory / f"{FACILITY_ID}_satellite_analysis.json"
        with patch("app.main._find_facility", return_value=facility), patch("app.services.evidence.LANDSAT_DIR", directory):
            original.write_text(json.dumps({"sensor": summary["sensor"]}), encoding="utf-8")
            absent = self.sources()["landsat"]["records"][0]
            original.write_text(json.dumps(summary), encoding="utf-8")
            documented = self.sources()["landsat"]["records"][0]
        self.assertEqual(absent["availability"], documented["availability"])
        self.assertIsNone(absent["valid_observation_count"])
        self.assertEqual(documented["valid_observation_count"], 0)

    def test_unknown_facility_and_catalog_failure(self):
        unknown = self.client.get(ROUTE.format(facility_id="unknown"))
        self.assertEqual((unknown.status_code, unknown.json()), (404, {"detail": "Facility not found"}))
        original_read = Path.read_text

        def read_path(path, *args, **kwargs):
            if path == PILOT / "facilities.json":
                raise OSError("private location")
            return original_read(path, *args, **kwargs)

        with patch.object(Path, "read_text", read_path):
            failed = self.client.get(URL)
        self.assertEqual((failed.status_code, failed.json()), (500, {"detail": "Could not load facility data"}))

    def test_legacy_routes_are_independent_of_a_bad_new_publication(self):
        routes = (
            "/facilities", f"/facilities/{FACILITY_ID}", f"/facilities/{FACILITY_ID}/thermal",
            f"/facilities/{FACILITY_ID}/thermal/observations", f"/consumers?facility_id={FACILITY_ID}",
            "/heat-sources?latitude=44.87&longitude=26.00", f"/development-sites?facility_id={FACILITY_ID}",
        )
        scenario = {"thermal_power_mw": 1, "hours_per_year": 2000, "delivered_fraction": 0.8}
        report_url = f"/facilities/{FACILITY_ID}/opportunity-report"
        baseline = [self.client.get(route) for route in routes]
        old_scenario = self.client.post("/scenarios", json=scenario)
        old_report = self.client.post(report_url, json={"scenario": scenario})
        self.publication_file().write_text("{}", encoding="utf-8")
        self.assertEqual(self.sources()["ecostress"]["availability"], "unavailable")
        for route, old in zip(routes, baseline, strict=True):
            with self.subTest(route=route):
                self.assertEqual(old.status_code, 200, old.text)
                new = self.client.get(route)
                self.assertEqual((new.status_code, new.json()), (200, old.json()))
        self.assertEqual(old_scenario.status_code, 200)
        self.assertEqual(self.client.post("/scenarios", json=scenario).json(), old_scenario.json())
        new_report = self.client.post(report_url, json={"scenario": scenario})
        self.assertEqual((old_report.status_code, new_report.status_code), (200, 200))
        self.assertEqual(new_report.headers["content-disposition"], old_report.headers["content-disposition"])
        self.assertEqual(
            [page.extract_text() for page in PdfReader(io.BytesIO(new_report.content)).pages],
            [page.extract_text() for page in PdfReader(io.BytesIO(old_report.content)).pages],
        )

    def test_openapi_contract_matches_generated_api_and_storage_model(self):
        contract = json.loads((ROOT / "docs/facility-evidence.openapi.json").read_text(encoding="utf-8"))
        generated = self.client.get("/openapi.json").json()
        expected = contract["paths"][ROUTE]["get"]
        actual = generated["paths"][ROUTE]["get"]
        self.assertEqual(schema_shape(actual["parameters"]), schema_shape(expected["parameters"]))
        self.assertEqual(schema_shape(actual["responses"]), schema_shape(expected["responses"]))
        for key, schema in contract["components"]["schemas"].items():
            with self.subTest(schema=key):
                if key == "EvidencePublicationBatch":
                    storage = EvidencePublicationBatch.model_json_schema(ref_template="#/components/schemas/{model}")
                    storage.pop("$defs")
                    self.assertEqual(schema_shape(storage), schema_shape(schema))
                else:
                    self.assertEqual(schema_shape(generated["components"]["schemas"][key]), schema_shape(schema))
        response = self.client.get(URL)
        self.assertEqual(EvidenceResponse.model_validate_json(response.content).model_dump(mode="json"), response.json())


class EvidenceModelTests(TestCase):
    def test_invalid_indicators_timestamps_counts_coverage_and_lineage(self):
        record = ecostress_fixture()["records"][0]
        invalid_overrides = (
            {"value": float("nan")}, {"value": float("inf")}, {"value": True}, {"unit": "MW"},
            {"time": {"start_date": "2023-02-30"}},
            {"time": {"start_date": "2023-02-02", "end_date": "2023-02-01"}},
            {"time": {"acquired_at": "2023-02-02T12:00:00"}},
            {"time": {"acquired_at": "2023-02-02T12:00:00+02:00"}},
            {"time": {"acquired_at": 1672871359}},
            {"valid_observation_count": -1}, {"valid_observation_count": 0},
            {"thermal": {"time_class": "day", "ecostress": {"aoi_coverage_fraction": 1.01}}},
            {"thermal": {"time_class": "day", "ecostress": {"reference_coverage_fraction": -0.01}}},
            {"thermal": {"time_class": "day", "ecostress": {"obstruction_status": "verified_clear",
                                                           "obstruction_list_match": True}}},
            {"thermal": {"time_class": "day", "ecostress": {"obstruction_status": "verified_clear",
                                                           "obstruction_list_match": False}}},
            {"quality": {"uncertainty": [{"statistic": "mean", "value": -1, "unit": "K", "target": "retrieval"}]}},
            {"quality": {"uncertainty": [{"statistic": "mean", "value": 1, "unit": "K", "target": "indicator"}]}},
            {"provenance": {"artifact_ref": "data/pilot/../../private.txt"}},
            {"source": {**record["source"], "url": "https://user:secret@example.org/product"}},
            {"source": {**record["source"], "url": "https://example.org/product?access_token=secret"}},
            {"source": {"id": "ecostress", "name": "NASA ECOSTRESS"}},
            {"indicator": "mean_p99_lst_contrast"},
        )
        for override in invalid_overrides:
            with self.subTest(override=override), self.assertRaises(ValidationError):
                EvidenceRecord.model_validate_json(json.dumps({**record, **override}))

    def test_zero_and_missing_have_distinct_record_rules(self):
        record = ecostress_fixture()["records"][0]
        zero = EvidenceRecord.model_validate_json(json.dumps({**record, "value": 0}))
        self.assertEqual(zero.value, 0)
        missing = {**record, "availability": "missing", "value": None, "reason": "No usable measurement."}
        self.assertIsNone(EvidenceRecord.model_validate_json(json.dumps(missing)).value)
        for overrides in ({"value": 0}, {"reason": None}, {"availability": "available"}):
            with self.subTest(overrides=overrides), self.assertRaises(ValidationError):
                EvidenceRecord.model_validate_json(json.dumps({**missing, **overrides}))

    def test_actual_ecostress_scene_and_retrieval_uncertainty(self):
        artifact = "rh27_ecostress/RH-27-observation-inventory.csv"
        row = csv_rows(RESEARCH / artifact)[0]
        record = ecostress_fixture()["records"][1]
        record.update(
            evidence_id=f"ecostress:{row['image_id']}:{row['facility_id']}",
            level="observation",
            time={"acquired_at": row["datetime_utc"].replace(" ", "T") + "Z"},
            indicator="median_lst_contrast",
            value=float(row["delta_median_c"]),
            valid_observation_count=None,
            processing={**record["processing"], "definition": "Same-scene AOI median LST minus built-reference median LST."},
            provenance={"artifact_ref": f"data/research/{artifact}"},
            publication_status="research",
        )
        record["quality"]["uncertainty"] = [{
            "statistic": "mean", "value": float(row["aoi_err_used_k_mean"]),
            "unit": "K", "target": "retrieval", "support": "facility_aoi",
        }]
        evidence = EvidenceRecord.model_validate_json(json.dumps(record))
        self.assertEqual(evidence.time.acquired_at.isoformat(), "2023-01-04T22:29:19+00:00")
        self.assertEqual(evidence.source.record_id, row["image_id"])
        self.assertEqual(evidence.value, 0.7407661418625715)
        self.assertEqual(evidence.quality.uncertainty[0].value, 0.8712094564540048)
        self.assertEqual(evidence.quality.uncertainty[0].target, "retrieval")
        self.assertEqual(evidence.publication_status, "research")

    def test_actual_industrial_and_contextual_values_fit_the_shared_model(self):
        industrial = csv_rows(PILOT / "industrial_data.csv")[0]
        demand = csv_rows(RESEARCH / "RH-29-heat-demand-summary.csv")
        district = next(row for row in demand if row["scope_id"] == "35774")
        firms_path = "rh35_supplementary/RH-35-firms-pilot-detections.csv"
        meteo_path = "rh35_supplementary/RH-35-era5-context-matched.csv"
        detection = csv_rows(RESEARCH / firms_path)[0]
        weather = csv_rows(RESEARCH / meteo_path)[0]
        examples = (
            ("press", {"url": industrial["source_url"]}, "industrial", "reported",
             "facility", industrial["facility_id"], "electricity_generation",
             industrial["reported_electricity_mwh_per_year"], "MWh/year", "data/pilot/industrial_data.csv"),
            ("Hotmaps", {"product_id": "Total heat density 0.18.0"}, "heat_demand", "modeled",
             "area", demand[0]["scope_id"], "building_heat_demand", demand[0]["demand_gwh_year"],
             "GWh/year", "data/research/RH-29-heat-demand-summary.csv"),
            ("sEEnergies", {"product_id": "D5.1 district heating areas"}, "heat_demand", "modeled",
             "area", district["scope_id"], "district_heating_area_demand", district["demand_gwh_year"],
             "GWh/year", "data/research/RH-29-heat-demand-summary.csv"),
            ("FIRMS", {"product_id": "VIIRS S-NPP Collection 2"}, "thermal_detection", "satellite_derived",
             "area", "detection-footprint", "brightness_temperature", detection["brightness"],
             "K", f"data/research/{firms_path}"),
            ("ERA5-Land", {"product_id": "ECMWF/ERA5_LAND/HOURLY"}, "meteorology", "reanalysis",
             "area", f"{weather['grid_x']},{weather['grid_y']}", "air_temperature_2m", weather["temperature_2m"],
             "K", f"data/research/{meteo_path}"),
        )
        for name, source, category, value_class, scope, scope_id, indicator, value, unit, artifact in examples:
            with self.subTest(source=name):
                record = EvidenceRecord.model_validate({
                    "evidence_id": f"{name}:{scope_id}:{indicator}", "category": category,
                    "level": "summary" if category in {"industrial", "heat_demand"} else "observation",
                    "source": {"id": name.lower(), "name": name, **source},
                    "scope": {"kind": scope, "id": scope_id}, "indicator": indicator, "value": float(value),
                    "unit": unit, "value_class": value_class, "availability": "available",
                    "provenance": {"artifact_ref": artifact}, "publication_status": "research",
                })
                self.assertEqual(record.value, float(value))
                self.assertEqual((record.scope.kind, record.value_class), (scope, value_class))
