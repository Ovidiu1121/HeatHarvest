import json
import unittest
from math import degrees
from pathlib import Path
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import app
from app.models.facility import Coordinates, Facility
from app.services.ranking import ConsumerInventory


PILOT_DIR = Path(__file__).resolve().parents[2] / "data" / "pilot"
URL = "/consumers"


class PilotConsumerFilterTests(unittest.TestCase):
    """Filters on the published pilot data, checked against the unchanged facility matching."""

    @classmethod
    def setUpClass(cls):
        cls.inventory = json.loads((PILOT_DIR / "consumers.json").read_text(encoding="utf-8"))
        cls.facility_ids = [facility["facility_id"] for facility in
                            json.loads((PILOT_DIR / "facilities.json").read_text(encoding="utf-8"))]

    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def get(self, **params):
        response = self.client.get(URL, params=params)
        self.assertEqual(response.status_code, 200, response.text)
        return response.json()

    def test_without_filters_every_consumer_is_listed(self):
        result = self.get()
        self.assertEqual({c["consumer_id"] for c in result["consumers"]},
                         {c["consumer_id"] for c in self.inventory})
        self.assertEqual(result["total"], len(self.inventory))
        names = [(c["name"], c["consumer_id"]) for c in result["consumers"]]
        self.assertEqual(names, sorted(names))
        self.assertIsNone(result["facility_id"])
        self.assertIsNone(result["radius_km"])

    def test_without_filters_a_facility_gets_exactly_its_matching_consumers(self):
        for facility_id in self.facility_ids:
            with self.subTest(facility_id=facility_id):
                matching = self.client.get(f"/facilities/{facility_id}").json()["nearby_consumers"]
                result = self.get(facility_id=facility_id)
                self.assertEqual(result["consumers"], matching)
                self.assertEqual(result["total"], len(matching))
                self.assertEqual(result["radius_km"], 10)

    def test_smaller_radius_keeps_the_nearest_consumers_in_order(self):
        for facility_id in self.facility_ids:
            matching = self.get(facility_id=facility_id)["consumers"]
            for radius in (0.5, 2, 3.5, 7):
                with self.subTest(facility_id=facility_id, radius=radius):
                    result = self.get(facility_id=facility_id, radius_km=radius)
                    self.assertEqual(result["consumers"],
                                     [c for c in matching if c["distance_km"] <= radius])

    def test_several_categories_return_their_union(self):
        both = self.get(category=["hospital", "greenhouse"])["consumers"]
        self.assertTrue(both)
        self.assertEqual({c["category"] for c in both}, {"hospital", "greenhouse"})
        self.assertEqual(
            {c["consumer_id"] for c in both},
            {c["consumer_id"] for name in ("hospital", "greenhouse")
             for c in self.get(category=name)["consumers"]},
        )

    def test_verification_filter(self):
        confirmed = self.get(certainty="confirmed")["consumers"]
        expected = {c["consumer_id"] for c in self.inventory if c.get("certainty") == "confirmed"}
        self.assertTrue(expected)
        self.assertEqual({c["consumer_id"] for c in confirmed}, expected)

    def test_all_filters_together_return_the_intersection(self):
        facility_id = self.facility_ids[0]
        params = {"facility_id": facility_id, "radius_km": 6, "category": ["hospital", "industrial"],
                  "certainty": "osm_tagged"}
        result = self.get(**params)
        expected = [c for c in self.get(facility_id=facility_id)["consumers"]
                    if c["distance_km"] <= 6 and c["category"] in ("hospital", "industrial")
                    and c["certainty"] == "osm_tagged"]
        self.assertTrue(expected)
        self.assertEqual(result["consumers"], expected)

    def test_filter_options_follow_the_radius_but_not_the_other_filters(self):
        facility_id = self.facility_ids[0]
        area = self.get(facility_id=facility_id, radius_km=4)
        filtered = self.get(facility_id=facility_id, radius_km=4, category="hospital", certainty="confirmed")
        for key in ("total", "categories", "certainties"):
            self.assertEqual(filtered[key], area[key])
        self.assertEqual(sum(o["count"] for o in area["categories"]), area["total"])
        self.assertEqual(sum(o["count"] for o in area["certainties"]), area["total"])
        self.assertLess(area["total"], self.get(facility_id=facility_id)["total"])

    def test_no_match_is_an_empty_list_not_an_error(self):
        result = self.get(category="not_a_category")
        self.assertEqual(result["consumers"], [])
        self.assertEqual(result["total"], len(self.inventory))

    def test_filters_do_not_change_the_ranking(self):
        facility_id = self.facility_ids[0]
        before = self.client.get(f"/facilities/{facility_id}").json()
        self.get(facility_id=facility_id, radius_km=1, category="hospital", certainty="confirmed")
        self.assertEqual(self.client.get(f"/facilities/{facility_id}").json(), before)

    def test_notes_explain_verification_and_the_ranking_baseline(self):
        notes = " ".join(self.get(facility_id=self.facility_ids[0])["notes"])
        self.assertIn("does not confirm heat demand", notes)
        self.assertIn("10 km baseline", notes)
        self.assertIn("straight-line", notes)


def consumer(consumer_id: str, distance_km: float, **fields) -> dict:
    """A fictional consumer east of (0, 0) at the given distance."""
    return {"consumer_id": consumer_id, "name": f"Consumer {consumer_id}", "category": "hospital",
            "coordinates": {"latitude": 0.0, "longitude": degrees(distance_km / 6371.0088)}, **fields}


FICTIONAL_FACILITY = Facility(facility_id="fac_1", name="Fictional facility",
                              coordinates=Coordinates(latitude=0, longitude=0))


class FictionalConsumerFilterTests(unittest.TestCase):

    def setUp(self):
        self.client = self.enterContext(TestClient(app))
        self.enterContext(patch("app.main._load_facilities", return_value=[
            FICTIONAL_FACILITY, Facility(facility_id="no_coords", name="No coordinates", coordinates=Coordinates()),
        ]))

    def use_inventory(self, *consumers):
        inventory = None if consumers == (None,) else ConsumerInventory(status="incomplete", consumers=list(consumers))
        self.enterContext(patch("app.main.get_consumer_inventory", return_value=inventory))

    def test_radius_limits_the_consumers(self):
        self.use_inventory(consumer("inside", 2.0 - 1e-9), consumer("outside", 2.1))
        ids = [c["consumer_id"] for c in self.client.get(URL, params={"facility_id": "fac_1", "radius_km": 2}).json()["consumers"]]
        self.assertEqual(ids, ["inside"])

    def test_missing_verification_can_be_filtered_as_unknown(self):
        self.use_inventory(consumer("a", 1, certainty="confirmed"), consumer("b", 1))
        result = self.client.get(URL, params={"certainty": "unknown"}).json()
        self.assertEqual([c["consumer_id"] for c in result["consumers"]], ["b"])
        self.assertEqual(result["certainties"], [{"value": "confirmed", "count": 1}, {"value": "unknown", "count": 1}])

    def test_invalid_records_are_left_out(self):
        self.use_inventory(consumer("ok", 1), {"consumer_id": "broken"}, consumer("no_category", 1, category=None))
        result = self.client.get(URL).json()
        self.assertEqual([c["consumer_id"] for c in result["consumers"]], ["ok"])

    def test_unavailable_inventory(self):
        self.use_inventory(None)
        for params in ({}, {"facility_id": "fac_1"}):
            with self.subTest(params=params):
                result = self.client.get(URL, params=params).json()
                self.assertEqual(result["inventory_status"], "unavailable")
                self.assertEqual(result["consumers"], [])
                self.assertEqual(result["total"], 0)

    def test_facility_without_coordinates_has_no_consumers_and_says_why(self):
        self.use_inventory(consumer("a", 1))
        result = self.client.get(URL, params={"facility_id": "no_coords"}).json()
        self.assertEqual(result["consumers"], [])
        self.assertIn("coordinates are missing", " ".join(result["notes"]))

    def test_invalid_requests(self):
        self.use_inventory(consumer("a", 1))
        self.assertEqual(self.client.get(URL, params={"facility_id": "unknown"}).status_code, 404)
        for params in ({"radius_km": 0}, {"radius_km": -1}, {"radius_km": 10.5}, {"radius_km": "nan"},
                       {"radius_km": "inf"}, {"certainty": "verified"}, {"category": ""},
                       {"category": "x" * 65}, {"facility_id": ""}):
            with self.subTest(params=params):
                self.assertEqual(self.client.get(URL, params=params).status_code, 422)


if __name__ == "__main__":
    unittest.main()
