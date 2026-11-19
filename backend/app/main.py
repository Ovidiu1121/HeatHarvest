
import json
import logging
from pathlib import Path

from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pydantic import TypeAdapter, ValidationError

from app.models.facility import Coordinates, Facility, FacilityResponse
from app.routes.scenarios import router as scenarios_router
from app.services.ranking import ConsumerInventory, match_consumers


logger = logging.getLogger(__name__)


app = FastAPI(
    title="HeatHarvest API",
    version="0.1.0"
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=["http://localhost:5173"],
    allow_credentials=False,
    allow_methods=["GET", "POST"],
    allow_headers=["*"],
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



def get_consumer_inventory(facility: Facility) -> ConsumerInventory | None:
    """RH-11 provider for the facility's 10 km search area.

    Return None when no inventory is published. Mark coverage complete only with
    a traceable source for that area. The caller handles load and validation errors.
    """
    return None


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


def _with_consumer_matching(facility: Facility) -> FacilityResponse:
    try:
        inventory = get_consumer_inventory(facility)
    except (OSError, UnicodeError, json.JSONDecodeError, ValidationError) as exc:
        logger.warning("Could not load consumer inventory (%s)", type(exc).__name__)
        inventory = None

    result = match_consumers(facility.coordinates, inventory)
    return FacilityResponse(
        **facility.model_dump(exclude={"nearby_consumers", "ranking"}),
        consumer_inventory_status=result.inventory_status,
        nearby_consumers=result.nearby_consumers,
        ranking=result.ranking,
    )


@app.get("/facilities")
def get_facilities() -> dict[str, list[FacilityResponse]]:
    return {"facilities": [_with_consumer_matching(facility) for facility in _load_facilities()]}


@app.get("/facilities/{facility_id}")
def get_facility(facility_id: str) -> FacilityResponse:
    return _with_consumer_matching(_find_facility(facility_id))


@app.get("/facilities/{facility_id}/thermal")
def get_facility_thermal(facility_id: str):
    return _find_facility(facility_id).satellite_analysis


@app.get("/facilities/{facility_id}/thermal/observations")
def get_facility_thermal_observations(facility_id: str):
    analysis = _find_facility(facility_id).satellite_analysis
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
    except (OSError, json.JSONDecodeError):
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


