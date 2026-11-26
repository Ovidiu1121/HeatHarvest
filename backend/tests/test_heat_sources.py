import json
import unittest
from math import degrees
from pathlib import Path
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.models.facility import Coordinates, Facility, SatelliteAnalysis


PILOT_DIR = Path(__file__).resolve().parents[2] / "data" / "pilot"
URL = "/heat-sources"


def fictional_facility(facility_id: str, distance_km: float | None, **overrides) -> Facility:
    """A facility east of (0, 0) at the given distance, or without coordinates when distance is None."""
    coordinates = (Coordinates() if distance_km is None
                   else Coordinates(latitude=0, longitude=degrees(distance_km / 6371.0088)))
    return Facility(facility_id=facility_id, name=f"Fictional facility {facility_id}",
                    coordinates=coordinates, **overrides)


class PilotHeatSourceTests(unittest.TestCase):
    """Searches from every published consumer, checked against the existing facility matching."""

    @classmethod
    def setUpClass(cls):
        cls.consumers = json.loads((PILOT_DIR / "consumers.json").read_text(encoding="utf-8"))

    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_each_consumer_finds_the_facilities_that_match_it(self):
        facilities = self.client.get("/facilities").json()["facilities"]
        for consumer in self.consumers:
            with self.subTest(consumer_id=consumer["consumer_id"]):
                response = self.client.get(URL, params=consumer["coordinates"])
                self.assertEqual(response.status_code, 200)
                expected = sorted(
                    ((facility["facility_id"], match["distance_km"])
                     for facility in facilities for match in facility["nearby_consumers"]
                     if match["consumer_id"] == consumer["consumer_id"]),
                    key=lambda item: item[1],
                )
                found = [(source["facility_id"], source["distance_km"])
                         for source in response.json()["heat_sources"]]
                self.assertEqual([facility_id for facility_id, _ in found],
                                 [facility_id for facility_id, _ in expected])
                for (_, distance), (_, matching_distance) in zip(found, expected, strict=True):
                    self.assertAlmostEqual(distance, matching_distance, places=9)

    def test_heat_sources_carry_the_published_facility_information(self):
        response = self.client.get(URL, params=self.consumers[0]["coordinates"]).json()
        self.assertEqual(response["location"], self.consumers[0]["coordinates"])
        self.assertEqual(response["radius_km"], 10)
        self.assertTrue(response["heat_sources"])
        self.assertIn("potential heat sources", " ".join(response["notes"]))
        self.assertIn("not validated pipeline routes", " ".join(response["notes"]))
        for source in response["heat_sources"]:
            with self.subTest(facility_id=source["facility_id"]):
                facility = self.client.get(f"/facilities/{source['facility_id']}").json()
                for field in ("name", "industrial_sector", "operator", "facility_source_url",
                              "coordinates", "public_industrial_data"):
                    self.assertEqual(source[field], facility[field])
                analysis = facility["satellite_analysis"]
                self.assertEqual(source["thermal_evidence"], {
                    "published": analysis["valid_observations"] > 0,
                    "valid_observations": analysis["valid_observations"],
                    "data_confidence": analysis["data_confidence"],
                    "mean_anomaly_c": analysis["mean_anomaly_c"],
                    "anomaly_frequency": analysis["anomaly_frequency"],
                })


class HeatSourceSearchTests(unittest.TestCase):
    """Search rules, using fictional facilities around (0, 0)."""

    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def search(self, facilities, **params):
        with patch("app.main._load_facilities", return_value=facilities):
            response = self.client.get(URL, params={"latitude": 0, "longitude": 0, **params})
        self.assertEqual(response.status_code, 200, response.text[:200])
        return response.json()

    def test_results_are_sorted_by_distance(self):
        result = self.search([fictional_facility("far", 8), fictional_facility("near", 2),
                              fictional_facility("middle", 5)])
        self.assertEqual([source["facility_id"] for source in result["heat_sources"]],
                         ["near", "middle", "far"])
        for source, distance in zip(result["heat_sources"], (2, 5, 8), strict=True):
            self.assertAlmostEqual(source["distance_km"], distance)

    def test_radius_boundary_is_inclusive(self):
        result = self.search([fictional_facility("outside", 10.0001), fictional_facility("edge", 10)])
        self.assertEqual([source["facility_id"] for source in result["heat_sources"]], ["edge"])
        self.assertEqual(result["heat_sources"][0]["distance_km"], 10)

    def test_smaller_radius_limits_the_results(self):
        result = self.search([fictional_facility("near", 2), fictional_facility("far", 6)], radius_km=5)
        self.assertEqual(result["radius_km"], 5)
        self.assertEqual([source["facility_id"] for source in result["heat_sources"]], ["near"])

    def test_empty_results_and_facilities_without_coordinates(self):
        for facilities in ([], [fictional_facility("missing", None)], [fictional_facility("far", 12)]):
            with self.subTest(facilities=[facility.facility_id for facility in facilities]):
                result = self.search(facilities)
                self.assertEqual(result["heat_sources"], [])
                self.assertEqual(result["location"], {"latitude": 0, "longitude": 0})

    def test_unpublished_thermal_evidence_is_marked(self):
        published = fictional_facility("published", 1, satellite_analysis=SatelliteAnalysis(
            valid_observations=3, data_confidence="low", mean_anomaly_c=1.5, anomaly_frequency=0.5))
        result = self.search([published, fictional_facility("unpublished", 2)])
        evidence = {source["facility_id"]: source["thermal_evidence"] for source in result["heat_sources"]}
        self.assertEqual(evidence["published"], {"published": True, "valid_observations": 3,
                                                 "data_confidence": "low", "mean_anomaly_c": 1.5,
                                                 "anomaly_frequency": 0.5})
        self.assertEqual(evidence["unpublished"], {"published": False, "valid_observations": 0,
                                                   "data_confidence": "unknown", "mean_anomaly_c": None,
                                                   "anomaly_frequency": None})

    def test_invalid_locations_and_radii_return_422(self):
        valid = {"latitude": "0", "longitude": "0"}
        for params in (
            {"longitude": "0"}, {"latitude": "0"},
            {**valid, "latitude": "90.1"}, {**valid, "latitude": "-90.1"},
            {**valid, "longitude": "180.1"}, {**valid, "longitude": "-180.1"},
            {**valid, "latitude": "nan"}, {**valid, "longitude": "inf"}, {**valid, "latitude": "abc"},
            {**valid, "radius_km": "0"}, {**valid, "radius_km": "-1"}, {**valid, "radius_km": "10.5"},
            {**valid, "radius_km": "nan"},
        ):
            with self.subTest(params=params):
                response = self.client.get(URL, params=params)
                self.assertEqual(response.status_code, 422)
                self.assertIn("detail", response.json())

    def test_unreadable_facility_data_returns_http_error(self):
        error = HTTPException(status_code=500, detail="Could not load facility data")
        with patch("app.main._load_facilities", side_effect=error):
            response = self.client.get(URL, params={"latitude": 0, "longitude": 0})
        self.assertEqual(response.status_code, 500)
        self.assertEqual(response.json()["detail"], "Could not load facility data")


if __name__ == "__main__":
    unittest.main()
