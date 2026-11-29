import unittest
from types import SimpleNamespace

from processing.rh32_validation import CONTROL, TEST, assess_observation, build_study, geography, temporal_analysis


def observation(fid, day, scene, anomaly, usable=True):
    return {
        "facility_id": fid, "date": day, "scene_id": scene, "season": "winter",
        "rh10_usable": usable, "anomaly_p99_c": anomaly, "anomalous": False,
    }


class ValidationTests(unittest.TestCase):
    def test_geographic_ties_null_and_unrounded_scores(self):
        scores = [90.005, 90.004, 90.004, 0.0, None]
        facilities = [SimpleNamespace(facility_id=str(i), name=str(i), coordinates=i) for i in range(5)]

        def match(i, inventory):
            return SimpleNamespace(
                nearby_consumers=[], inventory_status="incomplete",
                ranking=SimpleNamespace(opportunity_score=scores[i], confidence_score=None, reasons=[]),
            )

        rows = geography(facilities, None, match)
        self.assertEqual([r["geographic_rank"] for r in rows], [1, 2, 2, 4, None])
        self.assertEqual([r["opportunity_score"] for r in rows], scores)

    def test_operational_window_boundaries_and_quality_reasons(self):
        dates = [
            (CONTROL, "2023-04-23", True), (CONTROL, "2023-04-24", False),
            (CONTROL, "2023-07-31", False), (CONTROL, "2023-08-01", True),
            (CONTROL, "2025-05-29", False), (TEST, "2025-05-29", True),
            (TEST, "2025-10-16", False), (TEST, "2025-10-17", False),
            (TEST, "2025-11-30", False), (TEST, "2025-12-01", True),
            (CONTROL, "2026-09-30", True), (CONTROL, "2026-10-01", False),
            (TEST, "2026-11-13", False),
        ]
        for fid, day, expected in dates:
            with self.subTest(fid=fid, day=day):
                row = assess_observation(observation(fid, day, "s", 0))
                self.assertEqual(row["included"], expected)
                self.assertEqual(bool(row["exclusion_reasons"]), not expected)
        row = assess_observation(observation(TEST, "2025-11-30", "s", None, usable=False))
        self.assertEqual(set(row["exclusion_reasons"].split(";")), {
            "petrotel_documented_overhaul", "rh10_not_usable", "missing_rh10_p99_contrast",
        })

    def test_same_date_different_scenes_are_not_paired(self):
        audit = [
            assess_observation(observation(fid, "2025-12-08", scene, value))
            for fid, scene, value in [(TEST, "a", 0), (CONTROL, "b", -1)]
        ]
        result = temporal_analysis(audit)["winter"]
        self.assertIsNone(result["descriptive_net_change_c"])
        self.assertEqual(result["same_scene_sensitivity"]["status"], "insufficient_distinct_dates")
        self.assertEqual(result["same_scene_sensitivity"]["after"]["scene_pairs"], [])

    def test_same_scene_sensitivity_weights_dates_equally(self):
        pairs = [
            ("2024-01-01", "a", 2), ("2024-01-01", "b", 4), ("2024-01-02", "c", 1),
            ("2025-12-08", "d", -1), ("2026-01-05", "e", -3),
        ]
        audit = [assess_observation(observation(fid, day, scene, value if fid == TEST else 0))
                 for day, scene, value in pairs for fid in (TEST, CONTROL)]
        result = temporal_analysis(audit)["winter"]["same_scene_sensitivity"]
        self.assertEqual(result["before"]["distinct_dates"], 2)
        self.assertEqual(result["before"]["mean_daily_test_minus_control_c"], 2)
        self.assertEqual(result["descriptive_net_change_c"], -4)

    def test_canonical_study_reproduction(self):
        study, audit = build_study()
        from app.main import get_facilities

        live = {row.facility_id: row for row in get_facilities()["facilities"]}
        for row in study["geographic_baseline"]:
            expected = live[row["facility_id"]]
            self.assertEqual(row["opportunity_score"], expected.ranking.opportunity_score)
            self.assertEqual(row["confidence_score"], expected.ranking.confidence_score)
            self.assertEqual(row["inventory_status"], expected.consumer_inventory_status)
            self.assertEqual(row["nearest_consumer"]["distance_km"], expected.nearby_consumers[0].distance_km)
        self.assertEqual([row["facility_id"] for row in study["geographic_baseline"]],
                         ["plo_005", "plo_004", "plo_003", "plo_002", "plo_001"])
        self.assertEqual(len(audit), 304)
        self.assertEqual([row["published_rh10"]["valid_observations"] for row in study["landsat_evidence"]],
                         [147, 142, 137, 102, 150])
        winter = study["temporal_case_study"]["seasons"]["winter"]
        self.assertAlmostEqual(winter["descriptive_net_change_c"], -2.0262222222)
        self.assertAlmostEqual(winter["same_scene_sensitivity"]["descriptive_net_change_c"], -2.3227777778)
        aligned_winter = winter["same_scene_common_month_sensitivity"]
        self.assertEqual(aligned_winter["common_calendar_months"], ["01", "12"])
        self.assertEqual((aligned_winter["before_dates"], aligned_winter["after_dates"]), (6, 2))
        self.assertAlmostEqual(aligned_winter["descriptive_net_change_c"], -2.4983333333)


if __name__ == "__main__":
    unittest.main()
