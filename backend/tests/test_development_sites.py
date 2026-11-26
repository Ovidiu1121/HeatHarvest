import csv
import json
from pathlib import Path
from shutil import copyfile
from tempfile import TemporaryDirectory
from unittest import TestCase
from unittest.mock import patch

from fastapi.testclient import TestClient

from app.main import _load_facilities, app


ROOT = Path(__file__).resolve().parents[2]
PILOT = ROOT / "data/pilot/land_screening"
FINAL = "osm_land_final_results.geojson"
PAIRS = "osm_land_facility_pairs.csv"
COVERAGE = "combined_search_area.geojson"
URL = "/development-sites"
CLIENT = TestClient(app)


def read_collection(name):
    return json.loads((PILOT / name).read_text(encoding="utf-8-sig"))


def index(collection):
    return {row["properties"]["candidate_id"]: row for row in collection["features"]}


def schema_shape(value):
    """Ignore generated display titles and property order when comparing schemas."""
    if isinstance(value, dict):
        return {
            key: sorted(item) if key == "required" and isinstance(item, list) else schema_shape(item)
            for key, item in value.items() if key not in {"title", "description"}
        }
    if isinstance(value, list):
        return [schema_shape(item) for item in value]
    return value


class DevelopmentSiteContractTests(TestCase):
    def test_published_api_matches_openapi_contract(self):
        contract = json.loads((ROOT / "docs/development-sites.openapi.json").read_text(encoding="utf-8"))
        generated = CLIENT.get("/openapi.json").json()
        actual = generated["paths"][URL]["get"]
        expected = contract["paths"][URL]["get"]
        self.assertEqual(
            {row["name"]: schema_shape(row) for row in actual["parameters"]},
            {row["name"]: schema_shape(row) for row in expected["parameters"]},
        )
        self.assertEqual(set(actual["responses"]), set(expected["responses"]))
        for code, response in expected["responses"].items():
            with self.subTest(status=code):
                self.assertEqual(
                    schema_shape(actual["responses"][code]["content"]["application/json"]["schema"]),
                    schema_shape(response["content"]["application/json"]["schema"]),
                )
        for key, schema in contract["components"]["schemas"].items():
            with self.subTest(schema=key):
                self.assertEqual(schema_shape(generated["components"]["schemas"][key]), schema_shape(schema))

    def test_regional_layers_use_final_geojson_classifications_and_geometry(self):
        shortlist = index(read_collection("osm_land_final_shortlist.geojson"))
        review = index(read_collection("osm_land_final_review.geojson"))
        default = CLIENT.get(URL)
        self.assertEqual(default.status_code, 200)
        self.assertEqual(default.json()["counts"], {"priority": len(shortlist), "review": len(review)})
        self.assertEqual(set(index(default.json())), set(shortlist))
        self.assertIsNone(default.json()["facility_id"])
        both = CLIENT.get(URL, params=[("status", "priority"), ("status", "review")]).json()
        self.assertEqual(set(index(both)), set(shortlist) | set(review))
        self.assertEqual(set(index(CLIENT.get(URL, params={"status": "review"}).json())), set(review))
        for candidate_id, feature in index(both).items():
            published = (shortlist | review)[candidate_id]
            self.assertEqual(feature["geometry"], published["geometry"])
            self.assertEqual(feature["properties"]["final_preliminary_tier"], published["properties"]["final_preliminary_tier"])
            evidence = feature["properties"]["current_visual_review"]
            if evidence is not None:
                self.assertNotIn("notes", evidence)
            source_visual = published["properties"].get("current_visual_review_evidence") or {}
            classification = source_visual.get("notes", "").lower().partition("manual classification:")[2]
            if "electrical infrastructure" in classification.replace("-", " ") and feature["properties"]["status"] == "review":
                self.assertIn("possible_electrical_infrastructure", feature["properties"]["review_reasons"])
        self.assertEqual(both["distance_method"], "minimum_polygon_to_facility_footprint")
        self.assertEqual(both["data_status"], "available")

    def test_perimeter_distances_and_area_boundaries_match_saved_pairs(self):
        with (PILOT / PAIRS).open(encoding="utf-8-sig", newline="") as handle:
            pairs = list(csv.DictReader(handle))
        shortlist = index(read_collection("osm_land_final_shortlist.geojson"))
        final = index(read_collection(FINAL))
        self.assertEqual(
            {(row["candidate_id"], row["facility_id"]): float(row["distance_to_perimeter_m"]) for row in pairs},
            {(cid, pair["facility_id"]): pair["distance_to_perimeter_m"]
             for cid, feature in final.items() for pair in feature["properties"]["associated_facilities"]},
        )
        pair = next(row for row in pairs if row["candidate_id"] in shortlist
                    and float(row["distance_to_point_m"]) > float(row["distance_to_perimeter_m"]) > 0)
        candidate_id = pair["candidate_id"]
        area = shortlist[candidate_id]["properties"]["area_ha"]
        radius = float(pair["distance_to_perimeter_m"]) / 1000
        query = {"facility_id": pair["facility_id"], "radius_km": radius, "min_area_ha": area, "max_area_ha": area}
        response = CLIENT.get(URL, params=query)
        self.assertEqual(response.status_code, 200)
        site = index(response.json())[candidate_id]["properties"]
        self.assertIn({"facility_id": pair["facility_id"], "distance_km": radius}, site["associations"])
        self.assertEqual(response.json()["radius_km"], radius)
        query["radius_km"] = radius - 0.000001
        self.assertNotIn(candidate_id, index(CLIENT.get(URL, params=query).json()))

    def test_filter_and_facility_errors(self):
        for query in ({"status": "other"}, {"radius_km": 1}, {"min_area_ha": 2, "max_area_ha": 1},
                      {"min_area_ha": "nan"}, {"max_area_ha": -1},
                      {"facility_id": "plo_001", "radius_km": 10.1}):
            with self.subTest(query=query):
                self.assertEqual(CLIENT.get(URL, params=query).status_code, 422)
        self.assertEqual(CLIENT.get(URL, params={"facility_id": "../unknown"}).status_code, 404)
        empty = CLIENT.get(URL, params={"min_area_ha": 100000}).json()
        self.assertEqual(empty["features"], [])
        self.assertEqual(empty["data_status"], "available")

    def test_publication_distinguishes_screened_facilities_without_pairs_from_unscreened_catalog_entries(self):
        facility = _load_facilities()[0]
        screened = facility.model_copy(update={"facility_id": "test_screened_without_pairs"})
        unscreened = facility.model_copy(update={"facility_id": "test_unscreened"})
        with (
            TemporaryDirectory() as folder,
            patch("app.services.development_sites.LAND_SCREENING_DIR", Path(folder)),
            patch("app.main._load_facilities", return_value=[screened, unscreened]),
        ):
            for name in (FINAL, PAIRS):
                copyfile(PILOT / name, Path(folder, name))
            coverage = read_collection(COVERAGE)
            properties = coverage["features"][0]["properties"]
            properties["facility_ids"].append(screened.facility_id)
            properties["facility_count"] += 1
            Path(folder, COVERAGE).write_text(json.dumps(coverage), encoding="utf-8")

            response = CLIENT.get(URL, params={"facility_id": screened.facility_id})
            self.assertEqual(response.status_code, 200)
            self.assertEqual(response.json()["data_status"], "available")
            self.assertEqual(response.json()["counts"], {"priority": 0, "review": 0})
            self.assertEqual(response.json()["features"], [])

            response = CLIENT.get(URL, params={"facility_id": unscreened.facility_id})
            self.assertEqual(response.status_code, 503)
            self.assertEqual(response.json(), {"detail": "RH-39 screening is unavailable for this facility."})

    def test_missing_or_invalid_coverage_cannot_confirm_a_facility_search(self):
        with TemporaryDirectory() as folder, patch("app.services.development_sites.LAND_SCREENING_DIR", Path(folder)):
            for name in (FINAL, PAIRS):
                copyfile(PILOT / name, Path(folder, name))
            for coverage in (None, '{"type":"FeatureCollection","features":[]}'):
                with self.subTest(coverage=coverage):
                    if coverage is not None:
                        Path(folder, COVERAGE).write_text(coverage, encoding="utf-8")
                    self.assertEqual(CLIENT.get(URL).status_code, 200)
                    response = CLIENT.get(URL, params={"facility_id": "plo_001"})
                    self.assertEqual(response.status_code, 503)
                    self.assertEqual(response.json(), {"detail": "RH-39 screening coverage is unavailable."})

    def test_missing_and_inconsistent_files_are_isolated(self):
        with TemporaryDirectory() as folder, patch("app.services.development_sites.LAND_SCREENING_DIR", Path(folder)):
            self.assertEqual(CLIENT.get(URL).status_code, 503)
            self.assertEqual(CLIENT.get("/consumers").status_code, 200)
            copyfile(PILOT / COVERAGE, Path(folder, COVERAGE))
            final = read_collection(FINAL)
            Path(folder, FINAL).write_text(json.dumps(final), encoding="utf-8")
            regional = CLIENT.get(URL).json()
            self.assertEqual(regional["data_status"], "partial")
            self.assertTrue(regional["features"])
            self.assertTrue(all(f["properties"]["associations"] is None for f in regional["features"]))
            self.assertEqual(CLIENT.get(URL, params={"facility_id": "plo_001"}).status_code, 503)
            Path(folder, PAIRS).write_text(
                "candidate_id,facility_id,distance_to_perimeter_m\n"
                f'{next(iter(index(final)))},plo_001,0\n', encoding="utf-8",
            )
            self.assertEqual(CLIENT.get(URL).json()["data_status"], "partial")
            self.assertEqual(CLIENT.get(URL, params={"facility_id": "plo_001"}).status_code, 503)

    def test_future_pending_review_and_invalid_geometry(self):
        with TemporaryDirectory() as folder, patch("app.services.development_sites.LAND_SCREENING_DIR", Path(folder)):
            final = read_collection(FINAL)
            selected, invalid = read_collection("osm_land_final_shortlist.geojson")["features"][:2]
            selected["properties"]["final_preliminary_tier"] = "visual_review_pending"
            selected["properties"]["final_preliminary_priority"] = False
            selected["geometry"] = {"type": "MultiPolygon", "coordinates": [selected["geometry"]["coordinates"]]}
            invalid["geometry"]["coordinates"] = [[[0, 0], [1, 0], [1, 1], [2, 2]]]
            final["features"] = [selected, invalid]
            Path(folder, FINAL).write_text(json.dumps(final), encoding="utf-8")
            response = CLIENT.get(URL, params={"status": "review"}).json()
            self.assertEqual(response["counts"], {"priority": 0, "review": 1})
            self.assertEqual(response["data_status"], "partial")
            self.assertEqual(response["features"][0]["geometry"]["type"], "MultiPolygon")
            self.assertEqual(response["features"][0]["properties"]["final_preliminary_tier"], "visual_review_pending")
