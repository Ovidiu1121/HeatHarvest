import io
import json
import unittest
from unittest.mock import patch

from .verify_metadata import COLLECTION, group_candidates, observation_key, search, summarize_match

KEY = "38557_011_35TMK_20250425T014629"
ROW = {
    "image_id": "2025_04_25_014629_38557_011_35TMK", "acquired_at": "2025-04-25T01:46:29Z",
    "orbit_id": 38557, "scene_id": 11, "tile_id": "35TMK", "solar": {"class": "night"},
    "nasa_qa": {"geolocation_flag": "Best", "obstruction_status": "unknown"},
}


def candidate(key=KEY, suffix="0713_01", start="2025-04-25T01:46:29.573Z", version="002"):
    urn = f"ECOv002_L2T_LSTE_{key}_{suffix}"
    return {
        "meta": {"collection-concept-id": COLLECTION, "concept-id": "G1-LPCLOUD", "revision-id": 1},
        "umm": {
            "GranuleUR": urn, "CollectionReference": {"ShortName": "ECO_L2T_LSTE", "Version": version},
            "TemporalExtent": {"RangeDateTime": {"BeginningDateTime": start}},
            "DataGranule": {
                "Identifiers": [{"Identifier": urn, "IdentifierType": "ProducerGranuleId"}],
                "ProductionDateTime": "2025-04-26T10:06:26.852Z",
            },
            "RelatedUrls": [
                {"URL": f"https://data.lpdaac.earthdatacloud.nasa.gov/{urn}.json"},
                {"URL": f"https://data.lpdaac.earthdatacloud.nasa.gov/{urn}_LST.tif"},
            ],
        },
    }


class MetadataTests(unittest.TestCase):
    def test_match_uses_exact_identity_and_preserves_unknowns(self):
        self.assertEqual(observation_key(ROW), KEY)
        grouped = group_candidates([candidate(), candidate(key=KEY.replace("35TMK", "35TML"))])
        result = summarize_match(ROW, grouped[KEY])
        self.assertEqual(result["match_status"], "matched")
        self.assertEqual(result["nasa_list_geolocation_qa"], "Best")
        self.assertEqual(result["gee_product_revision_link"], "unverified")
        granule = result["cmr_granule"]
        self.assertEqual(granule["production_timestamp_utc"], "2025-04-26T10:06:26.852Z")
        self.assertIsNone(granule["GeolocationAccuracyQA"])
        self.assertIsNone(granule["FieldOfViewObstruction"])
        self.assertEqual(list(granule["metadata_sidecars"]), ["product_json"])

    def test_multiple_suffixes_are_ambiguous(self):
        grouped = group_candidates([candidate(), candidate(suffix="0713_02")])
        result = summarize_match(ROW, grouped[KEY])
        self.assertEqual(result["match_status"], "ambiguous")
        self.assertEqual(len(result["candidate_granule_urs"]), 2)
        self.assertIsNone(result["cmr_granule"])

    def test_missing_and_inconsistent_identity(self):
        self.assertEqual(summarize_match(ROW, [])["match_status"], "missing")
        for item in (candidate(start="2025-04-25T01:46:30Z"), candidate(version="003")):
            self.assertEqual(summarize_match(ROW, group_candidates([item])[KEY])["match_status"],
                             "inconsistent_metadata")
        with self.assertRaisesRegex(ValueError, "producer granule"):
            group_candidates([{"umm": {"GranuleUR": "unexpected"}}])

    def test_partial_query_response_is_rejected(self):
        response = io.BytesIO(json.dumps({"hits": 2, "items": [candidate()]}).encode())
        with patch("processing.ecostress.verify_metadata.urlopen", return_value=response) as request:
            with self.assertRaisesRegex(ValueError, "Incomplete CMR response"):
                search([KEY])
        url = request.call_args.args[0].full_url
        self.assertIn(f"collection_concept_id={COLLECTION}", url)
        self.assertIn(f"ECOv002_L2T_LSTE_{KEY}_%2A", url)


if __name__ == "__main__":
    unittest.main()
