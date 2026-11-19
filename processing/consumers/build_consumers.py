"""
RH-11 — Pasul 2: lista finală de potențiali consumatori de căldură.

Intrări:
    data/pilot/consumers_osm_raw.geojson   candidați din OSM (fetch_osm_consumers.py)
    data/pilot/consumers_manual.csv        deciziile echipei, un rând per acțiune:
        action = add      consumator nou (ex. sere văzute pe imagini, rețea confirmată)
        action = update   modifică un candidat OSM (ex. certainty=confirmed + sursă)
        action = remove   elimină un candidat OSM (fals pozitiv / duplicat) — cu motiv în notes

Ieșiri (format compatibil cu modelul HeatConsumer și cu processing/gis/radius_search.py):
    data/pilot/consumers.json      listă: consumer_id, name, category,
                                   coordinates{latitude, longitude}, distance_km=null,
                                   + certainty, source_url, notes, area_m2
    data/pilot/consumers.csv       aceleași date, tabel
    data/pilot/consumers.geojson   puncte, pentru hartă / verificare în geojson.io

distance_km rămâne null: se calculează în RH-12 față de fiecare fabrică.
NU se inventează consum de căldură.

Rulare (din rădăcina repository-ului):
    python -m processing.consumers.build_consumers
"""

from __future__ import annotations

import csv
import json
import sys
from collections import Counter

from processing.satellite.facility_io import FACILITIES_CSV, PILOT_DIR, REPO_ROOT

from backend.app.models.facility import HeatConsumer  # noqa: E402

RAW = PILOT_DIR / "consumers_osm_raw.geojson"
MANUAL = PILOT_DIR / "consumers_manual.csv"
OUT_JSON = PILOT_DIR / "consumers.json"
OUT_CSV = PILOT_DIR / "consumers.csv"
OUT_GEOJSON = PILOT_DIR / "consumers.geojson"

CATEGORIES = {"greenhouse", "district_heating", "hospital", "swimming_pool",
              "wastewater_treatment", "drying", "industrial"}
CERTAINTY = {"confirmed", "osm_tagged", "visual_candidate"}
ACTIONS = {"add", "update", "remove"}
MANUAL_COLUMNS = ["action", "consumer_id", "name", "category", "latitude", "longitude",
                  "certainty", "source_url", "notes"]
CSV_COLUMNS = ["consumer_id", "name", "category", "latitude", "longitude", "certainty",
               "source_url", "notes", "area_m2", "area_source"]
RO_LAT, RO_LON = (43.6, 48.3), (20.2, 29.8)


class ManualError(ValueError):
    pass


def load_raw() -> tuple[dict[str, dict], list[str]]:
    if not RAW.exists():
        raise FileNotFoundError(f"Lipsește {RAW} — rulează fetch_osm_consumers.py")
    fc = json.loads(RAW.read_text(encoding="utf-8"))
    out = {}
    for f in fc["features"]:
        p = dict(f["properties"])
        lon, lat = f["geometry"]["coordinates"]
        out[p["consumer_id"]] = {
            "consumer_id": p["consumer_id"], "name": p["name"], "category": p["category"],
            "latitude": lat, "longitude": lon, "certainty": p.get("certainty", "osm_tagged"),
            "source_url": p.get("source_url", ""), "notes": p.get("notes", ""),
            "area_m2": p.get("area_m2"),
            "area_source": p.get("area_source"),
        }
    return out, fc.get("failed_queries", [])


def ensure_manual_file() -> None:
    if not MANUAL.exists():
        with MANUAL.open("w", encoding="utf-8", newline="") as f:
            csv.writer(f, lineterminator="\n").writerow(MANUAL_COLUMNS)
        print(f"Creat {MANUAL.relative_to(REPO_ROOT)} (gol — adaugă decizii aici)")


def _check_coords(row: dict, where: str) -> tuple[float, float]:
    try:
        lat, lon = float(row["latitude"]), float(row["longitude"])
    except (TypeError, ValueError):
        raise ManualError(f"{where}: latitude/longitude lipsă sau nenumerice")
    if not (RO_LAT[0] <= lat <= RO_LAT[1] and RO_LON[0] <= lon <= RO_LON[1]):
        raise ManualError(f"{where}: ({lat}, {lon}) nu e în România — lat/lon inversate?")
    return lat, lon


def apply_manual(consumers: dict[str, dict]) -> Counter:
    stats = Counter()
    with MANUAL.open(encoding="utf-8", newline="") as f:
        rows = list(csv.DictReader(f))
    for i, row in enumerate(rows, start=2):
        row = {k: (v or "").strip() for k, v in row.items()}
        where = f"consumers_manual.csv rândul {i}"
        action, cid = row.get("action", ""), row.get("consumer_id", "")
        if action not in ACTIONS:
            raise ManualError(f"{where}: action '{action}' invalid (folosește {sorted(ACTIONS)})")
        if not cid:
            raise ManualError(f"{where}: consumer_id lipsă")
        if row.get("category") and row["category"] not in CATEGORIES:
            raise ManualError(f"{where}: category '{row['category']}' necunoscută ({sorted(CATEGORIES)})")
        if row.get("certainty") and row["certainty"] not in CERTAINTY:
            raise ManualError(f"{where}: certainty '{row['certainty']}' invalid ({sorted(CERTAINTY)})")

        if action == "remove":
            if cid not in consumers:
                raise ManualError(f"{where}: remove pentru '{cid}', care nu există")
            if not row.get("notes"):
                raise ManualError(f"{where}: remove fără motiv în coloana notes")
            del consumers[cid]
        elif action == "update":
            if cid not in consumers:
                raise ManualError(f"{where}: update pentru '{cid}', care nu există")
            c = consumers[cid]
            for k in ("name", "category", "certainty", "source_url", "notes"):
                if row.get(k):
                    c[k] = row[k]
            if row.get("latitude") or row.get("longitude"):
                c["latitude"], c["longitude"] = _check_coords(row, where)
            if row.get("certainty") == "confirmed" and not row.get("source_url"):
                raise ManualError(f"{where}: 'confirmed' cere source_url cu sursa confirmării")
        else:  # add
            if cid in consumers:
                raise ManualError(f"{where}: add pentru '{cid}', care există deja")
            for k in ("name", "category", "certainty", "source_url"):
                if not row.get(k):
                    raise ManualError(f"{where}: add cere coloana '{k}' completată")
            lat, lon = _check_coords(row, where)
            consumers[cid] = {
                "consumer_id": cid, "name": row["name"], "category": row["category"],
                "latitude": lat, "longitude": lon, "certainty": row["certainty"],
                "source_url": row["source_url"], "notes": row.get("notes", ""), "area_m2": None,
                "area_source": None,
            }
        stats[action] += 1
    return stats


def to_api(c: dict) -> dict:
    """Forma modelului HeatConsumer (+ câmpuri suplimentare, ignorate de backend)."""
    return {
        "consumer_id": c["consumer_id"],
        "name": c["name"],
        "category": c["category"],
        "coordinates": {"latitude": round(c["latitude"], 6), "longitude": round(c["longitude"], 6)},
        "distance_km": None,
        "certainty": c["certainty"],
        "source_url": c["source_url"],
        "notes": c["notes"],
        "area_m2": c["area_m2"],
        "area_source": c.get("area_source"),   # polygon = exactă; bbox = aproximată (supraestimată)
    }


def write_outputs(items: list[dict]) -> list[str]:
    OUT_JSON.write_text(json.dumps(items, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    with OUT_CSV.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS, lineterminator="\n")
        w.writeheader()
        for it in items:
            w.writerow({**{k: it[k] for k in CSV_COLUMNS if k in it},
                        "latitude": it["coordinates"]["latitude"],
                        "longitude": it["coordinates"]["longitude"]})
    fc = {"type": "FeatureCollection",
          "attribution": "Includes data © OpenStreetMap contributors, ODbL 1.0",
          "features": [{"type": "Feature",
                        "geometry": {"type": "Point", "coordinates": [
                            it["coordinates"]["longitude"], it["coordinates"]["latitude"]]},
                        "properties": {k: v for k, v in it.items() if k != "coordinates"}}
                       for it in items]}
    OUT_GEOJSON.write_text(json.dumps(fc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return [str(p.relative_to(REPO_ROOT)) for p in (OUT_JSON, OUT_CSV, OUT_GEOJSON)]


def preview_radius(items: list[dict]) -> None:
    """Verificare de compatibilitate cu RH-12 (processing/gis/radius_search.py)."""
    try:
        from processing.gis.radius_search import find_nearby_consumers
    except ImportError:
        print("\n(processing/gis/radius_search.py nu există local — sar peste verificarea RH-12)")
        return
    with FACILITIES_CSV.open(encoding="utf-8", newline="") as f:
        facilities = list(csv.DictReader(f))
    print("\nVerificare cu radius_search.py (RH-12), rază 10 km:")
    for fac in facilities:
        near = find_nearby_consumers(float(fac["latitude"]), float(fac["longitude"]), items, 10)
        cats = Counter(n["category"] for n in near)
        closest = f"cel mai apropiat: {near[0]['name'][:35]} ({near[0]['distance_km']} km)" if near else ""
        print(f"  {fac['facility_id']}  {len(near):3d} consumatori  "
              f"{dict(sorted(cats.items()))}  {closest}")


def main() -> None:
    ensure_manual_file()
    try:
        consumers, failed = load_raw()
        n_raw = len(consumers)
        stats = apply_manual(consumers)
    except (ManualError, FileNotFoundError) as exc:
        print(f"EROARE: {exc}")
        sys.exit(1)

    items = [to_api(c) for c in consumers.values()]
    items.sort(key=lambda x: (x["category"], x["name"]))
    ids = [x["consumer_id"] for x in items]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        print(f"EROARE: consumer_id duplicat: {sorted(dup)}")
        sys.exit(1)
    for it in items:                       # exact cum le-ar valida backend-ul
        HeatConsumer.model_validate(it)

    paths = write_outputs(items)
    print(f"Candidați OSM: {n_raw}  |  decizii manuale: {dict(stats) or 'niciuna'}")
    print(f"Consumatori finali: {len(items)}  (validați cu modelul HeatConsumer)")
    print("\nPe categorii:")
    for cat, n in sorted(Counter(x["category"] for x in items).items()):
        print(f"  {cat:22s} {n}")
    print("Pe nivel de certitudine:")
    for cert, n in sorted(Counter(x["certainty"] for x in items).items()):
        print(f"  {cert:22s} {n}")
    if failed:
        print(f"\n! Lista OSM e INCOMPLETĂ: cereri eșuate {failed}. Rulează din nou fetch_osm_consumers.")
    preview_radius(items)
    print("\nFișiere scrise:")
    for p in paths:
        print(f"  {p}")


if __name__ == "__main__":
    main()