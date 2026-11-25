"""
RH-5 — Construiește fișierele JSON pentru fabricile-pilot, în formatul
modelului Pydantic `Facility` din backend/app/models/facility.py.

Intrări:
    data/pilot/facilities.csv        (lista verificată de amplasamente)
    data/pilot/industrial_data.csv   (opțional: date industriale publice)

Ieșiri:
    data/pilot/facilities.json            (listă cu toate fabricile)
    data/pilot/facilities/<facility_id>.json  (câte un fișier per fabrică)

Rulare (din rădăcina repository-ului):
    python processing/pilot/build_facility_json.py

Scriptul NU inventează valori: câmpurile satelitare rămân null / 0 până când
RH-9 și RH-10 produc rezultate calculate.
"""

from __future__ import annotations

import csv
import json
import sys
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(REPO_ROOT))

from backend.app.models.facility import (  # noqa: E402
    Coordinates,
    Facility,
    IndustrialData,
    SatelliteAnalysis,
)

PILOT_DIR = REPO_ROOT / "data" / "pilot"
FACILITIES_CSV = PILOT_DIR / "facilities.csv"
INDUSTRIAL_CSV = PILOT_DIR / "industrial_data.csv"
OUT_LIST = PILOT_DIR / "facilities.json"
OUT_DIR = PILOT_DIR / "facilities"

# Cadru aproximativ al României (WGS84) — prinde coordonate inversate sau greșite.
RO_LAT = (43.6, 48.3)
RO_LON = (20.2, 29.8)

REQUIRED_COLUMNS = [
    "facility_id",
    "name",
    "industrial_sector",
    "latitude",
    "longitude",
    "source_url",
]


def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    """Distanța pe sferă (rază medie 6371.0088 km)."""
    p1, l1, p2, l2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin((l2 - l1) / 2) ** 2
    return 2 * 6371.0088 * asin(sqrt(a))


def _float_or_none(value: str | None) -> float | None:
    value = (value or "").strip()
    return float(value) if value else None


def _int_or_none(value: str | None) -> int | None:
    value = (value or "").strip()
    return int(value) if value else None


def read_facilities(path: Path) -> list[dict]:
    with path.open(encoding="utf-8", newline="") as f:
        reader = csv.DictReader(f)
        missing = [c for c in REQUIRED_COLUMNS if c not in (reader.fieldnames or [])]
        if missing:
            raise ValueError(f"{path.name}: lipsesc coloanele {missing}")
        rows = list(reader)

    ids = [r["facility_id"] for r in rows]
    duplicates = {i for i in ids if ids.count(i) > 1}
    if duplicates:
        raise ValueError(f"facility_id duplicat: {sorted(duplicates)}")

    for r in rows:
        lat, lon = float(r["latitude"]), float(r["longitude"])
        if not (RO_LAT[0] <= lat <= RO_LAT[1] and RO_LON[0] <= lon <= RO_LON[1]):
            raise ValueError(
                f"{r['facility_id']}: ({lat}, {lon}) este în afara României — "
                "verifică ordinea lat/lon și sursa."
            )
        if not r["source_url"].startswith("http"):
            raise ValueError(f"{r['facility_id']}: source_url lipsă sau invalid")
    return rows


def read_industrial(path: Path) -> dict[str, IndustrialData]:
    if not path.exists():
        return {}
    with path.open(encoding="utf-8", newline="") as f:
        return {
            r["facility_id"]: IndustrialData(
                reported_electricity_mwh_per_year=_float_or_none(
                    r.get("reported_electricity_mwh_per_year")
                ),
                reported_heat_mwh_per_year=_float_or_none(
                    r.get("reported_heat_mwh_per_year")
                ),
                report_year=_int_or_none(r.get("report_year")),
                source_url=(r.get("source_url") or "").strip() or None,
            )
            for r in csv.DictReader(f)
        }


def read_satellite_analysis(facility_id: str) -> SatelliteAnalysis:
    """Rezultatul final RH-10 din data/pilot/landsat/<id>_satellite_analysis.json, dacă există."""
    path = PILOT_DIR / "landsat" / f"{facility_id}_satellite_analysis.json"
    if path.exists():
        return SatelliteAnalysis.model_validate_json(path.read_text(encoding="utf-8"))
    return SatelliteAnalysis(sensor="Landsat 8/9")


def build() -> list[Facility]:
    rows = read_facilities(FACILITIES_CSV)
    industrial = read_industrial(INDUSTRIAL_CSV)

    unknown = set(industrial) - {r["facility_id"] for r in rows}
    if unknown:
        raise ValueError(f"industrial_data.csv conține ID-uri necunoscute: {unknown}")

    facilities = []
    for r in rows:
        facilities.append(
            Facility(
                facility_id=r["facility_id"],
                name=r["name"],
                industrial_sector=r["industrial_sector"] or None,
                operator=(r.get("operator") or "").strip() or None,
                facility_source_url=r["source_url"],
                coordinates=Coordinates(
                    latitude=float(r["latitude"]),
                    longitude=float(r["longitude"]),
                ),
                # Rezultatul RH-10, dacă există; altfel gol (null), nu inventăm valori.
                satellite_analysis=read_satellite_analysis(r["facility_id"]),
                public_industrial_data=industrial.get(
                    r["facility_id"], IndustrialData()
                ),
            )
        )
    return facilities


def report_distances(facilities: list[Facility]) -> None:
    print("\nDistanțe între amplasamente (km):")
    for i, a in enumerate(facilities):
        for b in facilities[i + 1 :]:
            d = haversine_km(
                a.coordinates.latitude,
                a.coordinates.longitude,
                b.coordinates.latitude,
                b.coordinates.longitude,
            )
            flag = "  <-- foarte apropiate, atenție la zona de referință" if d < 2 else ""
            print(f"  {a.facility_id} – {b.facility_id}: {d:6.2f}{flag}")


def main() -> None:
    facilities = build()
    OUT_DIR.mkdir(parents=True, exist_ok=True)

    as_dicts = [f.model_dump(mode="json") for f in facilities]
    OUT_LIST.write_text(
        json.dumps(as_dicts, indent=4, ensure_ascii=False) + "\n", encoding="utf-8"
    )
    for d in as_dicts:
        (OUT_DIR / f"{d['facility_id']}.json").write_text(
            json.dumps(d, indent=4, ensure_ascii=False) + "\n", encoding="utf-8"
        )

    # Verificare dus-întors: fișierele scrise se încarcă din nou în modelul backend.
    reloaded = json.loads(OUT_LIST.read_text(encoding="utf-8"))
    for d in reloaded:
        Facility.model_validate(d)

    print(f"OK: {len(facilities)} fabrici validate cu modelul Facility.")
    print(f"  -> {OUT_LIST.relative_to(REPO_ROOT)}")
    print(f"  -> {OUT_DIR.relative_to(REPO_ROOT)}/<facility_id>.json")
    report_distances(facilities)


if __name__ == "__main__":
    main()