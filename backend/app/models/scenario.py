from typing import Literal

from pydantic import BaseModel, ConfigDict, Field


class ScenarioRequest(BaseModel):
    model_config = ConfigDict(strict=True, allow_inf_nan=False, extra="forbid")

    thermal_power_mw: float = Field(ge=0, description="Assumed thermal power in MW")
    hours_per_year: float = Field(ge=0, le=8760, description="Annual operating hours")
    delivered_fraction: float = Field(ge=0, le=1, description="Share of heat delivered")
    price_eur_per_mwh: float | None = Field(
        default=None, ge=0, description="Optional user-supplied energy price in EUR/MWh"
    )


class ScenarioResult(ScenarioRequest):
    estimated_delivered_mwh_year: float = Field(
        ge=0, description="Estimated delivered energy in MWh per year"
    )
    indicative_gross_energy_value_eur_year: float | None = Field(
        default=None, ge=0, description="Indicative gross energy value in EUR per year"
    )
    assumptions_only: Literal[True]
