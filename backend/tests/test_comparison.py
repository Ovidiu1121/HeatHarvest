import json
import unittest
from collections import Counter
from pathlib import Path
from types import SimpleNamespace
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient

from app.main import app
from app.models.facility import Coordinates, Facility, IndustrialData, SatelliteAnalysis
from app.services.development_sites import DevelopmentSiteDataUnavailable
from app.services.ranking import ConsumerInventory


PILOT_DIR = Path(__file__).resolve().parents[2] / "data" / "pilot"
URL = "/comparison"


class PilotComparisonTests(unittest.TestCase):
    """Every indicator must equal what the existing endpoints already publish."""

    @classmethod
    def setUpClass(cls):
        cls.facility_ids = [facility["facility_id"] for facility in
                            json.loads((PILOT_DIR / "facilities.json").read_text(encoding="utf-8"))]

    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 200, response.text)
        self.result = response.json()
        self.rows = {row["facility_id"]: row for row in self.result["facilities"]}

    def get(self, path):
        response = self.client.get(path)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_one_row_per_facility_in_catalog_order(self):
        self.assertEqual([row["facility_id"] for row in self.result["facilities"]], self.facility_ids)
        self.assertEqual(self.result["consumer_radius_km"], 10)

    def test_ranking_and_consumers_match_the_facility_matching(self):
        for facility_id in self.facility_ids:
            with self.subTest(facility_id=facility_id):
                facility = self.get(f"/facilities/{facility_id}")
                row = self.rows[facility_id]
                consumers = facility["nearby_consumers"]
                self.assertEqual(row["ranking"], facility["ranking"])
                self.assertEqual(row["coordinates"], facility["coordinates"])
                self.assertEqual(row["consumer_inventory_status"], facility["consumer_inventory_status"])
                self.assertEqual(row["consumers"]["total"], len(consumers))
                self.assertEqual(row["consumers"]["nearest_distance_km"], consumers[0]["distance_km"] if consumers else None)
                self.assertEqual(row["consumers"]["verified"], sum(c["certainty"] == "confirmed" for c in consumers))
                self.assertEqual({o["value"]: o["count"] for o in row["consumers"]["by_category"]},
                                 dict(Counter(c["category"] for c in consumers)))

    def test_development_sites_match_the_site_search(self):
        for facility_id in self.facility_ids:
            with self.subTest(facility_id=facility_id):
                sites = self.get(f"/development-sites?facility_id={facility_id}&status=priority&status=review")
                summary = self.rows[facility_id]["development_sites"]
                self.assertEqual(summary["availability"], sites["data_status"])
                self.assertEqual(summary["radius_km"], sites["radius_km"])
                self.assertEqual((summary["priority"], summary["review"]),
                                 (sites["counts"]["priority"], sites["counts"]["review"]))

    def test_thermal_and_source_evidence_match_the_published_data(self):
        for facility_id in self.facility_ids:
            with self.subTest(facility_id=facility_id):
                facility = self.get(f"/facilities/{facility_id}")
                analysis = facility["satellite_analysis"]
                thermal = self.rows[facility_id]["thermal"]
                self.assertEqual(thermal["published"], analysis["valid_observations"] > 0)
                for key in ("valid_observations", "data_confidence", "sensor", "start_date", "end_date"):
                    self.assertEqual(thermal[key], analysis[key])
                self.assertEqual(self.rows[facility_id]["public_industrial_data"], facility["public_industrial_data"])
                evidence = self.get(f"/facilities/{facility_id}/evidence")
                self.assertEqual(self.rows[facility_id]["evidence_sources"],
                                 [{"source_id": s["source_id"], "availability": s["availability"], "reason": s["reason"]}
                                  for s in evidence["sources"]])

    def test_notes_rule_out_a_combined_ranking(self):
        notes = " ".join(self.result["notes"])
        self.assertIn("not combined into a new score", notes)
        self.assertIn("does not confirm heat demand", notes)
        self.assertIn("not a measure of recoverable heat", notes)


NO_EVIDENCE = SimpleNamespace(sources=[])


def consumer(consumer_id, distance_deg, category="hospital", certainty="osm_tagged"):
    return {"consumer_id": consumer_id, "name": consumer_id, "category": category, "certainty": certainty,
            "coordinates": {"latitude": 0.0, "longitude": distance_deg}}


class FictionalComparisonTests(unittest.TestCase):

    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        self.enterContext(patch("app.services.comparison.get_facility_evidence", return_value=NO_EVIDENCE))

    def compare(self, facilities, inventory, sites=None):
        self.enterContext(patch("app.main._load_facilities", return_value=facilities))
        self.enterContext(patch("app.main.get_consumer_inventory", return_value=inventory))
        self.enterContext(patch("app.services.comparison.search_development_sites",
                                side_effect=sites or DevelopmentSiteDataUnavailable("No screening for this facility.")))
        response = self.client.get(URL)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()["facilities"]

    def test_counts_nearest_and_verified_consumers(self):
        facility = Facility(facility_id="fac", name="Fictional facility", coordinates=Coordinates(latitude=0, longitude=0))
        inventory = ConsumerInventory(status="incomplete", consumers=[
            consumer("far", 0.05, "greenhouse"), consumer("near", 0.01, certainty="confirmed"), consumer("out", 1.0),
        ])
        [row] = self.compare([facility], inventory)
        self.assertEqual(row["consumers"]["total"], 2)
        self.assertAlmostEqual(row["consumers"]["nearest_distance_km"], 1.112, places=2)
        self.assertEqual(row["consumers"]["verified"], 1)
        self.assertEqual(row["consumers"]["by_category"],
                         [{"value": "greenhouse", "count": 1}, {"value": "hospital", "count": 1}])

    def test_missing_values_are_listed_not_estimated(self):
        facility = Facility(facility_id="bare", name="Facility without data", coordinates=Coordinates())
        [row] = self.compare([facility], None)
        self.assertEqual(row["consumers"], {"total": 0, "nearest_distance_km": None, "verified": 0, "by_category": []})
        self.assertEqual(row["development_sites"],
                         {"availability": "unavailable", "radius_km": None, "priority": None, "review": None,
                          "reason": "No screening for this facility."})
        self.assertFalse(row["thermal"]["published"])
        gaps = " ".join(row["data_gaps"])
        for expected in ("coordinates are missing", "consumer inventory is unavailable", "No geographic priority",
                         "No reported energy figures", "No published satellite observations",
                         "Development site data is unavailable"):
            self.assertIn(expected, gaps)

    def test_complete_data_has_no_gaps_for_those_values(self):
        facility = Facility(
            facility_id="full", name="Facility with data", coordinates=Coordinates(latitude=0, longitude=0),
            public_industrial_data=IndustrialData(reported_heat_mwh_per_year=10.0),
            satellite_analysis=SatelliteAnalysis(valid_observations=3, data_confidence="low"),
        )
        sites = SimpleNamespace(data_status="available", radius_km=10.0, counts=SimpleNamespace(priority=2, review=1))
        inventory = ConsumerInventory(status="incomplete", consumers=[consumer("near", 0.01)])
        [row] = self.compare([facility], inventory, sites=lambda **_: sites)
        self.assertEqual(row["development_sites"]["priority"], 2)
        gaps = " ".join(row["data_gaps"])
        for absent in ("coordinates", "reported energy", "satellite observations", "Development site"):
            self.assertNotIn(absent, gaps)

    def test_unavailable_evidence_source_is_named(self):
        facility = Facility(facility_id="fac", name="Fictional facility", coordinates=Coordinates(latitude=0, longitude=0))
        evidence = SimpleNamespace(sources=[
            SimpleNamespace(source_id="landsat", availability="complete", reason=None),
            SimpleNamespace(source_id="ecostress", availability="missing", reason="No approved publication."),
        ])
        self.enterContext(patch("app.services.comparison.get_facility_evidence", return_value=evidence))
        [row] = self.compare([facility], None)
        self.assertIn("ECOSTRESS: No approved publication.", row["data_gaps"])
        self.assertFalse(any(gap.startswith("Landsat") for gap in row["data_gaps"]))

    def test_no_facilities_and_unreadable_catalog(self):
        self.assertEqual(self.compare([], None), [])
        with patch("app.main._load_facilities", side_effect=HTTPException(500, "Could not load facility data")):
            self.assertEqual(self.client.get(URL).status_code, 500)


if __name__ == "__main__":
    unittest.main()
