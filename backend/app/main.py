
from fastapi import FastAPI, HTTPException
from fastapi.middleware.cors import CORSMiddleware
from pathlib import Path
from app.models.facility import Facility
from pydantic import TypeAdapter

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

