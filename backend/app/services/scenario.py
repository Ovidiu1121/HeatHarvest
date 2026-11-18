from math import isfinite

from app.models.scenario import ScenarioRequest, ScenarioResult


def simulate_energy_scenario(scenario: ScenarioRequest) -> ScenarioResult:
    power = scenario.thermal_power_mw
    hours = scenario.hours_per_year
    fraction = scenario.delivered_fraction
    # Group the factors to avoid premature overflow or underflow in the first product.
    if hours < 1:
        delivered_energy = (power * hours) * fraction
    else:
        delivered_energy = power * (hours * fraction)
    if not isfinite(delivered_energy):
        raise OverflowError("Estimated delivered energy exceeds the supported numeric range")

    gross_value = None
    if scenario.price_eur_per_mwh is not None:
        gross_value = delivered_energy * scenario.price_eur_per_mwh
        if not isfinite(gross_value):
            raise OverflowError("Indicative gross energy value exceeds the supported numeric range")

    return ScenarioResult(
        **scenario.model_dump(),
        estimated_delivered_mwh_year=delivered_energy,
        indicative_gross_energy_value_eur_year=gross_value,
        assumptions_only=True,
    )
