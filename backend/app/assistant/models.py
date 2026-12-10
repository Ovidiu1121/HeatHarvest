"""Request and response models for /assistant. Sizes are capped so requests stay small and cheap."""

from typing import Annotated, Literal

from pydantic import BaseModel, ConfigDict, Field, StringConstraints

from app.models.scenario import ScenarioRequest

# Same shape the frontend accepts in shareable links (urlState.ts).
Identifier = Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9_-]{1,64}$")]
MetricId = Literal[
    "mean_p99_lst_contrast",
    "p99_lst_contrast_frequency",
    "valid_observations",
    "data_confidence",
    "analysis_period",
    "opportunity_score",
    "confidence_score",
    "median_of_scene_median_lst_contrasts",
    "reported_energy",
    "estimated_delivered_mwh_year",
    "indicative_gross_energy_value_eur_year",
    "chart_point",
]
SourceComponent = Literal["text", "thermal-card", "evidence-card", "comparison-row", "chart-point", "scenario", "site", "consumer"]

MAX_MESSAGE = 2000
MAX_SELECTION = 1000
MAX_HISTORY_TURNS = 6
MAX_HISTORY_CHARS = 6000


class Strict(BaseModel):
    model_config = ConfigDict(extra="forbid", allow_inf_nan=False)


class HistoryTurn(Strict):
    role: Literal["user", "assistant"]
    content: Annotated[str, StringConstraints(min_length=1, max_length=MAX_MESSAGE)]


class Selection(Strict):
    text: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_SELECTION)]
    metric_id: MetricId | None = None
    facility_id: Identifier | None = None
    source_id: Literal["landsat", "ecostress", "reported"] | None = None
    unit: Annotated[str, StringConstraints(max_length=16)] | None = None
    source_component: SourceComponent = "text"


class MapFilters(Strict):
    layer: Literal["sites", "consumers", "both"] | None = None
    consumer_radius_km: float | None = Field(default=None, gt=0, le=50)
    site_radius_km: float | None = Field(default=None, gt=0, le=50)


class AssistantContext(Strict):
    page: Literal["explore", "analysis", "compare"]
    facility_id: Identifier | None = None
    consumer_id: Identifier | None = None
    site_id: Identifier | None = None
    metric_id: MetricId | None = None
    point: tuple[Annotated[float, Field(ge=-90, le=90)], Annotated[float, Field(ge=-180, le=180)]] | None = None
    filters: MapFilters | None = None
    compare_ids: list[Identifier] = Field(default_factory=list, max_length=5)
    scenario_inputs: ScenarioRequest | None = None
    selection: Selection | None = None


class AssistantRequest(Strict):
    request_id: Annotated[str, StringConstraints(pattern=r"^[A-Za-z0-9-]{8,64}$")]
    message: Annotated[str, StringConstraints(strip_whitespace=True, min_length=1, max_length=MAX_MESSAGE)]
    history: list[HistoryTurn] = Field(default_factory=list, max_length=MAX_HISTORY_TURNS)
    context: AssistantContext
    language_hint: Literal["ro", "en"] | None = None


class Citation(BaseModel):
    id: str
    title: str
    url: str | None = None


class AssistantResponse(BaseModel):
    request_id: str
    status: Literal["ok", "fallback", "refused"]
    answer: str
    citations: list[Citation]
    facts_used: list[str]
    context_echo: str


class AssistantStatus(BaseModel):
    enabled: bool
    reason: Literal["disabled", "not_configured"] | None
