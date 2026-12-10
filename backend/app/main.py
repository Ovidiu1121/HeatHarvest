
import json
import logging
import os
import re
from pathlib import Path
from typing import Annotated

from fastapi import APIRouter, FastAPI, HTTPException, Query
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import Response
from pydantic import BaseModel, ConfigDict, StringConstraints, TypeAdapter, ValidationError

from app.models.comparison import ComparisonResult
from app.models.consumer_search import CertaintyFilter, ConsumerSearchResult
from app.models.development_site import DevelopmentSiteCollection, DevelopmentSiteError, DevelopmentSiteStatus
from app.models.evidence import EvidenceError, EvidenceResponse
from app.models.facility import Coordinates, Facility, FacilityResponse
from app.models.heat_source import HeatSourceSearchResult
from app.models.scenario import ScenarioRequest
from app.routes.scenarios import ScenarioRoute
from app.routes.scenarios import router as scenarios_router
from app.services.comparison import compare_facilities
from app.services.consumer_filters import search_consumers
from app.services.development_sites import (
    MAX_SITE_RADIUS_KM,
    DevelopmentSiteDataUnavailable,
    DevelopmentSiteRadiusUnavailable,
    search_development_sites,
)
from app.services.evidence import get_facility_evidence
from app.services.heat_sources import find_heat_sources
from app.services.opportunity_report import AUDIT_FIRMS, AUDIT_FIRMS_CHECKED, build_opportunity_report
from app.services.ranking import RADIUS_KM, ConsumerInventory, match_consumers
from app.services.scenario import simulate_energy_scenario


logger = logging.getLogger(__name__)
PILOT_CONSUMERS = Path(__file__).resolve().parents[2] / "data" / "pilot" / "consumers.json"


LOCAL_FRONTEND = "http://localhost:5173"


def allowed_origins(setting: str | None) -> list[str]:
    """The local dev server, plus any hosted frontends listed (comma-separated) in FRONTEND_ORIGINS."""
    extra = [origin.strip().rstrip("/") for origin in (setting or "").split(",")]
    return [LOCAL_FRONTEND, *(origin for origin in extra if origin and origin != LOCAL_FRONTEND)]


app = FastAPI(
    title="HeatHarvest API",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=allowed_origins(os.environ.get("FRONTEND_ORIGINS")),
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
    expose_headers=["Content-Disposition"],
)

app.include_router(scenarios_router)


@app.get("/")
def root():
    return {
        "message": "Welcome to HeatHarvest API"
    }


@app.get("/health")
def health():
    return {
        "status": "ok"
    }



def get_consumer_inventory() -> ConsumerInventory | None:
    """Read the published pilot inventory without asserting complete coverage."""
    try:
        records = TypeAdapter(list[object]).validate_json(PILOT_CONSUMERS.read_text(encoding="utf-8"))
    except FileNotFoundError:
        return None
    except (OSError, UnicodeError, ValidationError) as exc:
        logger.warning("Could not load consumer inventory (%s)", type(exc).__name__)
        return None

    return ConsumerInventory(
        status="incomplete",
        consumers=records,
        coverage_source="RH-11 published pilot inventory (data/pilot/consumers.json)",
    )


def _load_facilities() -> list[Facility]:
    file_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "pilot"
        / "facilities.json"
    )

    try:
        records = json.loads(file_path.read_text(encoding="utf-8"))
        if isinstance(records, list):
            for record in records:
                if isinstance(record, dict):
                    try:
                        record["coordinates"] = Coordinates.model_validate(
                            record.get("coordinates"), strict=True
                        )
                    except ValidationError:
                        record["coordinates"] = Coordinates()
        return TypeAdapter(list[Facility]).validate_python(records)
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as exc:
        logger.warning("Could not load facility data (%s)", type(exc).__name__)
        raise HTTPException(status_code=500, detail="Could not load facility data") from exc


def _find_facility(facility_id: str) -> Facility:
    for facility in _load_facilities():
        if facility.facility_id == facility_id:
            return facility

    raise HTTPException(status_code=404, detail="Facility not found")


def _with_consumer_matching(facility: Facility, inventory: ConsumerInventory | None) -> FacilityResponse:
    result = match_consumers(facility.coordinates, inventory)
    return FacilityResponse(
        **facility.model_dump(exclude={"nearby_consumers", "ranking"}),
        consumer_inventory_status=result.inventory_status,
        nearby_consumers=result.nearby_consumers,
        ranking=result.ranking,
    )


@app.get("/facilities")
def get_facilities() -> dict[str, list[FacilityResponse]]:
    facilities = _load_facilities()
    inventory = get_consumer_inventory()
    return {"facilities": [_with_consumer_matching(facility, inventory) for facility in facilities]}


@app.get("/comparison")
def get_comparison() -> ComparisonResult:
    """RH-46: existing indicators for every facility side by side, with missing values listed per facility."""
    return compare_facilities(_load_facilities(), get_consumer_inventory())


@app.get("/heat-sources")
def get_heat_sources(
    latitude: Annotated[float, Query(ge=-90, le=90, allow_inf_nan=False)],
    longitude: Annotated[float, Query(ge=-180, le=180, allow_inf_nan=False)],
    radius_km: Annotated[float, Query(gt=0, le=RADIUS_KM, allow_inf_nan=False)] = RADIUS_KM,
) -> HeatSourceSearchResult:
    """Industrial facilities near a location (an existing consumer or a candidate site), nearest first."""
    return find_heat_sources(latitude, longitude, _load_facilities(), radius_km)


@app.get("/consumers")
def get_consumers(
    facility_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    radius_km: Annotated[float, Query(gt=0, le=RADIUS_KM, allow_inf_nan=False)] = RADIUS_KM,
    category: Annotated[list[Annotated[str, StringConstraints(min_length=1, max_length=64)]], Query(max_length=50)] = [],
    certainty: Annotated[list[CertaintyFilter], Query(max_length=10)] = [],
) -> ConsumerSearchResult:
    """Potential heat consumers, optionally near one facility, filtered by category and verification.

    Repeat category or certainty to allow several values; leaving one out allows all values.
    radius_km applies only together with facility_id.
    """
    facility = _find_facility(facility_id) if facility_id is not None else None
    return search_consumers(get_consumer_inventory(), facility, radius_km, set(category), set(certainty))


@app.get(
    "/development-sites",
    summary="List potential development sites in the analysed pilot area",
    responses={
        404: {"model": DevelopmentSiteError, "description": "Unknown facility"},
        500: {"model": DevelopmentSiteError, "description": "Facility catalog unavailable"},
        503: {"model": DevelopmentSiteError, "description": "RH-39 screening, coverage, or development site data unavailable"},
    },
)
def get_development_sites(
    facility_id: Annotated[str | None, Query(min_length=1, max_length=100)] = None,
    status: Annotated[list[DevelopmentSiteStatus], Query(max_length=2)] = ["priority"],
    radius_km: Annotated[float | None, Query(gt=0, le=MAX_SITE_RADIUS_KM, allow_inf_nan=False)] = None,
    min_area_ha: Annotated[float | None, Query(ge=0, allow_inf_nan=False)] = None,
    max_area_ha: Annotated[float | None, Query(ge=0, allow_inf_nan=False)] = None,
) -> DevelopmentSiteCollection:
    """Screened RH-39 polygons with final statuses and saved geographic associations."""
    if radius_km is not None and facility_id is None:
        raise RequestValidationError([{"type": "value_error", "loc": ("query", "radius_km"),
                                       "msg": "A search radius requires a facility."}])
    if min_area_ha is not None and max_area_ha is not None and min_area_ha > max_area_ha:
        raise RequestValidationError([{"type": "value_error", "loc": ("query", "max_area_ha"),
                                       "msg": "Maximum area must be at least the minimum area."}])
    if facility_id is not None:
        _find_facility(facility_id)
    try:
        return search_development_sites(
            facility_id=facility_id,
            radius_km=radius_km,
            statuses=set(status),
            min_area_ha=min_area_ha,
            max_area_ha=max_area_ha,
        )
    except DevelopmentSiteDataUnavailable as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DevelopmentSiteRadiusUnavailable as exc:
        raise RequestValidationError([{"type": "value_error", "loc": ("query", "radius_km"), "msg": str(exc)}]) from exc


@app.get("/facilities/{facility_id}")
def get_facility(facility_id: str) -> FacilityResponse:
    return _with_consumer_matching(_find_facility(facility_id), get_consumer_inventory())


@app.get(
    "/facilities/{facility_id}/evidence",
    summary="Read published facility evidence by source",
    responses={
        404: {"model": EvidenceError, "description": "Unknown facility"},
        500: {"model": EvidenceError, "description": "Facility catalog unavailable"},
    },
)
def read_facility_evidence(facility_id: str) -> EvidenceResponse:
    """Return source-specific summaries and the availability of each publication."""
    return get_facility_evidence(_find_facility(facility_id))


@app.get("/facilities/{facility_id}/thermal")
def get_facility_thermal(facility_id: str):
    return _find_facility(facility_id).satellite_analysis


@app.get("/facilities/{facility_id}/thermal/observations")
def get_facility_thermal_observations(facility_id: str):
    return _published_thermal_observations(_find_facility(facility_id))


def _published_thermal_observations(facility: Facility) -> dict:
    analysis = facility.satellite_analysis
    facility_id = facility.facility_id
    if analysis.valid_observations == 0:
        raise HTTPException(
            status_code=404,
            detail="No published thermal observations for this facility"
        )

    file_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "pilot"
        / "landsat"
        / f"{facility_id}_anomalies.json"
    )

    if not file_path.is_file():
        raise HTTPException(
            status_code=404,
            detail="Thermal observations file not found"
        )

    try:
        data = json.loads(file_path.read_text(encoding="utf-8"))
    except (OSError, UnicodeError, json.JSONDecodeError):
        raise HTTPException(
            status_code=500,
            detail="Could not read thermal observations"
        )

    if (
        not isinstance(data, dict)
        or not isinstance(data.get("metadata"), dict)
        or data["metadata"].get("facility_id") != facility_id
        or not isinstance(data.get("observations"), list)
    ):
        raise HTTPException(
            status_code=500,
            detail="Invalid thermal observations format"
        )

    observations = [
        observation
        for observation in data["observations"]
        if isinstance(observation, dict)
        and observation.get("usable") is True
    ]

    if len(observations) != analysis.valid_observations:
        raise HTTPException(
            status_code=500,
            detail="Thermal observations do not match the published summary"
        )

    return {
        "facility_id": facility_id,
        "metadata": data["metadata"],
        "count": len(observations),
        "observations": observations
    }


class AuditFirm(BaseModel):
    name: str
    service: str
    url: str


class AuditFirms(BaseModel):
    checked: str
    firms: list[AuditFirm]


@app.get("/energy-audit-firms")
def get_energy_audit_firms() -> AuditFirms:
    """The example on-site energy audit firms named in the report's next-step section."""
    return AuditFirms(
        checked=AUDIT_FIRMS_CHECKED,
        firms=[AuditFirm(name=name, service=service, url=url) for name, service, url in AUDIT_FIRMS],
    )


class OpportunityReportRequest(BaseModel):
    model_config = ConfigDict(extra="forbid")

    scenario: ScenarioRequest | None = None


report_router = APIRouter(route_class=ScenarioRoute)


@report_router.post(
    "/facilities/{facility_id}/opportunity-report",
    response_class=Response,
    responses={200: {"content": {"application/pdf": {"schema": {"type": "string", "format": "binary"}}}}},
)
def download_opportunity_report(facility_id: str, request: OpportunityReportRequest) -> Response:
    facility = _find_facility(facility_id)
    try:
        scenario = simulate_energy_scenario(request.scenario) if request.scenario is not None else None
    except OverflowError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc

    published = None
    if facility.satellite_analysis.valid_observations:
        try:
            published = _published_thermal_observations(facility)
        except HTTPException as exc:
            logger.warning("Published observations unavailable for report (%s)", exc.status_code)

    report = build_opportunity_report(
        _with_consumer_matching(facility, get_consumer_inventory()), published, scenario,
    )
    safe_id = re.sub(r"[^A-Za-z0-9_-]+", "-", facility.facility_id)[:80].strip("-") or "facility"
    return Response(
        content=report, media_type="application/pdf",
        headers={
            "Content-Disposition": f'attachment; filename="heatharvest-{safe_id}-opportunity-report.pdf"',
            "Cache-Control": "no-store",
        },
    )


app.include_router(report_router)




# Optional AI assistant (docs/future/AI-Assistant-Implementation-Prompt.md). Disabled unless ASSISTANT_ENABLED=true;
# it only reads the same services as the routes above and cannot change them.
from app.assistant import router as assistant  # noqa: E402
from app.assistant.context import AssistantData  # noqa: E402

assistant.configure(AssistantData(
    facility=lambda facility_id: _with_consumer_matching(_find_facility(facility_id), get_consumer_inventory()),
    facility_ids=lambda: [facility.facility_id for facility in _load_facilities()],
    evidence=lambda facility_id: get_facility_evidence(_find_facility(facility_id)),
    comparison=lambda: compare_facilities(_load_facilities(), get_consumer_inventory()),
    development_sites=lambda: search_development_sites(
        facility_id=None, radius_km=None, statuses={"priority", "review"}, min_area_ha=None, max_area_ha=None),
    consumers=lambda: search_consumers(get_consumer_inventory()).consumers,
    heat_sources=lambda latitude, longitude: find_heat_sources(latitude, longitude, _load_facilities()),
))
app.include_router(assistant.router)
