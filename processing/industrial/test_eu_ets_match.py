import unittest

from .eu_ets_match import build_outputs, classify_value, find_candidates, normalize

# Fictional registry rows, shaped like the Commission files, used only to test the workflow.
FACILITIES = [
    {"facility_id": "plo_001", "name": "Fixture refinery"},
    {"facility_id": "plo_002", "name": "Fixture power plant"},
]
INSTALLATIONS = [
    {"ets_installation_id": "1", "installation_name": "FIXTURE PETROBRAZI", "name_in_emissions_file": "Petrobrazi",
     "account_holder": "Fixture Operator SA", "activity_type": "Combustion of fuels", "permit_id": "A",
     "permit_status": "ACTIVE", "contact_city": "Ploiesti"},
    {"ets_installation_id": "2", "installation_name": "Centrala Brazi", "name_in_emissions_file": "C.C.C.C. Brazi",
     "account_holder": "Fixture Operator SA", "activity_type": "Combustion of fuels", "permit_id": "B",
     "permit_status": "ACTIVE", "contact_city": "Ploiesti"},
]
EMISSIONS = {"1": {2023: 100, 2024: "n/a", 2025: "Excluded"}, "2": {2025: 50}}
TERMS = {"plo_001": ["petrobrazi"], "plo_002": ["brazi"]}


class EuEtsMatchTest(unittest.TestCase):
    def test_normalize_strips_diacritics_and_punctuation(self):
        self.assertEqual(normalize("Ploiești  C.C.C.C.-Brazi"), "ploiesti c c c c brazi")

    def test_published_markers_stay_empty_and_are_never_estimated(self):
        self.assertEqual(classify_value(1008318), ("1008318", "available"))
        self.assertEqual(classify_value(0), ("0", "available"))
        self.assertEqual(classify_value("n/a"), ("", "not_reported"))
        self.assertEqual(classify_value("Excluded"), ("", "excluded"))
        self.assertEqual(classify_value(None), ("", "not_reported"))
        with self.assertRaises(ValueError):
            classify_value("about 5000")

    def test_broad_search_lists_every_hit_for_review(self):
        found = find_candidates(INSTALLATIONS, TERMS)
        self.assertEqual([(c["facility_id"], c["ets_installation_id"]) for c in found],
                         [("plo_001", "1"), ("plo_002", "1"), ("plo_002", "2")])

    def test_only_reviewed_matches_are_extracted_with_units_year_and_source(self):
        reviews = [
            {"facility_id": "plo_001", "ets_installation_id": "1", "match_status": "confirmed", "note": ""},
            {"facility_id": "plo_002", "ets_installation_id": "1", "match_status": "rejected", "note": ""},
            {"facility_id": "plo_002", "ets_installation_id": "2", "match_status": "probable", "note": "check site"},
        ]
        candidates, rows = build_outputs(FACILITIES, INSTALLATIONS, EMISSIONS, reviews, "2026", TERMS)
        self.assertEqual([c["decision"] for c in candidates], ["confirmed", "rejected", "probable"])
        self.assertTrue(all(r["unit"] == "t_CO2e" and r["source_url"].startswith("https://") for r in rows))
        by_year = {(r["facility_id"], r["reference_year"]): r for r in rows}
        self.assertEqual(by_year[("plo_001", "2023")]["value"], "100")
        self.assertEqual((by_year[("plo_001", "2024")]["value"], by_year[("plo_001", "2024")]["data_status"]),
                         ("", "not_reported"))
        self.assertEqual(by_year[("plo_001", "2025")]["data_status"], "excluded")
        self.assertEqual(by_year[("plo_002", "2025")]["match_status"], "probable")
        self.assertNotIn("1", {r["ets_installation_id"] for r in rows if r["facility_id"] == "plo_002"})
        self.assertIn("not recoverable waste heat", rows[0]["limitations"])

    def test_every_facility_needs_a_decision(self):
        with self.assertRaisesRegex(ValueError, "plo_002"):
            build_outputs(FACILITIES, INSTALLATIONS, EMISSIONS,
                          [{"facility_id": "plo_001", "ets_installation_id": "1", "match_status": "confirmed"}], "2026", TERMS)
        no_match = [{"facility_id": "plo_001", "ets_installation_id": "1", "match_status": "confirmed"},
                    {"facility_id": "plo_002", "ets_installation_id": "", "match_status": "no_match"}]
        _, rows = build_outputs(FACILITIES, INSTALLATIONS, EMISSIONS, no_match, "2026", TERMS)
        self.assertEqual({r["facility_id"] for r in rows}, {"plo_001"})

    def test_unknown_status_is_rejected(self):
        with self.assertRaises(ValueError):
            build_outputs(FACILITIES, INSTALLATIONS, EMISSIONS,
                          [{"facility_id": "plo_001", "ets_installation_id": "1", "match_status": "maybe"}], "2026", TERMS)


if __name__ == "__main__":
    unittest.main()
