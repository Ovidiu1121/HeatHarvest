import json
import unittest
from math import degrees
from unittest.mock import patch

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.models.facility import Coordinates
from app.services.ranking import ConsumerInventory, rank_opportunity


ORIGIN = Coordinates(latitude=0, longitude=0)
AUDIT = "Fictional inventory coverage audit"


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
            patch("app.main.Path.read_text", return_value=json.dumps(facilities)),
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
            self.assertEqual(results[1]["nearby_consumers"], [])

            for item in results:
                url = f"/facilities/{item['facility_id']}"
                self.assertEqual(client.get(url).json(), item)
                self.assertEqual(client.get(f"{url}/thermal").json(), item["satellite_analysis"])

    def test_pilot_inventory_defaults_to_unavailable(self):
        with TestClient(app) as client:
            response = client.get("/facilities")
        self.assertEqual(response.status_code, 200)
        facilities = response.json()["facilities"]
        self.assertTrue(facilities)
        for facility in facilities:
            ranking = facility["ranking"]
            self.assertIsNone(ranking["opportunity_score"])
            self.assertIsNone(ranking["confidence_score"])
            self.assertIn("inventory is unavailable", " ".join(ranking["reasons"]))
