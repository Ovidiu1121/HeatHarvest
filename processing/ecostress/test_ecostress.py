import csv
import datetime as dt
import json
import re
import tempfile
import unittest
from pathlib import Path

from .prepare_gee import build_script, pilot_geometry
from .process import ROOT, TIERS, draft_output, input_file, normalize, process, solar_metadata, summarize
from .quality import image_identity, match_nasa, solar_class, utc

RESEARCH = ROOT / "data/research/rh27_ecostress"
NASA_DIR = Path("C:/Rospin")
OBSTRUCTIONS = NASA_DIR / "obst_all_sort.txt"
GEOLOCATIONS = NASA_DIR / "qa_20250423-present.txt"


def example():
    return {
        "facility_id": "plo_001", "image_id": "2024_06_21_100000_12345_001_35TMK",
        "datetime_utc": "2024-06-21 10:00:00",
        "aoi_total": "10", "aoi_relaxed_3k": "5", "aoi_lst_c_p50": "12",
        "ref_total": "8", "ref_relaxed_3k": "4", "ref_lst_c_p50": "13",
    }


def assess(row, obstruction=(), geolocation=()):
    identity = image_identity(row)
    acquired = identity[3]
    return normalize(row, identity, match_nasa(acquired, obstruction, geolocation),
                     solar_metadata(row, None, acquired), {})


class ScreeningTests(unittest.TestCase):
    def test_half_coverage_and_signed_contrasts(self):
        row = example()
        observation = assess(row)
        self.assertEqual(observation["contrast_deg_c"], -1)
        self.assertEqual(observation["aoi"]["usable_coverage_fraction"], 0.5)
        self.assertTrue(observation["screening"]["list_screened"])
        self.assertFalse(observation["screening"]["favorable_geolocation_conservative"])
        self.assertEqual(observation["nasa_qa"]["obstruction_status"], "unknown")
        self.assertEqual(assess(dict(row, aoi_lst_c_p50="13"))["contrast_deg_c"], 0)
        self.assertFalse(assess(dict(row, ref_relaxed_3k="3"))["screening"]["pixel_screened"])

    def test_missing_counts_values_and_uncertainty(self):
        row = example()
        for changes in ({"aoi_total": "0"}, {"ref_relaxed_3k": ""}, {"aoi_lst_c_p50": "NaN"}):
            with self.subTest(changes=changes):
                result = assess(dict(row, **changes))
                self.assertFalse(result["screening"]["pixel_screened"])
        self.assertIsNone(assess(dict(row, aoi_lst_c_p50=""))["contrast_deg_c"])
        self.assertIsNone(assess(row)["aoi"]["err_used_k"]["mean"])
        self.assertIsNone(assess(dict(row, aoi_cloud_known="0", aoi_cloudy="0"))["aoi"]["cloud_fraction_among_known"])
        with self.assertRaisesRegex(ValueError, "exceeds"):
            assess(dict(row, aoi_relaxed_3k="11"))

    def test_date_windows_only_change_sensitivity_tier(self):
        for date, expected_flag in (("2025-05-15", "instrument_noise_date_sensitivity"),
                                    ("2026-06-10", "lst_error_production_warning_acquisition_proxy")):
            row = dict(example(), datetime_utc=f"{date} 10:00:00",
                       image_id=date.replace("-", "_") + "_100000_12345_001_35TMK")
            out = assess(row)
            self.assertTrue(out["screening"]["list_screened"])
            self.assertFalse(out["screening"]["conservative"])
            self.assertIn(expected_flag, out["exclusion_reasons"])

    def test_list_match_tolerance_missing_flags_duplicates_and_conflicts(self):
        acquired = utc(example()["datetime_utc"])
        second = dt.timedelta(seconds=1)
        mismatch = match_nasa(acquired, [(acquired + 2 * second, "YES", "Best")],
                              [(acquired - second, "Good")])
        self.assertEqual(mismatch["geolocation_flag"], "unknown")
        self.assertTrue(mismatch["obstruction_key_timestamp_mismatch"])
        self.assertTrue(mismatch["geolocation_key_timestamp_mismatch"])
        result = match_nasa(acquired, [(acquired + second, "YES", "Suspect")],
                            [(acquired, None), (acquired, "Good"), (acquired, "Good")])
        self.assertEqual(result["geolocation_match_count"], 3)
        self.assertEqual(result["geolocation_flag"], "conflict")
        self.assertEqual(result["obstruction_status"], "reported")
        self.assertEqual(match_nasa(acquired, [], [(acquired, None)])["geolocation_flag"], "unknown")
        self.assertFalse(assess(example(), geolocation=[(acquired, "Suspect")])["screening"]["list_screened"])
        self.assertTrue(assess(example(), geolocation=[(acquired, "Good")])["screening"]["favorable_geolocation_conservative"])

    def test_solar_cohorts_and_inclusive_boundaries(self):
        self.assertEqual([solar_class(angle) for angle in [0, -0.01, -5.99, -6]],
                         ["day", "twilight", "twilight", "night"])
        actual = [solar_metadata(example(), None, utc(f"2024-06-21T{hour}Z"))["class"]
                  for hour in ("10:00:00", "00:00:00", "02:20:00")]
        self.assertEqual(actual, ["day", "night", "twilight"])
        with self.assertRaisesRegex(ValueError, "inconsistent solar"):
            assess(dict(example(), solar_elevation_deg="-6", solar_class="day"))

    def test_utc_identity_retains_milliseconds_and_rejects_disagreement(self):
        row = dict(example(), timestamp_ms="1718964000123")
        self.assertEqual(image_identity(row)[3].microsecond, 123000)
        with self.assertRaisesRegex(ValueError, "timestamp_ms disagrees"):
            image_identity(dict(row, timestamp_ms="1718964010000"))
        with self.assertRaisesRegex(ValueError, "orbit_id disagrees"):
            image_identity(dict(row, orbit_id="999"))

    def test_multiple_facilities_and_repeated_acquisitions(self):
        first = example()
        second = dict(first, image_id=first["image_id"].replace("35TMK", "35TML"))
        third = dict(first, facility_id="plo_005", aoi_lst_c_p50="13")
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "quality.csv"
            empty_list = Path(temp) / "empty.txt"
            empty_list.touch()
            with path.open("w", newline="") as stream:
                writer = csv.DictWriter(stream, fieldnames=first.keys())
                writer.writeheader()
                writer.writerows([first, second, third])
            output = process([path], ["plo_001", "plo_005"], empty_list, empty_list)
            with self.assertRaisesRegex(ValueError, "duplicate facility/image"):
                process([path, path], ["plo_001"], empty_list, empty_list)
        cohort = summarize(output["plo_001"])["cohorts"]["day"]["conservative"]
        self.assertEqual(cohort["observations"], 2)
        self.assertEqual(cohort["distinct_orbits"], 1)
        self.assertEqual(cohort["distinct_acquisitions"], 1)
        self.assertEqual(cohort["acquisitions_with_multiple_tiles"], 1)
        self.assertEqual(output["plo_005"][0]["contrast_deg_c"], 0)


class EarthEnginePreparationTests(unittest.TestCase):
    def test_pilot_geometry_matches_frozen_geometry(self):
        geometry = pilot_geometry(ROOT / "data/pilot")
        legacy = (ROOT / "processing/ecostress_research/RH27_ECOSTRESS_Quality_Check.js").read_text(encoding="utf-8")
        for old, new in (("AOIS", "aois"), ("PERIMETERS", "perimeters"), ("SAVED_RINGS", "savedRings")):
            expected = json.loads(re.search(rf"^var {old} = (.*);$", legacy, re.MULTILINE)[1])
            self.assertEqual(geometry[new], expected)

    def test_build_script_configures_facilities_and_period(self):
        start, end = dt.date(2026, 1, 1), dt.date(2026, 2, 1)
        script = build_script(start, end, ["plo_003", "plo_005"])
        config = json.loads(script.splitlines()[0].removeprefix("var CONFIG = ").removesuffix(";"))
        self.assertEqual(config["facilityIds"], ["plo_003", "plo_005"])
        self.assertEqual(len(config["perimeters"]), 5)
        self.assertEqual(config["endDate"], "2026-02-01")
        self.assertIn("ref_lst_c_p50", config["selectors"])
        self.assertIn(".filterDate(CONFIG.startDate, CONFIG.endDate)", script)
        self.assertNotIn("var ACQUISITIONS", script)
        with self.assertRaisesRegex(ValueError, "must precede"):
            build_script(end, start, ["plo_001"])
        with self.assertRaisesRegex(ValueError, "separate draft"):
            draft_output(ROOT / "data/pilot/evidence/ecostress")


class ReproducibilityTests(unittest.TestCase):
    @unittest.skipUnless(OBSTRUCTIONS.is_file() and GEOLOCATIONS.is_file(), "Local NASA lists are required")
    def test_petrobrazi_matches_archive(self):
        quality = RESEARCH / "exports/RH27_quality_plo_001.csv"
        classified = RESEARCH / "exports/RH27_ECOSTRESS_Acquisition_Classified.csv"
        hashes = json.loads((RESEARCH / "RH-27-validation.json").read_text())["input_sha256"]
        for path in [quality, classified, OBSTRUCTIONS, GEOLOCATIONS]:
            self.assertEqual(input_file(path, "test")["sha256"], hashes[path.name])
        rows = process([quality], ["plo_001"], OBSTRUCTIONS, GEOLOCATIONS, classified)["plo_001"]
        result = summarize(rows)
        self.assertEqual(result["counts"], dict(zip(("input", *TIERS), [473, 155, 139, 118, 26])))
        self.assertEqual([result["cohorts"][label]["conservative"]["observations"]
                          for label in ("day", "night", "twilight")], [79, 35, 4])
        self.assertEqual(result["cohorts"]["twilight"][TIERS[-1]]["contrast_deg_c"]["median"], None)
        frozen = {}
        with (RESEARCH / "RH-27-observation-inventory.csv").open(newline="") as stream:
            for archived in csv.DictReader(stream):
                if archived["facility_id"] == "plo_001":
                    frozen[archived["image_id"]] = archived
        self.assertSetEqual({row["image_id"] for row in rows}, set(frozen))
        for row in rows:
            prior = frozen[row["image_id"]]
            for tier, field in zip(TIERS, ("pass_pixel", "pass_list", "pass_conservative", "verified_geo_conservative")):
                self.assertEqual(row["screening"][tier], prior[field] == "True", (row["image_id"], tier))
            if prior["delta_median_c"]:
                self.assertAlmostEqual(row["contrast_deg_c"], float(prior["delta_median_c"]), places=10)
            else:
                self.assertIsNone(row["contrast_deg_c"])


if __name__ == "__main__":
    unittest.main()
