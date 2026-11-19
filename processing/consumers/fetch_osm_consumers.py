"""
RH-11 — Pasul 1: potențiali consumatori de căldură din OpenStreetMap.

Caută în OSM, pe o rază de SEARCH_RADIUS_M în jurul fiecărei fabrici-pilot,
obiecte care pot folosi căldură reziduală:

    greenhouse            sere (landuse=greenhouse_horticulture, building=greenhouse)
    district_heating      puncte termice / instalații de termoficare
    hospital              spitale
    swimming_pool         bazine publice, aquaparcuri
    wastewater_treatment  stații de epurare (încălzirea/uscarea nămolului)
    drying                silozuri (posibile uscătorii de cereale — NECONFIRMAT)
    industrial            alte fabrici (man_made=works / industrial=*), fără rafinării/depozite

Toate rezultatele au certainty = "osm_tagged": sunt doar etichete OSM, neverificate.
NU se inventează consum de căldură.

Ieșire:  data/pilot/consumers_osm_raw.geojson   (candidați, pentru verificare)
Datele OSM: © OpenStreetMap contributors, ODbL 1.0.

Rulare (din rădăcina repository-ului):
    python -m processing.consumers.fetch_osm_consumers
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import tempfile
import time
from collections import Counter
from math import cos, radians
from pathlib import Path

import urllib.parse
import urllib.request

from processing.pilot.fetch_osm_perimeters import USER_AGENT, point_in_ring, ring_area_ha
from processing.satellite.facility_io import (
    FACILITIES_CSV, PERIMETERS_GEOJSON, PILOT_DIR, REPO_ROOT, haversine_km,
)

SEARCH_RADIUS_M = 10_000
OUT_RAW = PILOT_DIR / "consumers_osm_raw.geojson"

MIN_GREENHOUSE_BUILDING_M2 = 500    # sub asta: solarii de grădină
MIN_POOL_M2 = 100                   # sub asta: piscine private mici
DEDUP_DISTANCE_M = 200              # același tip, la < 200 m, fără nume diferit -> duplicat

# Industrii care NU sunt consumatori (sunt surse de căldură sau doar depozitare).
INDUSTRIAL_EXCLUDE = {"oil", "refinery", "fuel", "gas", "petroleum", "storage", "depot",
                      "warehouse", "scrap_yard", "logistics", "distributor", "port"}

# (filtru OSM, cere geometria completă?) — o cerere separată pentru fiecare
QUERIES = [
    ('["landuse"="greenhouse_horticulture"]', True),
    ('["building"="greenhouse"]', True),      # formă exactă: filtrăm după suprafață
    ('["amenity"="hospital"]', False),
    ('["healthcare"="hospital"]', False),
    ('["leisure"="water_park"]', False),
    ('["leisure"="swimming_pool"]', True),    # formă exactă: filtrăm după suprafață
    ('["leisure"="sports_centre"]["sport"~"swimming"]', False),
    ('["man_made"="wastewater_plant"]', False),
    ('["man_made"="silo"]', False),
    ('["man_made"="works"]', False),
    ('["industrial"]', False),
    ('["utility"="heating"]', False),
    ('["name"~"[Pp]unct [Tt]ermic|[Tt]ermoficare"]', False),
]
OVERPASS_SERVERS = [
    "https://overpass-api.de/api/interpreter",
    "https://overpass.kumi.systems/api/interpreter",
    "https://overpass.private.coffee/api/interpreter",
]
PAUSE_S = 3


# ---------------------------------------------------------------- clasificare

def classify(tags: dict) -> tuple[str, str] | None:
    """(categorie, notă) sau None dacă obiectul nu e un consumator plauzibil."""
    if tags.get("power") == "plant":
        return None                                     # centrale = surse, nu consumatori
    if tags.get("landuse") == "greenhouse_horticulture" or tags.get("building") == "greenhouse":
        return "greenhouse", ""
    name = tags.get("name", "").lower()
    if tags.get("utility") == "heating" or "punct termic" in name or "termoficare" in name:
        return "district_heating", ""
    if tags.get("amenity") == "hospital" or tags.get("healthcare") == "hospital":
        return "hospital", ""
    if tags.get("leisure") == "water_park":
        return "swimming_pool", "water park"
    if tags.get("leisure") == "swimming_pool" or (
            tags.get("leisure") == "sports_centre" and "swimming" in tags.get("sport", "")):
        if tags.get("access") == "private":
            return None
        return "swimming_pool", "indoor" if tags.get("indoor") == "yes" else ""
    if tags.get("man_made") == "wastewater_plant":
        return "wastewater_treatment", ""
    if tags.get("man_made") == "silo":
        return "drying", "silo — grain drying NOT confirmed"
    ind = tags.get("industrial", "")
    if tags.get("man_made") == "works" or ind:
        if any(x in ind for x in INDUSTRIAL_EXCLUDE) or tags.get("product", "") in INDUSTRIAL_EXCLUDE:
            return None
        note = f"industrial={ind}" if ind else ""
        if tags.get("product"):
            note = (note + f"; product={tags['product']}").strip("; ")
        return "industrial", note
    return None


# ---------------------------------------------------------------- geometrie

def element_center_area(el: dict) -> tuple[float, float, float, str]:
    """(lat, lon, suprafață m², sursa suprafeței).
    sursa: 'polygon' = formă exactă; 'bbox' = dreptunghiul de încadrare (supraestimează,
    mai ales la obiecte lungi și oblice); 'none' = punct."""
    if el["type"] == "node":
        return el["lat"], el["lon"], 0.0, "none"
    c = el.get("center") or {}
    lat, lon = c.get("lat"), c.get("lon")
    geom = el.get("geometry")
    b = el.get("bounds")
    if lat is None and b:                       # centrul dreptunghiului care încadrează obiectul
        lat, lon = (b["minlat"] + b["maxlat"]) / 2, (b["minlon"] + b["maxlon"]) / 2
    if lat is None and geom:                    # media punctelor geometriei
        lat = sum(p["lat"] for p in geom) / len(geom)
        lon = sum(p["lon"] for p in geom) / len(geom)
    area, source = 0.0, "none"
    if el["type"] == "way" and geom and len(geom) >= 4 \
            and [geom[0]["lon"], geom[0]["lat"]] == [geom[-1]["lon"], geom[-1]["lat"]]:
        area, source = ring_area_ha([[p["lon"], p["lat"]] for p in geom]) * 1e4, "polygon"
    elif el.get("bounds"):
        b = el["bounds"]                # fără geometrie completă: aproximare prin dreptunghi
        w = (b["maxlon"] - b["minlon"]) * 111_320 * cos(radians((b["minlat"] + b["maxlat"]) / 2))
        h = (b["maxlat"] - b["minlat"]) * 110_574
        area, source = w * h, "bbox"
    return lat, lon, area, source


def pilot_rings() -> list[list]:
    if not PERIMETERS_GEOJSON.exists():
        return []
    rings = []
    for f in json.loads(PERIMETERS_GEOJSON.read_text(encoding="utf-8"))["features"]:
        g = f["geometry"]
        polys = [g["coordinates"]] if g["type"] == "Polygon" else g["coordinates"]
        rings += [p[0] for p in polys]
    return rings


def inside_any(lat: float, lon: float, rings: list) -> bool:
    return any(point_in_ring(lon, lat, r) for r in rings)


# ---------------------------------------------------------------- căutare

def read_facilities() -> list[dict]:
    with FACILITIES_CSV.open(encoding="utf-8", newline="") as f:
        return list(csv.DictReader(f))


def search_bbox(facilities: list[dict]) -> tuple[float, float, float, float]:
    """(sud, vest, nord, est): dreptunghiul care cuprinde toate fabricile + SEARCH_RADIUS_M."""
    lats = [float(f["latitude"]) for f in facilities]
    lons = [float(f["longitude"]) for f in facilities]
    dlat = SEARCH_RADIUS_M / 110_574
    dlon = SEARCH_RADIUS_M / (111_320 * cos(radians(sum(lats) / len(lats))))
    return (round(min(lats) - dlat, 5), round(min(lons) - dlon, 5),
            round(max(lats) + dlat, 5), round(max(lons) + dlon, 5))


def build_query(osm_filter: str, bbox: tuple, need_geom: bool) -> str:
    """Overpass acceptă UN singur mod de geometrie: 'geom' (formă completă + bounds)
    sau 'bb' (doar dreptunghiul). Centrul îl calculăm noi din ele."""
    s, w, n, e = bbox
    out = "out tags geom;" if need_geom else "out tags bb;"
    return f"[out:json][timeout:90][bbox:{s},{w},{n},{e}];\nnwr{osm_filter};\n{out}"


CACHE_DIR = Path(tempfile.gettempdir()) / "heatharvest_osm_cache"


def cache_path(query: str) -> Path:
    return CACHE_DIR / (hashlib.sha1(query.encode()).hexdigest()[:16] + ".json")


def overpass(query: str) -> dict:
    """Încearcă pe rând serverele; ridică excepție doar dacă toate eșuează."""
    data = urllib.parse.urlencode({"data": query}).encode()
    last = None
    for url in OVERPASS_SERVERS:
        try:
            req = urllib.request.Request(url, data=data, headers={"User-Agent": USER_AGENT})
            with urllib.request.urlopen(req, timeout=150) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:         # timeout, 429, 502, 504...
            last = exc
            print(f"      {url.split('/')[2]}: {exc} — încerc următorul server")
            time.sleep(PAUSE_S)
    raise RuntimeError(f"toate serverele Overpass au eșuat ({last})")


def fetch_all(facilities: list[dict], refresh: bool = False) -> tuple[list[dict], list[str]]:
    """Cererile reușite se păstrează într-un cache local (în folderul temporar al
    sistemului, NU în repository); la o nouă rulare se refac doar cele eșuate."""
    bbox = search_bbox(facilities)
    print(f"Zona de căutare (S, V, N, E): {bbox}")
    print(f"Cache local: {CACHE_DIR}")
    CACHE_DIR.mkdir(parents=True, exist_ok=True)
    elements, failed = [], []
    for i, (flt, geom) in enumerate(QUERIES, 1):
        query = build_query(flt, bbox, geom)
        cp = cache_path(query)
        if cp.exists() and not refresh:
            got = json.loads(cp.read_text(encoding="utf-8")).get("elements", [])
            print(f"  [{i:2d}/{len(QUERIES)}] {flt:52s} {len(got):5d} obiecte (din cache)")
            elements += got
            continue
        t0 = time.time()
        try:
            result = overpass(query)
            got = result.get("elements", [])
            if "remark" in result:          # Overpass raportează aici timeout-urile interne
                raise RuntimeError(f"răspuns incomplet: {result['remark'][:80]}")
            cp.write_text(json.dumps(result), encoding="utf-8")
            print(f"  [{i:2d}/{len(QUERIES)}] {flt:52s} {len(got):5d} obiecte ({time.time() - t0:.0f} s)")
            elements += got
        except RuntimeError as exc:
            print(f"  [{i:2d}/{len(QUERIES)}] {flt:52s} EȘUAT: {exc}")
            failed.append(flt)
        time.sleep(PAUSE_S)
    return elements, failed


def greenhouse_area_rings(elements: list[dict]) -> list[list]:
    """Contururile zonelor de sere (landuse) — serele individuale din interior se comasează."""
    rings = []
    for el in elements:
        if el.get("tags", {}).get("landuse") == "greenhouse_horticulture" \
                and el["type"] == "way" and el.get("geometry"):
            ring = [[p["lon"], p["lat"]] for p in el["geometry"]]
            if len(ring) >= 4 and ring[0] == ring[-1]:
                rings.append(ring)
    return rings


def to_candidates(elements: list[dict], facilities: list[dict], rings: list) -> tuple[list, Counter]:
    dropped = Counter()
    cands = {}
    gh_rings = greenhouse_area_rings(elements)
    for el in elements:
        key = f"osm_{el['type']}_{el['id']}"
        if key in cands:
            continue
        tags = el.get("tags", {})
        cls = classify(tags)
        if cls is None:
            dropped["not_a_consumer"] += 1
            continue
        category, note = cls
        lat, lon, area, area_source = element_center_area(el)
        if lat is None:
            dropped["no_coordinates"] += 1
            continue
        if inside_any(lat, lon, rings):
            dropped["inside_pilot_facility"] += 1
            continue
        if category == "greenhouse" and tags.get("building") == "greenhouse" \
                and tags.get("landuse") != "greenhouse_horticulture" and inside_any(lat, lon, gh_rings):
            dropped["greenhouse_inside_greenhouse_area"] += 1
            continue
        if category == "greenhouse" and tags.get("building") == "greenhouse" \
                and 0 < area < MIN_GREENHOUSE_BUILDING_M2:
            dropped["small_greenhouse"] += 1
            continue
        if category == "swimming_pool" and tags.get("leisure") == "swimming_pool" \
                and 0 < area < MIN_POOL_M2:
            dropped["small_pool"] += 1
            continue
        nearest = min(facilities, key=lambda f: haversine_km(
            lat, lon, float(f["latitude"]), float(f["longitude"])))
        if haversine_km(lat, lon, float(nearest["latitude"]),
                        float(nearest["longitude"])) * 1000 > SEARCH_RADIUS_M:
            dropped["farther_than_radius"] += 1
            continue
        cands[key] = {
            "consumer_id": key,
            "name": tags.get("name") or tags.get("operator") or "",
            "category": category,
            "latitude": round(lat, 6),
            "longitude": round(lon, 6),
            "area_m2": round(area) if area else None,
            "area_source": area_source,
            "certainty": "osm_tagged",
            "source_url": f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
            "notes": note,
            "nearest_facility_id": nearest["facility_id"],
            "nearest_facility_km": round(haversine_km(
                lat, lon, float(nearest["latitude"]), float(nearest["longitude"])), 2),
            "osm_tags": tags,
        }
    return dedupe(list(cands.values()), dropped), dropped


def dedupe(cands: list[dict], dropped: Counter) -> list[dict]:
    """Același tip la < DEDUP_DISTANCE_M: păstrăm obiectul cel mai mare / cu nume."""
    cands.sort(key=lambda c: (c["area_m2"] or 0, bool(c["name"])), reverse=True)
    kept: list[dict] = []
    for c in cands:
        dup = next((k for k in kept if k["category"] == c["category"]
                    and haversine_km(c["latitude"], c["longitude"], k["latitude"], k["longitude"])
                    * 1000 < DEDUP_DISTANCE_M
                    and (not c["name"] or not k["name"] or c["name"] == k["name"])), None)
        if dup:
            dropped["duplicate"] += 1
            if not dup["name"] and c["name"]:
                dup["name"] = c["name"]
            continue
        kept.append(c)
    for c in kept:
        if not c["name"]:
            c["name"] = f"Unnamed {c['category'].replace('_', ' ')} ({c['consumer_id']})"
    kept.sort(key=lambda c: (c["category"], c["nearest_facility_km"]))
    return kept


def write_geojson(cands: list[dict], failed: list[str] | None = None) -> None:
    fc = {
        "type": "FeatureCollection",
        "attribution": "© OpenStreetMap contributors, ODbL 1.0",
        "search_radius_m": SEARCH_RADIUS_M,
        "failed_queries": failed or [],
        "features": [{
            "type": "Feature",
            "geometry": {"type": "Point", "coordinates": [c["longitude"], c["latitude"]]},
            "properties": {k: v for k, v in c.items() if k not in ("latitude", "longitude")},
        } for c in cands],
    }
    OUT_RAW.write_text(json.dumps(fc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


def main() -> None:
    ap = argparse.ArgumentParser(description="RH-11: consumatori de căldură din OSM")
    ap.add_argument("--refresh", action="store_true",
                    help="ignoră cache-ul și descarcă din nou toate cererile")
    args = ap.parse_args()

    facilities = read_facilities()
    print(f"Caut consumatori OSM pe {SEARCH_RADIUS_M / 1000:.0f} km în jurul a "
          f"{len(facilities)} fabrici-pilot — {len(QUERIES)} cereri mici (2–4 minute)...")
    elements, failed = fetch_all(facilities, refresh=args.refresh)

    cands, dropped = to_candidates(elements, facilities, pilot_rings())
    write_geojson(cands, failed)
    if failed:
        print(f"\n! {len(failed)} cereri au eșuat: {failed}")
        print("  Rezultatul e INCOMPLET pentru aceste tipuri. Rulează din nou mai târziu.")

    print(f"\nCandidați păstrați: {len(cands)}")
    for cat, n in sorted(Counter(c["category"] for c in cands).items()):
        print(f"  {cat:22s} {n}")
    print("Eliminați: " + ", ".join(f"{k} {v}" for k, v in dropped.items()))

    print("\nCei mai apropiați 3 din fiecare categorie:")
    for cat in sorted({c["category"] for c in cands}):
        for c in [x for x in cands if x["category"] == cat][:3]:
            area = (f"{c['area_m2'] / 1e4:.2f} ha" + ("~" if c["area_source"] == "bbox" else " ")
                    if c["area_m2"] else "punct ")
            print(f"  {cat:20s} {c['nearest_facility_km']:5.2f} km de {c['nearest_facility_id']}"
                  f"  {area:>9s}  {c['name'][:45]}")
    print("(~ = suprafață aproximată din dreptunghiul de încadrare, poate fi mult supraestimată)")
    print(f"\nScris: {OUT_RAW.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()