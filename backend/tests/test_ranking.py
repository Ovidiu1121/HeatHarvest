import json
import sys
import unittest
from math import degrees
from pathlib import Path
from unittest.mock import patch

# Shared GIS code lives at the repository root. Add it here so this import does not
# depend on app.services.ranking having been imported first.
REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.append(str(REPO_ROOT))

from fastapi.testclient import TestClient  # noqa: E402
from pydantic import ValidationError  # noqa: E402

from app.main import app  # noqa: E402
from app.models.facility import Coordinates  # noqa: E402
from app.services.ranking import ConsumerInventory, rank_opportunity  # noqa: E402
from processing.gis.radius_search import find_nearby_consumers  # noqa: E402


ORIGIN = Coordinates(latitude=0, longitude=0)
AUDIT = "Fictional inventory coverage audit"
FACILITIES_FILE = REPO_ROOT / "data" / "pilot" / "facilities.json"


def patch_facilities_file(text: str):
    """Replace only the pilot facilities file; every other file read is unchanged."""
    original_read_text = Path.read_text

    def read_text(path, *args, **kwargs):
        if path.resolve() == FACILITIES_FILE:
            return text
        return original_read_text(path, *args, **kwargs)

    return patch.object(Path, "read_text", read_text)


def sample_consumer(consumer_id: str, distance_km: float) -> dict:
    return {
        "consumer_id": consumer_id,
        "name": f"Fictional consumer {consumer_id}",
        "category": "test fixture",
        "coordinates": {"latitude": 0, "longitude": degrees(distance_km / 6371.0088)},
    }


class RankingTests(unittest.TestCase):
    def test_absent_inventory(self):
        result = rank_opportunity(ORIGIN, None)
        self.assertIsNone(result.opportunity_score)
        self.assertIsNone(result.confidence_score)
        self.assertIn("unavailable", " ".join(result.reasons))

    def test_uses_nearest_consumer_and_quantified_coverage(self):
        inventory = ConsumerInventory(
            status="incomplete",
            consumers=[sample_consumer("far", 8), sample_consumer("near", 4)],
            coverage_source=AUDIT,
            coverage_fraction=0.75,
        )
        result = rank_opportunity(ORIGIN, inventory)
        self.assertAlmostEqual(result.opportunity_score, 60)
        self.assertEqual(result.confidence_score, 75)
        self.assertIn("near (4 km)", " ".join(result.reasons))
        self.assertIn("provisional", " ".join(result.reasons))

    def test_zero_distance_has_maximum_score(self):
        inventory = ConsumerInventory(
            status="complete", consumers=[sample_consumer("same-site", 0)],
            coverage_source=AUDIT, coverage_fraction=1,
        )
        result = rank_opportunity(ORIGIN, inventory)
        self.assertEqual(result.opportunity_score, 100)
        self.assertEqual(result.confidence_score, 100)

    def test_radius_boundary_and_zero_reasons(self):
        for distance, expected_score, expected_reason in (
            (9.9999, 0.001, "Nearest identified consumer"),
            (10, 0, "edge (10 km)"),
            (10.0001, 0, "No potential consumers were found"),
        ):
            with self.subTest(distance=distance):
                result = rank_opportunity(ORIGIN, ConsumerInventory(
                    status="complete", consumers=[sample_consumer("edge", distance)],
                    coverage_source=AUDIT,
                ))
                self.assertAlmostEqual(result.opportunity_score, expected_score)
                self.assertIsNone(result.confidence_score)
                self.assertIn(expected_reason, " ".join(result.reasons))

    def test_empty_inventory_requires_explicit_supported_completeness(self):
        for status, source, expected in (
            ("complete", AUDIT, 0),
            ("complete", "  ", None),
            ("incomplete", AUDIT, None),
        ):
            with self.subTest(status=status, source=source):
                result = rank_opportunity(ORIGIN, ConsumerInventory(
                    status=status, consumers=[], coverage_source=source,
                ))
                self.assertEqual(result.opportunity_score, expected)
                self.assertIsNone(result.confidence_score)

    def test_missing_or_invalid_facility_coordinates(self):
        inventory = ConsumerInventory(
            status="complete", consumers=[sample_consumer("near", 4)],
            coverage_source=AUDIT, coverage_fraction=1,
        )
        for coordinates in (Coordinates(), Coordinates.model_construct(latitude=91, longitude=0)):
            with self.subTest(coordinates=coordinates):
                result = rank_opportunity(coordinates, inventory)
                self.assertIsNone(result.opportunity_score)
                self.assertIsNone(result.confidence_score)
                self.assertIn("Facility coordinates", " ".join(result.reasons))

    def test_invalid_consumer_coordinates_degrade_coverage(self):
        for coordinates in (
            None, {}, {"latitude": float("nan"), "longitude": 0},
            {"latitude": 0, "longitude": float("inf")}, {"latitude": 91, "longitude": 0},
            {"latitude": True, "longitude": 0}, {"latitude": 0, "longitude": -181},
        ):
            invalid = {**sample_consumer("invalid", 0), "coordinates": coordinates}
            for valid_records, expected in (([], None), ([sample_consumer("near", 4)], 60)):
                with self.subTest(coordinates=coordinates, valid_records=valid_records):
                    result = rank_opportunity(ORIGIN, ConsumerInventory(
                        status="complete", consumers=[invalid, *valid_records],
                        coverage_source=AUDIT, coverage_fraction=1,
                    ))
                    self.assertEqual(result.opportunity_score, expected)
                    self.assertIsNone(result.confidence_score)
                    self.assertIn("were excluded", " ".join(result.reasons))
                    self.assertIn("inventory is incomplete", " ".join(result.reasons))

    def test_confidence_requires_documented_and_consistent_coverage(self):
        for status, source, fraction in (
            ("complete", None, 1), ("complete", AUDIT, None), ("incomplete", AUDIT, 1),
        ):
            with self.subTest(status=status, source=source, fraction=fraction):
                result = rank_opportunity(ORIGIN, ConsumerInventory(
                    status=status, consumers=[sample_consumer("near", 4)],
                    coverage_source=source, coverage_fraction=fraction,
                ))
                self.assertAlmostEqual(result.opportunity_score, 60)
                self.assertIsNone(result.confidence_score)

    def test_invalid_coverage_fractions_are_rejected(self):
        for fraction in (-0.1, 1.1, float("nan"), float("inf"), True):
            with self.subTest(fraction=fraction), self.assertRaises(ValidationError):
                ConsumerInventory(status="incomplete", consumers=[], coverage_fraction=fraction)


class RankingAPITests(unittest.TestCase):
    def test_list_and_detail_use_the_same_ranking_independently_of_landsat(self):
        base = {"name": "Fictional facility", "coordinates": ORIGIN.model_dump()}
        facilities = [
            {**base, "facility_id": "fixture-no-thermal"},
            {**base, "facility_id": "fixture-with-thermal", "satellite_analysis": {
                "valid_observations": 100, "anomaly_frequency": 0.9, "mean_anomaly_c": 3.0,
            }},
        ]
        inventory = ConsumerInventory(
            status="complete", coverage_source=AUDIT, coverage_fraction=1,
            consumers=[sample_consumer("near", 4)],
        )
        with (
            patch_facilities_file(json.dumps(facilities)),
            patch("app.main.get_consumer_inventory", return_value=inventory),
            TestClient(app) as client,
        ):
            response = client.get("/facilities")
            self.assertEqual(response.status_code, 200)
            results = response.json()["facilities"]
            self.assertEqual([item["facility_id"] for item in results], [
                "fixture-no-thermal", "fixture-with-thermal",
            ])
            self.assertEqual(results[0]["ranking"], results[1]["ranking"])
            self.assertEqual(results[0]["ranking"]["opportunity_score"], 60)
            self.assertEqual(results[0]["satellite_analysis"]["valid_observations"], 0)
            self.assertEqual(results[1]["satellite_analysis"]["anomaly_frequency"], 0.9)
            self.assertEqual(results[1]["nearby_consumers"][0]["distance_km"], 4)

            for item in results:
                url = f"/facilities/{item['facility_id']}"
                self.assertEqual(client.get(url).json(), item)
                self.assertEqual(client.get(f"{url}/thermal").json(), item["satellite_analysis"])

    def test_published_inventory_matches_each_pilot_and_preserves_site_evidence(self):
        inventory_file = Path(__file__).resolve().parents[2] / "data" / "pilot" / "consumers.json"
        records = json.loads(inventory_file.read_text(encoding="utf-8"))
        with TestClient(app) as client:
            response = client.get("/facilities")
            self.assertEqual(response.status_code, 200)
            for facility in response.json()["facilities"]:
                facility_id = facility["facility_id"]
                with self.subTest(facility_id=facility_id):
                    self.assertEqual(client.get(f"/facilities/{facility_id}").json(), facility)
                    self.assertEqual(facility["consumer_inventory_status"], "incomplete")
                    coordinates = facility["coordinates"]
                    expected = find_nearby_consumers(
                        coordinates["latitude"], coordinates["longitude"], records, round_distance=False,
                    )
                    self.assertEqual(facility["nearby_consumers"], [
                        {"source_name": None, **record} for record in expected
                    ])
                    expected_score = 100 * (1 - expected[0]["distance_km"] / 10) if expected else None
                    self.assertEqual(facility["ranking"]["opportunity_score"], expected_score)
                    self.assertIsNone(facility["ranking"]["confidence_score"])

    def test_published_empty_inventory_is_incomplete_and_missing_file_is_unavailable(self):
        with patch("app.main.PILOT_CONSUMERS") as source, TestClient(app) as client:
            source.read_text.return_value = "[]"
            empty = client.get("/facilities/plo_001").json()
            self.assertEqual(empty["consumer_inventory_status"], "incomplete")
            self.assertEqual(empty["nearby_consumers"], [])
            self.assertIsNone(empty["ranking"]["opportunity_score"])

            source.read_text.side_effect = FileNotFoundError
            missing = client.get("/facilities/plo_001").json()
            self.assertEqual(missing["consumer_inventory_status"], "unavailable")
            self.assertEqual(missing["nearby_consumers"], [])
            self.assertIsNone(missing["ranking"]["opportunity_score"])

    def test_published_inventory_must_be_a_readable_json_array(self):
        with patch("app.main.PILOT_CONSUMERS") as source, TestClient(app) as client:
            for invalid in ('{"consumers": []}', "["):
                with self.subTest(invalid=invalid), self.assertLogs("app.main", level="WARNING"):
                    source.read_text.return_value = invalid
                    response = client.get("/facilities/plo_001")
                    self.assertEqual(response.status_code, 200)
                    self.assertEqual(response.json()["consumer_inventory_status"], "unavailable")

    def test_api_keeps_one_sorted_search_for_distances_ranking_and_sources(self):
        fixture = {
            "facility_id": "fixture-facility", "name": "Fictional facility",
            "coordinates": ORIGIN.model_dump(),
        }
        inventory = ConsumerInventory(
            status="complete", coverage_source=AUDIT, coverage_fraction=1,
            consumers=[
                sample_consumer("outside", 10.0001),
                sample_consumer("boundary", 10),
                {**sample_consumer("inside", 9.9999), "distance_km": 50,
                 "source_name": "Fictional source", "source_url": "https://example.invalid/source"},
            ],
        )
        with (
            patch_facilities_file(json.dumps([fixture])),
            patch("app.main.get_consumer_inventory", return_value=inventory),
            patch("app.services.ranking.find_nearby_consumers", wraps=find_nearby_consumers) as search,
            TestClient(app) as client,
        ):
            response = client.get("/facilities")
            self.assertEqual(response.status_code, 200)
            search.assert_called_once()
            facility = response.json()["facilities"][0]
            self.assertEqual(client.get("/facilities/fixture-facility").json(), facility)
            self.assertEqual(search.call_count, 2)

        self.assertEqual(facility["consumer_inventory_status"], "complete")
        self.assertAlmostEqual(facility["ranking"]["opportunity_score"], 0.001)
        self.assertEqual(facility["ranking"]["confidence_score"], 100)
        inside, boundary = facility["nearby_consumers"]
        self.assertEqual(inside["consumer_id"], "inside")
        self.assertAlmostEqual(inside["distance_km"], 9.9999)
        self.assertEqual(inside["source_name"], "Fictional source")
        self.assertEqual(inside["source_url"], "https://example.invalid/source")
        self.assertEqual(boundary["consumer_id"], "boundary")
        self.assertEqual(boundary["distance_km"], 10)
        self.assertIsNone(boundary["source_name"])
        self.assertIsNone(boundary["source_url"])

    def test_api_distinguishes_boundary_match_and_confirmed_empty(self):
        for distance, expected_matches, reason in (
            (10, 1, "edge (10 km)"), (10.0001, 0, "No potential consumers were found"),
        ):
            with self.subTest(distance=distance):
                facility = self._get_fictional_facility(ConsumerInventory(
                    status="complete", consumers=[sample_consumer("edge", distance)],
                    coverage_source=AUDIT,
                ))
                self.assertEqual(facility["consumer_inventory_status"], "complete")
                self.assertEqual(len(facility["nearby_consumers"]), expected_matches)
                self.assertEqual(facility["ranking"]["opportunity_score"], 0)
                self.assertIn(reason, " ".join(facility["ranking"]["reasons"]))

    def test_api_retains_valid_matches_when_coverage_is_incomplete(self):
        invalid = {**sample_consumer("invalid", 1), "coordinates": {"latitude": 91, "longitude": 0}}
        for inventory, expected_matches, expected_score in (
            (ConsumerInventory(status="incomplete", consumers=[]), 0, None),
            (ConsumerInventory(status="complete", consumers=[], coverage_source=None), 0, None),
            (ConsumerInventory(status="complete", coverage_source=AUDIT, coverage_fraction=1,
                               consumers=[invalid, sample_consumer("valid", 4)]), 1, 60),
        ):
            with self.subTest(inventory=inventory):
                facility = self._get_fictional_facility(inventory)
                self.assertEqual(facility["consumer_inventory_status"], "incomplete")
                self.assertEqual(len(facility["nearby_consumers"]), expected_matches)
                self.assertEqual(facility["ranking"]["opportunity_score"], expected_score)
                self.assertIsNone(facility["ranking"]["confidence_score"])

    def test_api_preserves_facility_with_missing_or_invalid_coordinates(self):
        inventory = ConsumerInventory(status="complete", consumers=[], coverage_source=AUDIT)
        for coordinates in (None, {}, {"latitude": 91, "longitude": 0}):
            with self.subTest(coordinates=coordinates):
                facility = self._get_fictional_facility(inventory, coordinates=coordinates)
                self.assertEqual(facility["coordinates"], Coordinates().model_dump())
                self.assertEqual(facility["consumer_inventory_status"], "incomplete")
                self.assertEqual(facility["nearby_consumers"], [])
                self.assertIsNone(facility["ranking"]["opportunity_score"])
                self.assertIsNone(facility["ranking"]["confidence_score"])
                self.assertIn("Facility coordinates", " ".join(facility["ranking"]["reasons"]))

    def test_unreadable_inventory_leaves_thermal_endpoints_independent(self):
        with (
            patch("app.main.PILOT_CONSUMERS") as source,
            TestClient(app) as client,
            self.assertLogs("app.main", level="WARNING"),
        ):
            load = source.read_text
            load.side_effect = OSError("Test inventory read failed")
            facilities = client.get("/facilities")
            self.assertEqual(facilities.status_code, 200)
            facility = next(
                item for item in facilities.json()["facilities"]
                if item["satellite_analysis"]["valid_observations"] > 0
            )
            self.assertEqual(facility["consumer_inventory_status"], "unavailable")
            self.assertEqual(facility["nearby_consumers"], [])
            self.assertIsNone(facility["ranking"]["opportunity_score"])
            self.assertIsNone(facility["ranking"]["confidence_score"])
            url = f"/facilities/{facility['facility_id']}"
            self.assertEqual(client.get(url).json(), facility)

            load.reset_mock()
            self.assertEqual(client.get(f"{url}/thermal").json(), facility["satellite_analysis"])
            observations = client.get(f"{url}/thermal/observations")
            self.assertEqual(observations.status_code, 200)
            self.assertEqual(observations.json()["count"], facility["satellite_analysis"]["valid_observations"])
            self.assertEqual(client.get("/facilities/fixture-missing").status_code, 404)
            load.assert_not_called()

    def test_invalid_facility_data_returns_http_error(self):
        with (
            patch_facilities_file('{"unexpected": "shape"}'),
            TestClient(app) as client,
            self.assertLogs("app.main", level="WARNING"),
        ):
            for url in ("/facilities", "/facilities/fixture-facility"):
                with self.subTest(url=url):
                    response = client.get(url)
                    self.assertEqual(response.status_code, 500)
                    self.assertEqual(response.json()["detail"], "Could not load facility data")

    def _get_fictional_facility(self, inventory, **overrides):
        fixture = {
            "facility_id": "fixture-facility", "name": "Fictional facility",
            "coordinates": ORIGIN.model_dump(), **overrides,
        }
        with (
            patch_facilities_file(json.dumps([fixture])),
            patch("app.main.get_consumer_inventory", return_value=inventory),
            TestClient(app) as client,
        ):
            response = client.get("/facilities/fixture-facility")
        self.assertEqual(response.status_code, 200)
        return response.json()
