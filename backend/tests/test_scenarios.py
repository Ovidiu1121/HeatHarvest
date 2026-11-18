import json
import unittest

from fastapi.testclient import TestClient
from pydantic import ValidationError

from app.main import app
from app.models.scenario import ScenarioRequest, ScenarioResult
from app.services.scenario import simulate_energy_scenario


ASSUMPTIONS = {"thermal_power_mw": 2.5, "hours_per_year": 4000, "delivered_fraction": 0.8}


class ScenarioTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_calculates_delivered_energy_and_gross_value(self):
        inputs = {**ASSUMPTIONS, "price_eur_per_mwh": 50}
        response = self.client.post("/scenarios", json=inputs)

        self.assertEqual(response.status_code, 200)
        self.assertEqual(response.json(), {
            **inputs,
            "estimated_delivered_mwh_year": 8000,
            "indicative_gross_energy_value_eur_year": 400000,
            "assumptions_only": True,
        })
        self.assertIs(response.json()["assumptions_only"], True)

    def test_optional_price_distinguishes_absent_and_zero(self):
        for price_fields, expected in [
            ({}, None),
            ({"price_eur_per_mwh": None}, None),
            ({"price_eur_per_mwh": 0}, 0),
        ]:
            with self.subTest(price_fields=price_fields):
                response = self.client.post("/scenarios", json={**ASSUMPTIONS, **price_fields})
                self.assertEqual(response.status_code, 200)
                self.assertEqual(response.json()["estimated_delivered_mwh_year"], 8000)
                self.assertEqual(response.json()["indicative_gross_energy_value_eur_year"], expected)

    def test_calculation_at_boundaries(self):
        cases = [
            ({"thermal_power_mw": 0}, 0),
            ({"hours_per_year": 0}, 0),
            ({"delivered_fraction": 0}, 0),
            ({"hours_per_year": 8760, "delivered_fraction": 1}, 21900),
            ({"hours_per_year": 0.5, "delivered_fraction": 1}, 1.25),
            ({"thermal_power_mw": 1e308, "delivered_fraction": 0}, 0),
        ]
        for overrides, expected in cases:
            with self.subTest(overrides=overrides):
                request = ScenarioRequest(**{**ASSUMPTIONS, "price_eur_per_mwh": 50, **overrides})
                result = simulate_energy_scenario(request)
                self.assertEqual(result.estimated_delivered_mwh_year, expected)
                self.assertEqual(result.indicative_gross_energy_value_eur_year, expected * 50)

    def test_rejects_values_outside_bounds(self):
        for field, value in [
            ("thermal_power_mw", -1),
            ("hours_per_year", -1),
            ("hours_per_year", 8760.1),
            ("delivered_fraction", -0.1),
            ("delivered_fraction", 1.01),
            ("price_eur_per_mwh", -1),
            ("thermal_power_mw", True),
            ("price_eur_per_mwh", "50"),
            ("price_eur_per_mwh", "NaN"),
            ("satellite_temperature_c", 50),
        ]:
            with self.subTest(field=field, value=value):
                response = self.client.post("/scenarios", json={**ASSUMPTIONS, field: value})
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["detail"][0]["loc"], ["body", field])

    def test_required_assumptions(self):
        for field in ASSUMPTIONS:
            with self.subTest(field=field):
                incomplete = {key: value for key, value in ASSUMPTIONS.items() if key != field}
                response = self.client.post("/scenarios", json=incomplete)
                self.assertEqual(response.status_code, 422)
                self.assertEqual(response.json()["detail"][0]["loc"], ["body", field])

    def test_rejects_nonfinite_numbers_with_json_validation_errors(self):
        for field in (*ASSUMPTIONS, "price_eur_per_mwh"):
            for token in ("NaN", "Infinity", "-Infinity", "1e400"):
                with self.subTest(field=field, token=token):
                    body = json.dumps({**ASSUMPTIONS, field: "TOKEN"}).replace('"TOKEN"', token)
                    response = self.client.post(
                        "/scenarios", content=body, headers={"Content-Type": "application/json"}
                    )
                    self.assertEqual(response.status_code, 422)
                    self.assertEqual(response.json()["detail"][0]["loc"], ["body", field])

    def test_rejects_results_outside_numeric_range(self):
        for overrides in ({"thermal_power_mw": 1e308}, {"price_eur_per_mwh": 1e308}):
            with self.subTest(overrides=overrides):
                response = self.client.post("/scenarios", json={**ASSUMPTIONS, **overrides})
                self.assertEqual(response.status_code, 422)
                self.assertIn("numeric range", response.json()["detail"][0]["msg"])

    def test_result_requires_assumptions_marker_to_be_true(self):
        with self.assertRaises(ValidationError):
            ScenarioResult(**ASSUMPTIONS, estimated_delivered_mwh_year=8000, assumptions_only=False)


class ExistingEndpointTests(unittest.TestCase):
    def setUp(self):
        self.client = self.enterContext(TestClient(app))

    def test_root_and_health(self):
        self.assertEqual(self.client.get("/").json(), {"message": "Welcome to HeatHarvest API"})
        self.assertEqual(self.client.get("/health").json(), {"status": "ok"})

    def test_facility_and_thermal_routes(self):
        response = self.client.get("/facilities")
        self.assertEqual(response.status_code, 200)
        facilities = response.json()["facilities"]
        facility = next(
            item for item in facilities if item["satellite_analysis"]["valid_observations"] > 0
        )
        url = f"/facilities/{facility['facility_id']}"
        self.assertEqual(self.client.get(url).json(), facility)
        self.assertEqual(self.client.get(f"{url}/thermal").json(), facility["satellite_analysis"])

        response = self.client.get(f"{url}/thermal/observations")
        self.assertEqual(response.status_code, 200)
        observations = response.json()
        self.assertEqual(observations["facility_id"], facility["facility_id"])
        self.assertEqual(observations["count"], facility["satellite_analysis"]["valid_observations"])
        self.assertEqual(len(observations["observations"]), observations["count"])
        self.assertEqual(self.client.get("/facilities/does-not-exist").status_code, 404)
