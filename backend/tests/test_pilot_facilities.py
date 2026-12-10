import csv
import json
import tempfile
import unittest
from io import BytesIO
from pathlib import Path
from unittest.mock import patch
from urllib.parse import quote

from fastapi.testclient import TestClient
from pypdf import PdfReader

from app import main as main_module
from app.main import app
from app.models.facility import Facility


PILOT_DIR = Path(__file__).resolve().parents[2] / "data" / "pilot"
PILOT_IDS = ["plo_001", "plo_002", "plo_003", "plo_004", "plo_005"]
SCENARIO = {"thermal_power_mw": 2.5, "hours_per_year": 4000,
            "delivered_fraction": 0.8, "price_eur_per_mwh": 50}
REPORT_SECTIONS = (
    "1. Facility profile", "2. Landsat surface temperature evidence",
    "3. Consumer matching and geographic ranking", "4. Energy scenario",
    "5. Public sources", "6. Next step: on-site energy audit",
)
OBSERVATIONS_APPENDIX = "Appendix · Published Landsat observations"


def load_pilot_facilities() -> list[dict]:
    return json.loads((PILOT_DIR / "facilities.json").read_text(encoding="utf-8"))


def load_published_observations(facility_id: str) -> dict:
    path = PILOT_DIR / "landsat" / f"{facility_id}_anomalies.json"
    return json.loads(path.read_text(encoding="utf-8"))


def load_facility_sources(facility_id: str) -> dict:
    with (PILOT_DIR / "facilities.csv").open(encoding="utf-8-sig", newline="") as source_file:
        return next(row for row in csv.DictReader(source_file) if row["facility_id"] == facility_id)


def read_pdf(content: bytes) -> tuple[str, list[str]]:
    """Return the report text with whitespace collapsed, and every link in the document."""
    document = PdfReader(BytesIO(content))
    text = " ".join(" ".join(page.extract_text() for page in document.pages).split())
    links = [
        annotation.get_object()["/A"]["/URI"]
        for page in document.pages for annotation in page.get("/Annots", [])
        if "/URI" in annotation.get_object().get("/A", {})
    ]
    return text, links


class PilotFacilityEndpointTests(unittest.TestCase):
    """Every read endpoint, for every pilot facility, checked against the files in data/pilot."""

    @classmethod
    def setUpClass(cls):
        cls.records = {record["facility_id"]: record for record in load_pilot_facilities()}

    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_pilot_lists_exactly_the_five_facilities_in_file_order(self):
        self.assertEqual(list(self.records), PILOT_IDS)
        response = self.client.get("/facilities")
        self.assertEqual(response.status_code, 200)
        self.assertEqual([item["facility_id"] for item in response.json()["facilities"]], PILOT_IDS)

    def test_list_and_detail_match_the_published_facility_records(self):
        listed = {item["facility_id"]: item for item in self.client.get("/facilities").json()["facilities"]}
        for facility_id, record in self.records.items():
            with self.subTest(facility_id=facility_id):
                response = self.client.get(f"/facilities/{facility_id}")
                self.assertEqual(response.status_code, 200)
                facility = response.json()
                self.assertEqual(facility, listed[facility_id])

                expected = Facility.model_validate(record).model_dump(
                    mode="json", exclude={"nearby_consumers", "ranking"},
                )
                derived = ("nearby_consumers", "ranking", "consumer_inventory_status")
                self.assertEqual({k: v for k, v in facility.items() if k not in derived}, expected)
                self.assertEqual(facility["name"], record["name"])
                self.assertEqual(facility["coordinates"], record["coordinates"])

    def test_operator_and_facility_source_come_from_the_pilot_list(self):
        listed = {item["facility_id"]: item for item in self.client.get("/facilities").json()["facilities"]}
        for facility_id in PILOT_IDS:
            with self.subTest(facility_id=facility_id):
                sources = load_facility_sources(facility_id)
                self.assertEqual(listed[facility_id]["operator"], sources["operator"].strip() or None)
                self.assertEqual(listed[facility_id]["facility_source_url"], sources["source_url"])
                self.assertTrue(listed[facility_id]["facility_source_url"].startswith("https://"))

    def test_operator_and_facility_source_are_optional(self):
        record = Facility.model_validate({"facility_id": "fixture", "name": "Fixture", "coordinates": {}})
        self.assertIsNone(record.operator)
        self.assertIsNone(record.facility_source_url)

    def test_matching_returns_sorted_consumers_within_the_radius(self):
        consumer_ids = {
            record["consumer_id"]
            for record in json.loads((PILOT_DIR / "consumers.json").read_text(encoding="utf-8"))
        }
        for facility_id in PILOT_IDS:
            with self.subTest(facility_id=facility_id):
                facility = self.client.get(f"/facilities/{facility_id}").json()
                consumers = facility["nearby_consumers"]
                distances = [consumer["distance_km"] for consumer in consumers]
                self.assertTrue(consumers)
                self.assertEqual(distances, sorted(distances))
                self.assertTrue(all(0 <= distance <= 10 for distance in distances))
                self.assertLessEqual({consumer["consumer_id"] for consumer in consumers}, consumer_ids)
                self.assertAlmostEqual(facility["ranking"]["opportunity_score"], 100 * (1 - distances[0] / 10))
                self.assertIn(f"Nearest identified consumer: {consumers[0]['consumer_id']}",
                              " ".join(facility["ranking"]["reasons"]))

    def test_thermal_summary_matches_the_published_record(self):
        for facility_id, record in self.records.items():
            with self.subTest(facility_id=facility_id):
                response = self.client.get(f"/facilities/{facility_id}/thermal")
                self.assertEqual(response.status_code, 200)
                expected = Facility.model_validate(record).satellite_analysis.model_dump(mode="json")
                self.assertEqual(response.json(), expected)

    def test_thermal_observations_for_published_and_unpublished_facilities(self):
        for facility_id, record in self.records.items():
            with self.subTest(facility_id=facility_id):
                response = self.client.get(f"/facilities/{facility_id}/thermal/observations")
                published_count = record["satellite_analysis"]["valid_observations"]
                if published_count == 0:
                    self.assertEqual(response.status_code, 404)
                    self.assertEqual(response.json()["detail"],
                                     "No published thermal observations for this facility")
                    continue

                self.assertEqual(response.status_code, 200)
                published = load_published_observations(facility_id)
                usable = [row for row in published["observations"] if row.get("usable") is True]
                self.assertEqual(response.json(), {
                    "facility_id": facility_id,
                    "metadata": published["metadata"],
                    "count": published_count,
                    "observations": usable,
                })

    def test_plo_004_published_for_operating_period_only(self):
        # processing/satellite README section 12/15 (RH-41): Petrotel was shut down in Oct 2025;
        # only its operating period (until 2025-09-30) is published.
        analysis = self.records["plo_004"]["satellite_analysis"]
        self.assertGreater(analysis["valid_observations"], 0)
        self.assertLessEqual(analysis["end_date"], "2025-09-30")
        response = self.client.get("/facilities/plo_004/thermal/observations")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertEqual(body["count"], analysis["valid_observations"])
        self.assertTrue(all(row["date"] <= "2025-09-30" for row in body["observations"]))
        self.assertEqual(body["metadata"]["published_period_until"], "2025-09-30")

    def test_unknown_facility_returns_404_on_every_route(self):
        for method, url in (
            ("get", "/facilities/does-not-exist"),
            ("get", "/facilities/does-not-exist/thermal"),
            ("get", "/facilities/does-not-exist/thermal/observations"),
            ("post", "/facilities/does-not-exist/opportunity-report"),
        ):
            with self.subTest(url=url):
                response = self.client.request(method, url, json={} if method == "post" else None)
                self.assertEqual(response.status_code, 404)
                self.assertEqual(response.json()["detail"], "Facility not found")


class PilotOpportunityReportTests(unittest.TestCase):
    """One PDF per pilot facility, checked for key content rather than layout."""

    @classmethod
    def setUpClass(cls):
        cls.records = {record["facility_id"]: record for record in load_pilot_facilities()}

    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def _download(self, facility_id: str, body: dict) -> tuple[str, list[str]]:
        response = self.client.post(f"/facilities/{facility_id}/opportunity-report", json=body)
        self.assertEqual(response.status_code, 200, response.text[:200])
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertEqual(response.headers["content-disposition"],
                         f'attachment; filename="heatharvest-{facility_id}-opportunity-report.pdf"')
        self.assertEqual(response.headers["cache-control"], "no-store")
        self.assertTrue(response.content.startswith(b"%PDF-"))
        return read_pdf(response.content)

    def test_report_for_each_facility_contains_profile_evidence_and_sources(self):
        for facility_id, record in self.records.items():
            with self.subTest(facility_id=facility_id):
                text, links = self._download(facility_id, {})
                facility = self.client.get(f"/facilities/{facility_id}").json()

                self.assertIn(record["name"], text)
                self.assertIn(f"Facility {facility_id}", text)
                for section in REPORT_SECTIONS:
                    self.assertIn(section, text)
                self.assertIn("No scenario assumptions supplied.", text)

                consumers = facility["nearby_consumers"]
                self.assertIn(f"{len(consumers)} potential consumers were identified within 10 km.", text)
                for consumer in consumers:
                    self.assertIn(consumer["name"], text)
                    if consumer.get("source_url"):
                        self.assertIn(consumer["source_url"], links)

                sources = load_facility_sources(facility_id)
                for url in (sources["source_url"], sources["coordinate_source_url"],
                            record["public_industrial_data"]["source_url"]):
                    if url:
                        self.assertIn(url, links)

    def test_report_includes_observations_only_when_published(self):
        for facility_id, record in self.records.items():
            with self.subTest(facility_id=facility_id):
                text, _ = self._download(facility_id, {})
                if record["satellite_analysis"]["valid_observations"] == 0:
                    self.assertIn("Published Landsat observations are unavailable for this facility.", text)
                    self.assertNotIn(OBSERVATIONS_APPENDIX, text)
                    continue

                self.assertIn(OBSERVATIONS_APPENDIX, text)
                self.assertNotIn("Published Landsat observations are unavailable", text)
                published = load_published_observations(facility_id)
                for row in published["observations"]:
                    if row.get("usable") is True:
                        self.assertIn(row["date"], text)

    def test_report_with_scenario_for_each_facility_matches_the_simulator(self):
        scenario = self.client.post("/scenarios", json=SCENARIO).json()
        for facility_id in PILOT_IDS:
            with self.subTest(facility_id=facility_id):
                text, _ = self._download(facility_id, {"scenario": SCENARIO})
                self.assertIn("Assumption-based estimate", text)
                self.assertIn(f"{scenario['estimated_delivered_mwh_year']:,.8g} MWh/year", text)
                self.assertIn(f"{scenario['indicative_gross_energy_value_eur_year']:,.8g} EUR/year", text)
                self.assertNotIn("No scenario assumptions supplied.", text)

    def test_report_requires_a_json_body(self):
        response = self.client.post("/facilities/plo_001/opportunity-report")
        self.assertEqual(response.status_code, 422)
        self.assertNotIn("content-disposition", response.headers)


class ThermalObservationFileTests(unittest.TestCase):
    """Error branches of /thermal/observations, using a temporary copy of the data/pilot layout.

    app.main builds its data paths from its own __file__, so pointing __file__ into a
    temporary directory makes the app read fixture files instead of the real pilot data.
    """

    FACILITY_ID = "fixture-published"

    def setUp(self):
        root = Path(self.enterContext(tempfile.TemporaryDirectory()))
        self.landsat = root / "data" / "pilot" / "landsat"
        self.landsat.mkdir(parents=True)
        self.facilities_file = root / "data" / "pilot" / "facilities.json"
        self.write_facilities([{
            "facility_id": self.FACILITY_ID, "name": "Fictional facility",
            "coordinates": {"latitude": 0, "longitude": 0},
            "satellite_analysis": {"valid_observations": 2},
        }])
        self.enterContext(patch.object(main_module, "__file__", str(root / "backend" / "app" / "main.py")))
        self.client = self.enterContext(TestClient(app))

    def write_facilities(self, records):
        self.facilities_file.write_text(json.dumps(records), encoding="utf-8")

    def write_observations(self, content):
        path = self.landsat / f"{self.FACILITY_ID}_anomalies.json"
        if isinstance(content, bytes):
            path.write_bytes(content)
        else:
            path.write_text(content if isinstance(content, str) else json.dumps(content), encoding="utf-8")

    def get_observations(self):
        return self.client.get(f"/facilities/{self.FACILITY_ID}/thermal/observations")

    def valid_file(self, **overrides):
        return {
            "metadata": {"facility_id": self.FACILITY_ID, "anomaly_threshold_c": 0.5},
            "observations": [
                {"date": "2024-01-01", "usable": True, "anomaly_p99_c": 1.0},
                {"date": "2024-02-01", "usable": True, "anomaly_p99_c": 2.0},
            ],
            **overrides,
        }

    def test_returns_only_usable_dict_rows(self):
        usable = self.valid_file()["observations"]
        self.write_observations(self.valid_file(observations=[
            usable[0], {"date": "2024-01-15", "usable": False}, "not a row",
            {"date": "2024-01-20", "usable": "true"}, usable[1],
        ]))
        response = self.get_observations()
        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            "facility_id": self.FACILITY_ID, "metadata": self.valid_file()["metadata"],
            "count": 2, "observations": usable,
        })

    def test_no_published_observations_ignores_an_existing_file(self):
        self.write_facilities([{"facility_id": self.FACILITY_ID, "name": "Fictional facility",
                                "coordinates": {}, "satellite_analysis": {"valid_observations": 0}}])
        self.write_observations(self.valid_file())
        response = self.get_observations()
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "No published thermal observations for this facility")

    def test_missing_file_returns_404(self):
        response = self.get_observations()
        self.assertEqual(response.status_code, 404)
        self.assertEqual(response.json()["detail"], "Thermal observations file not found")

    def test_unreadable_file_returns_500(self):
        for content in ("{", "", b"\xff\xfe\x00not utf-8"):
            with self.subTest(content=content):
                self.write_observations(content)
                response = self.get_observations()
                self.assertEqual(response.status_code, 500)
                self.assertEqual(response.json()["detail"], "Could not read thermal observations")

    def test_invalid_format_returns_500(self):
        valid = self.valid_file()
        for name, content in (
            ("not an object", [valid]),
            ("missing metadata", {"observations": valid["observations"]}),
            ("metadata not an object", self.valid_file(metadata=[])),
            ("other facility", self.valid_file(metadata={"facility_id": "plo_001"})),
            ("missing facility id", self.valid_file(metadata={})),
            ("missing observations", {"metadata": valid["metadata"]}),
            ("observations not a list", self.valid_file(observations={"date": "2024-01-01"})),
        ):
            with self.subTest(name):
                self.write_observations(content)
                response = self.get_observations()
                self.assertEqual(response.status_code, 500)
                self.assertEqual(response.json()["detail"], "Invalid thermal observations format")

    def test_count_mismatch_with_summary_returns_500(self):
        usable = self.valid_file()["observations"]
        for rows in (usable[:1], [*usable, {"date": "2024-03-01", "usable": True}]):
            with self.subTest(rows=len(rows)):
                self.write_observations(self.valid_file(observations=rows))
                response = self.get_observations()
                self.assertEqual(response.status_code, 500)
                self.assertEqual(response.json()["detail"],
                                 "Thermal observations do not match the published summary")

    def test_report_falls_back_to_the_summary_when_the_file_is_invalid(self):
        self.write_observations(self.valid_file(observations=[]))
        with self.assertLogs("app.main", level="WARNING"):
            response = self.client.post(f"/facilities/{self.FACILITY_ID}/opportunity-report", json={})
        self.assertEqual(response.status_code, 200)
        text, _ = read_pdf(response.content)
        self.assertIn("Individual published observations are unavailable for export", text)
        self.assertNotIn(OBSERVATIONS_APPENDIX, text)

    def test_report_filename_uses_a_safe_facility_id(self):
        for facility_id, filename in (
            ("plant #7 ș", "heatharvest-plant-7-opportunity-report.pdf"),
            ("###", "heatharvest-facility-opportunity-report.pdf"),
        ):
            with self.subTest(facility_id=facility_id):
                self.write_facilities([{"facility_id": facility_id, "name": "Fictional facility",
                                        "coordinates": {"latitude": 0, "longitude": 0}}])
                response = self.client.post(
                    f"/facilities/{quote(facility_id, safe='')}/opportunity-report", json={},
                )
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.headers["content-disposition"], f'attachment; filename="{filename}"')


if __name__ == "__main__":
    unittest.main()
