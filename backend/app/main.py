
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from app.models.facility import Facility
from app.routes.scenarios import router as scenarios_router
from app.services.ranking import ConsumerInventory, rank_opportunity
from pydantic import TypeAdapter
import json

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
    """Return RH-11 inventory and coverage evidence for this facility when integrated."""
    return None


@app.get("/facilities")
def get_facilities():
    file_path = (
        Path(__file__).resolve().parents[2]
        / "data"
        / "pilot"
        / "facilities.json"
    )

    facilities = TypeAdapter(list[Facility]).validate_json(
        file_path.read_text(encoding="utf-8")
    )
    for facility in facilities:
        facility.ranking = rank_opportunity(facility.coordinates, get_consumer_inventory(facility))

    return {
        "facilities": [
            facility.model_dump(mode="json")
            for facility in facilities
        ]
    }


@app.get("/facilities/{facility_id}")
def get_facility(facility_id: str):
    facilities = get_facilities()["facilities"]

    for facility in facilities:
        if facility["facility_id"] == facility_id:
            return facility

    raise HTTPException(
        status_code=404,
        detail="Facility not found"
    )


@app.get("/facilities/{facility_id}/thermal")
def get_facility_thermal(facility_id: str):
    facility = get_facility(facility_id)

    return facility["satellite_analysis"]



@app.get("/facilities/{facility_id}/thermal/observations")
def get_facility_thermal_observations(facility_id: str):
    facility = get_facility(facility_id)
    analysis = facility["satellite_analysis"]

    if analysis["valid_observations"] == 0:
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

    if len(observations) != analysis["valid_observations"]:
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


