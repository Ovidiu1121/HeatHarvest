"""
RH-9.1 — Citirea și verificarea unui amplasament-pilot.

Ce face:
  1. Citește rândul fabricii din data/pilot/facilities.csv (sursa de adevăr RH-5).
  2. Citește data/pilot/facilities/<id>.json și îl validează cu modelul backend `Facility`.
  3. Verifică că CSV-ul și JSON-ul au aceleași coordonate (să nu lucrăm pe date desincronizate).
  4. Verifică că punctul e în România și în format WGS84 (lat, lon).
  5. Caută un perimetru în data/pilot/perimeters.geojson (dacă există) și verifică
     dacă punctul cade în interiorul lui.
  6. Listează fabricile-pilot aflate la < 2 km — important pentru clusterul Brazi.

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.facility_io --facility plo_001
"""

from __future__ import annotations

import argparse
import csv
import json
import sys
from dataclasses import dataclass, field
from math import asin, cos, radians, sin, sqrt
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))

from backend.app.models.facility import Facility  # noqa: E402

PILOT_DIR = REPO_ROOT / "data" / "pilot"
FACILITIES_CSV = PILOT_DIR / "facilities.csv"
FACILITY_JSON_DIR = PILOT_DIR / "facilities"
PERIMETERS_GEOJSON = PILOT_DIR / "perimeters.geojson"

RO_LAT = (43.6, 48.3)          # cadru aproximativ al României
RO_LON = (20.2, 29.8)
COORD_TOLERANCE_DEG = 1e-6      # ~0,1 m: CSV și JSON trebuie să coincidă
NEIGHBOUR_WARNING_KM = 2.0      # sub această distanță, vecinii pot „contamina" pixelii


@dataclass
class PilotFacility:
    facility: Facility
    csv_row: dict
    perimeter: dict | None = None            # GeoJSON Feature sau None
    point_inside_perimeter: bool | None = None
    neighbours_km: list[tuple[str, str, float]] = field(default_factory=list)
    warnings: list[str] = field(default_factory=list)

    @property
    def lat(self) -> float:
        return self.facility.coordinates.latitude

    @property
    def lon(self) -> float:
        return self.facility.coordinates.longitude


# ---------------------------------------------------------------- utilitare

def haversine_km(lat1: float, lon1: float, lat2: float, lon2: float) -> float:
    p1, l1, p2, l2 = map(radians, (lat1, lon1, lat2, lon2))
    a = sin((p2 - p1) / 2) ** 2 + cos(p1) * cos(p2) * sin((l2 - l1) / 2) ** 2
    return 2 * 6371.0088 * asin(sqrt(a))


def _point_in_ring(lon: float, lat: float, ring: list) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat) and lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
            inside = not inside
    return inside


def point_in_feature(lon: float, lat: float, feature: dict) -> bool:
    geom = feature["geometry"]
    polygons = [geom["coordinates"]] if geom["type"] == "Polygon" else geom["coordinates"]
    for poly in polygons:
        outer, holes = poly[0], poly[1:]
        if _point_in_ring(lon, lat, outer) and not any(_point_in_ring(lon, lat, h) for h in holes):
            return True
    return False


# ---------------------------------------------------------------- citire

def read_csv_rows() -> dict[str, dict]:
    with FACILITIES_CSV.open(encoding="utf-8", newline="") as f:
        return {r["facility_id"]: r for r in csv.DictReader(f)}


def load_perimeter(facility_id: str) -> dict | None:
    if not PERIMETERS_GEOJSON.exists():
        return None
    data = json.loads(PERIMETERS_GEOJSON.read_text(encoding="utf-8"))
    matches = [f for f in data.get("features", [])
               if f.get("properties", {}).get("facility_id") == facility_id]
    if len(matches) > 1:
        raise ValueError(f"{facility_id}: {len(matches)} perimetre în perimeters.geojson (aștept 1)")
    return matches[0] if matches else None


def load_pilot_facility(facility_id: str) -> PilotFacility:
    rows = read_csv_rows()
    if facility_id not in rows:
        raise KeyError(f"{facility_id} nu există în {FACILITIES_CSV.name}. "
                       f"ID-uri disponibile: {sorted(rows)}")
    row = rows[facility_id]

    json_path = FACILITY_JSON_DIR / f"{facility_id}.json"
    if not json_path.exists():
        raise FileNotFoundError(f"Lipsește {json_path}. Rulează processing/pilot/build_facility_json.py")
    facility = Facility.model_validate_json(json_path.read_text(encoding="utf-8"))

    lat, lon = facility.coordinates.latitude, facility.coordinates.longitude
    if lat is None or lon is None:
        raise ValueError(f"{facility_id}: coordonate lipsă în JSON")
    if abs(lat - float(row["latitude"])) > COORD_TOLERANCE_DEG or \
       abs(lon - float(row["longitude"])) > COORD_TOLERANCE_DEG:
        raise ValueError(f"{facility_id}: CSV ({row['latitude']}, {row['longitude']}) diferă de "
                         f"JSON ({lat}, {lon}). Regenerează JSON-ul din CSV.")
    if not (RO_LAT[0] <= lat <= RO_LAT[1] and RO_LON[0] <= lon <= RO_LON[1]):
        raise ValueError(f"{facility_id}: ({lat}, {lon}) nu e în România — lat/lon inversate?")

    pf = PilotFacility(facility=facility, csv_row=row)

    # Perimetru
    pf.perimeter = load_perimeter(facility_id)
    if pf.perimeter is None:
        pf.warnings.append("Nu există perimetru în perimeters.geojson -> RH-9.5 va folosi o "
                           "zonă de test provizorie (documentată ca limitare).")
    else:
        pf.point_inside_perimeter = point_in_feature(lon, lat, pf.perimeter)
        if not pf.point_inside_perimeter:
            pf.warnings.append("Punctul NU este în interiorul perimetrului -> unul dintre ele e greșit.")
        status = pf.perimeter.get("properties", {}).get("perimeter_status", "")
        if "needs_visual_check" in status:
            pf.warnings.append(f"Perimetrul are statutul '{status}' -> verifică-l vizual.")

    # Vecini
    for other_id, other in rows.items():
        if other_id == facility_id:
            continue
        d = haversine_km(lat, lon, float(other["latitude"]), float(other["longitude"]))
        pf.neighbours_km.append((other_id, other["name"], d))
    pf.neighbours_km.sort(key=lambda t: t[2])
    close = [n for n in pf.neighbours_km if n[2] < NEIGHBOUR_WARNING_KM]
    if close:
        pf.warnings.append("Fabrici-pilot la < 2 km: " + ", ".join(n[0] for n in close)
                           + " -> trebuie excluse din zona de referință (RH-10).")

    if "needs_visual_check" in row.get("coordinate_status", ""):
        pf.warnings.append("Coordonata nu a fost încă verificată vizual pe imagine satelitară.")
    return pf


# ---------------------------------------------------------------- raport CLI

def print_report(pf: PilotFacility) -> None:
    f, r = pf.facility, pf.csv_row
    print(f"\n=== {f.facility_id} — {f.name} ===")
    print(f"Sector:        {f.industrial_sector}")
    print(f"Operator:      {r.get('operator', '-')}   |   stare: {r.get('operational_status', '-')}")
    print(f"Coordonate:    lat={pf.lat}, lon={pf.lon}  (WGS84)")
    print(f"Sursă coord.:  {r.get('coordinate_source_url', '-')}")
    print(f"Validare:      model Facility OK, CSV == JSON")
    if pf.perimeter:
        p = pf.perimeter["properties"]
        print(f"Perimetru:     {p.get('osm_url', '?')}  ({p.get('area_ha', '?')} ha), "
              f"punct în interior: {pf.point_inside_perimeter}")
    else:
        print("Perimetru:     — (lipsă)")
    print("\nCei mai apropiați vecini din lista-pilot:")
    for fid, name, d in pf.neighbours_km:
        print(f"  {fid}  {d:6.2f} km  {name}")
    print("\nVerificare vizuală (deschide în browser):")
    print(f"  https://www.google.com/maps/@?api=1&map_action=map&center={pf.lat},{pf.lon}"
          f"&zoom=16&basemap=satellite")
    print("\nAvertismente:" if pf.warnings else "\nAvertismente: niciunul")
    for w in pf.warnings:
        print(f"  ! {w}")


def main() -> None:
    ap = argparse.ArgumentParser(description="RH-9.1: verifică un amplasament-pilot")
    ap.add_argument("--facility", default="plo_001")
    args = ap.parse_args()
    try:
        pf = load_pilot_facility(args.facility)
    except (KeyError, FileNotFoundError, ValueError) as exc:
        print(f"EROARE: {exc}")
        sys.exit(1)
    print_report(pf)


if __name__ == "__main__":
    main()