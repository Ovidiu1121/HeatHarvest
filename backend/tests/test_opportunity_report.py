import re
import unittest
from io import BytesIO
from math import degrees
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from pypdf import PdfReader

from app.main import _load_facilities, app
from app.models.facility import Coordinates, Facility, SatelliteAnalysis
from app.services.ranking import ConsumerInventory


REPORT_PATH = "/facilities/{facility_id}/opportunity-report"
SCENARIO = {"thermal_power_mw": 2.5, "hours_per_year": 4000,
            "delivered_fraction": 0.8, "price_eur_per_mwh": 50}


class OpportunityReportTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_lists_the_report_audit_firms_for_the_interface(self):
        response = self.client.get("/energy-audit-firms")
        self.assertEqual(response.status_code, 200)
        body = response.json()
        self.assertRegex(body["checked"], r"^\d{4}-\d{2}-\d{2}$")
        self.assertEqual([firm["name"] for firm in body["firms"]], ["TÜV SÜD România", "TESROM (Total Energy Solutions SRL)"])
        self.assertTrue(all(firm["url"].startswith("https://") and firm["service"] for firm in body["firms"]))

    def _read_report(self, facility_id, body):
        response = self.client.post(REPORT_PATH.format(facility_id=facility_id), json=body)
        self.assertEqual(response.status_code, 200, response.text[:200])
        self.assertEqual(response.headers["content-type"], "application/pdf")
        self.assertEqual(response.headers["content-disposition"],
                         f'attachment; filename="heatharvest-{facility_id}-opportunity-report.pdf"')
        self.assertTrue(response.content.startswith(b"%PDF-"))
        document = PdfReader(BytesIO(response.content))
        pages = [page.extract_text() for page in document.pages]
        for index, page in enumerate(document.pages, start=1):
            self.assertAlmostEqual(float(page.mediabox.width), 595.28, places=1)
            self.assertAlmostEqual(float(page.mediabox.height), 841.89, places=1)
            self.assertIn(f"Page {index}", pages[index - 1])
        return document, " ".join("\n".join(pages).split())

    def test_pilot_report_includes_published_evidence_and_sources(self):
        document, text = self._read_report("plo_001", {})
        self.assertIn("HeatHarvest", text)
        self.assertIn("Preliminary Opportunity Assessment", text)
        self.assertIn("Petrobrazi Refinery", text)
        self.assertRegex(text, r"Generated \d{4}-\d{2}-\d{2} \(UTC\)")
        self.assertIn("Usable observations published 147", text)
        self.assertIn("Satellite scientific confidence low", text)
        self.assertIn("CET Brazi (Termo Ploiesti) was excluded from the reference area.", text)
        self.assertIn("Winter averaged +1.29 °C (11 observations, 73% met the threshold).", text)
        self.assertIn("Scientific confidence was rated low based on 147 usable observations.", text)
        self.assertIn("The seasonal mean anomaly reached at least 0.5 °C in only one season (winter).", text)
        self.assertIn("The mean USGS surface temperature uncertainty across usable observations was 3.50 K per pixel.", text)
        self.assertNotIn("['plo_003']", text)
        self.assertNotIn("data_confidence", text)
        self.assertIn("Landsat measures surface temperature", text)
        self.assertIn("No scenario assumptions supplied", text)
        self.assertIn("RH-11 consumer inventory is incomplete", text)
        appendix = next(i for i, page in enumerate(document.pages)
                        if "Published Landsat observations" in page.extract_text())
        self.assertGreaterEqual(appendix, 2)
        self.assertLessEqual(appendix, 5)
        consumer_appendix = next(i for i, page in enumerate(document.pages)
                                 if "Appendix · Potential heat consumers" in page.extract_text())
        for page in document.pages[appendix:consumer_appendix]:
            self.assertIn("P99 anomaly", page.extract_text())
        published = self.client.get("/facilities/plo_001/thermal/observations").json()
        appendix_text = "\n".join(page.extract_text() for page in document.pages[appendix:consumer_appendix])
        self.assertEqual(re.findall(r"\b\d{4}-\d{2}-\d{2}\b", appendix_text),
                         [row["date"] for row in published["observations"]])
        annotations = [ref.get_object() for page in document.pages for ref in page.get("/Annots", [])]
        public_urls = [entry["/A"]["/URI"] for entry in annotations if "/URI" in entry.get("/A", {})]
        self.assertIn("https://www.omvpetrom.com/en/our-business/refining-and-marketing/petrobrazi-refinery", public_urls)
        self.assertIn(published["metadata"]["aoi"]["perimeter_source"], public_urls)
        self.assertIn("Facility location (visually checked perimeter, © OpenStreetMap contributors)", text)
        self.assertIn("Coordinate point (original source)", text)
        self.assertIn("The pilot team visually checked the coordinate point on 2026-11-17.", text)
        self.assertLess(public_urls.index(published["metadata"]["aoi"]["perimeter_source"]),
                        public_urls.index("https://en.wikipedia.org/wiki/Petrobrazi_Refinery"))
        matches = self.client.get("/facilities/plo_001").json()["nearby_consumers"]
        self.assertIn(f"{len(matches)} potential consumers were identified within 10 km.", text)
        consumer_text = " ".join("\n".join(page.extract_text() for page in document.pages[consumer_appendix:]).split())
        self.assertIn("Public-source verified site", consumer_text)
        self.assertIn("OSM-tagged candidate", consumer_text)
        for match in matches:
            self.assertIn(match["name"], consumer_text)
            self.assertIn(match["source_url"], public_urls)

    def test_report_points_to_an_on_site_energy_audit(self):
        from app.services.opportunity_report import AUDIT_FIRMS

        document, text = self._read_report("plo_001", {})
        self.assertIn("6. Next step: on-site energy audit", text)
        self.assertIn("Law 121/2014", text)
        self.assertIn("not HeatHarvest partners", text)
        self.assertLess(text.index("6. Next step: on-site energy audit"),
                        text.index("Appendix · Published Landsat observations"))
        annotations = [ref.get_object() for page in document.pages for ref in page.get("/Annots", [])]
        public_urls = [entry["/A"]["/URI"] for entry in annotations if "/URI" in entry.get("/A", {})]
        for name, _, url in AUDIT_FIRMS:
            self.assertIn(name, text)
            self.assertIn(url, public_urls)

    def test_unpublished_observations_are_labeled_unavailable(self):
        # All pilot facilities are published since RH-41; simulate an unpublished one.
        facilities = [
            facility.model_copy(update={"satellite_analysis": SatelliteAnalysis()})
            if facility.facility_id == "plo_002" else facility
            for facility in _load_facilities()
        ]
        with patch("app.main._load_facilities", return_value=facilities):
            _, text = self._read_report("plo_002", {})
        self.assertIn("Published Landsat observations are unavailable", text)
        self.assertIn("Consumer inventory coverage Incomplete", text)
        self.assertIn("Inventory confidence score Unavailable", text)
        self.assertIn("Reported electricity 5,010,000 MWh/year", text)
        self.assertIn("Industrial reporting year 2022", text)
        self.assertNotIn("Appendix · Published Landsat observations", text)

    def test_missing_observation_artifact_preserves_summary_with_warning(self):
        with (
            patch("app.main._published_thermal_observations", side_effect=HTTPException(500)),
            self.assertLogs("app.main", level="WARNING"),
        ):
            _, text = self._read_report("plo_001", {})
        self.assertIn("Individual published observations are unavailable for export", text)
        self.assertIn("Usable observations published 147", text)
        self.assertNotIn("Appendix · Published Landsat observations", text)

    def test_unicode_matches_sources_and_explicit_zero_ranking(self):
        facility = Facility(facility_id="fixture-report", name="Stație fictivă Șură Țăndărei",
                            coordinates=Coordinates(latitude=0, longitude=0))
        inventory = ConsumerInventory(status="complete", coverage_source="Fictional coverage audit", consumers=[{
            "consumer_id": "fixture-consumer", "name": "Școală fictivă", "category": "Education",
            "coordinates": {"latitude": 0, "longitude": degrees(10 / 6371.0088)},
            "source_name": "Sursă fictivă", "source_url": "https://example.invalid/consumer",
        }])
        with (patch("app.main._load_facilities", return_value=[facility]),
              patch("app.main.get_consumer_inventory", return_value=inventory)):
            _, text = self._read_report("fixture-report", {})
        self.assertIn(facility.name, text)
        self.assertIn("Școală fictivă", text)
        self.assertIn("Sursă fictivă", text)
        self.assertIn("Consumer inventory coverage Complete", text)
        self.assertIn("Preliminary opportunity score 0 / 100", text)
        self.assertIn("Nearest identified consumer: fixture-consumer (10 km)", text)

    def test_long_source_links_wrap_and_scenario_assumptions_keep_precision(self):
        source_url = "https://example.invalid/" + "long-path-" * 28
        scenario = {**SCENARIO, "delivered_fraction": 0.123456789012}
        with patch("app.services.opportunity_report._facility_sources", return_value={"source_url": source_url}):
            pdf, text = self._read_report("plo_004", {"scenario": scenario})
        self.assertIn("Delivered fraction 0.123456789012", text)
        links = [ref.get_object()["/A"]["/URI"] for page in pdf.pages for ref in page.get("/Annots", [])]
        self.assertIn(source_url, links)

    def test_scenario_matches_rh16_and_requires_price_for_gross_value(self):
        for assumptions in (SCENARIO, {**SCENARIO, "price_eur_per_mwh": None},
                            {**SCENARIO, "thermal_power_mw": 0, "price_eur_per_mwh": 0}):
            with self.subTest(assumptions=assumptions):
                scenario = self.client.post("/scenarios", json=assumptions).json()
                _, text = self._read_report("plo_004", {"scenario": assumptions})
                self.assertIn("Assumption-based estimate", text)
                self.assertIn(f"Estimated delivered energy {scenario['estimated_delivered_mwh_year']:,.8g} MWh/year", text)
                gross = scenario["indicative_gross_energy_value_eur_year"]
                if gross is None:
                    self.assertNotIn("Indicative gross energy value", text)
                else:
                    self.assertIn(f"Indicative gross energy value {gross:,.8g} EUR/year", text)

    def test_petrobrazi_report_keeps_explicit_zero_price_and_nonzero_energy(self):
        _, text = self._read_report("plo_001", {"scenario": {**SCENARIO, "price_eur_per_mwh": 0}})
        for row in (
            "Assumed thermal power 2.5 MW", "Operating hours 4,000 h/year", "Delivered fraction 0.8",
            "Estimated delivered energy 8,000 MWh/year", "User-supplied energy price 0 EUR/MWh",
            "Indicative gross energy value 0 EUR/year",
        ):
            self.assertIn(row, text)

    def test_http_errors_return_json_without_a_download(self):
        path = REPORT_PATH.format(facility_id="plo_001")
        cases = [
            self.client.post(REPORT_PATH.format(facility_id="missing"), json={}),
            self.client.post(path, json={"scenario": {}}),
            self.client.post(path, json={"scenario": {**SCENARIO, "hours_per_year": 8761}}),
            self.client.post(path, json={"scenario": {**SCENARIO, "thermal_power_mw": 1e308}}),
            self.client.post(path, json={"price_eur_per_mwh": 20}),
            self.client.post(path, content='{"scenario":{"thermal_power_mw":NaN}}',
                             headers={"Content-Type": "application/json"}),
        ]
        for response, code in zip(cases, (404, 422, 422, 422, 422, 422), strict=True):
            self.assertEqual(response.status_code, code)
            self.assertIn("detail", response.json())
            self.assertNotIn("content-disposition", response.headers)
