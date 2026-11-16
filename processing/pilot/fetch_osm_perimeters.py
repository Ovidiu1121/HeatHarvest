"""
RH-5, subtask 5 — Perimetre candidate pentru fabricile-pilot, din OpenStreetMap.

Pentru fiecare punct din data/pilot/facilities.csv, întreabă Overpass API ce
poligoane OSM CONȚIN punctul și sunt etichetate ca zonă industrială / centrală /
rafinărie. Le salvează pe toate ca CANDIDAȚI în:

    data/pilot/perimeters_candidates.geojson

și propune unul per fabrică (cel mai specific: power=plant / industrial=* înaintea
landuse=industrial; la egalitate, cel mai mic) în:

    data/pilot/perimeters.geojson

IMPORTANT: perimetrul ales trebuie verificat vizual (geojson.io, QGIS sau GEE)
înainte de RH-9. Un punct greșit poate cădea într-un poligon vecin.

Datele OSM sunt © OpenStreetMap contributors, licență ODbL — păstrează atribuirea.

Rulare (din rădăcina repo-ului; folosește doar biblioteca standard):
    python processing/pilot/fetch_osm_perimeters.py
    python processing/pilot/fetch_osm_perimeters.py --only plo_001
"""

from __future__ import annotations

import argparse
import csv
import json
import time
import urllib.parse
import urllib.request
from math import cos, radians
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT_DIR = REPO_ROOT / "data" / "pilot"
FACILITIES_CSV = PILOT_DIR / "facilities.csv"
OUT_CANDIDATES = PILOT_DIR / "perimeters_candidates.geojson"
OUT_SELECTED = PILOT_DIR / "perimeters.geojson"

OVERPASS_URL = "https://overpass-api.de/api/interpreter"
USER_AGENT = "HeatHarvest-pilot/0.1 (student project; github.com/Ovidiu1121/HeatHarvest)"

# Etichete acceptate, în ordinea specificității (index mic = preferat).
TAG_PRIORITY = [
    ("power", "plant"),
    ("industrial", None),  # orice valoare: refinery, oil, ...
    ("man_made", "works"),
    ("landuse", "industrial"),
]


def overpass_query(lat: float, lon: float) -> str:
    return f"""
[out:json][timeout:90];
is_in({lat},{lon})->.a;
(
  way(pivot.a)["power"="plant"];
  way(pivot.a)["industrial"];
  way(pivot.a)["man_made"="works"];
  way(pivot.a)["landuse"="industrial"];
  rel(pivot.a)["power"="plant"];
  rel(pivot.a)["industrial"];
  rel(pivot.a)["man_made"="works"];
  rel(pivot.a)["landuse"="industrial"];
);
out tags geom;
"""


def run_overpass(query: str, retries: int = 3) -> dict:
    data = urllib.parse.urlencode({"data": query}).encode()
    for attempt in range(1, retries + 1):
        try:
            req = urllib.request.Request(
                OVERPASS_URL, data=data, headers={"User-Agent": USER_AGENT}
            )
            with urllib.request.urlopen(req, timeout=120) as resp:
                return json.loads(resp.read().decode("utf-8"))
        except Exception as exc:  # rețea, 429, 504...
            if attempt == retries:
                raise
            wait = 10 * attempt
            print(f"    Overpass a eșuat ({exc}); reîncerc în {wait}s...")
            time.sleep(wait)
    return {}


# ---------- geometrie (fără dependențe externe) ----------

def _ring_from_geometry(geom: list[dict]) -> list[list[float]]:
    ring = [[p["lon"], p["lat"]] for p in geom]
    if ring and ring[0] != ring[-1]:
        ring.append(ring[0])
    return ring


def _join_ways(segments: list[list[list[float]]]) -> list[list[list[float]]]:
    """Unește segmentele 'outer' ale unei relații în inele închise."""
    rings, segs = [], [s[:] for s in segments if s]
    while segs:
        ring = segs.pop(0)
        changed = True
        while ring[0] != ring[-1] and changed:
            changed = False
            for i, s in enumerate(segs):
                if s[0] == ring[-1]:
                    ring += s[1:]
                elif s[-1] == ring[-1]:
                    ring += s[::-1][1:]
                elif s[-1] == ring[0]:
                    ring = s[:-1] + ring
                elif s[0] == ring[0]:
                    ring = s[::-1][:-1] + ring
                else:
                    continue
                segs.pop(i)
                changed = True
                break
        if ring[0] == ring[-1] and len(ring) >= 4:
            rings.append(ring)
    return rings


def ring_area_ha(ring: list[list[float]]) -> float:
    """Arie aproximativă (proiecție echirectangulară locală) — suficient pt. ordonare."""
    lat0 = sum(p[1] for p in ring) / len(ring)
    kx = 111_320 * cos(radians(lat0))
    ky = 110_574
    pts = [(x * kx, y * ky) for x, y in ring]
    s = sum(x1 * y2 - x2 * y1 for (x1, y1), (x2, y2) in zip(pts, pts[1:]))
    return abs(s) / 2 / 10_000


def point_in_ring(lon: float, lat: float, ring: list[list[float]]) -> bool:
    inside = False
    for (x1, y1), (x2, y2) in zip(ring, ring[1:]):
        if (y1 > lat) != (y2 > lat):
            if lon < (x2 - x1) * (lat - y1) / (y2 - y1) + x1:
                inside = not inside
    return inside


def element_to_feature(el: dict) -> dict | None:
    tags = el.get("tags", {})
    if el["type"] == "way" and el.get("geometry"):
        rings = [_ring_from_geometry(el["geometry"])]
    elif el["type"] == "relation":
        outers = [
            [[p["lon"], p["lat"]] for p in m["geometry"]]
            for m in el.get("members", [])
            if m.get("role") == "outer" and m.get("geometry")
        ]
        rings = _join_ways(outers)
    else:
        return None
    rings = [r for r in rings if len(r) >= 4]
    if not rings:
        return None
    geometry = (
        {"type": "Polygon", "coordinates": [rings[0]]}
        if len(rings) == 1
        else {"type": "MultiPolygon", "coordinates": [[r] for r in rings]}
    )
    return {
        "type": "Feature",
        "geometry": geometry,
        "properties": {
            "osm_type": el["type"],
            "osm_id": el["id"],
            "osm_url": f"https://www.openstreetmap.org/{el['type']}/{el['id']}",
            "osm_name": tags.get("name"),
            "osm_tags": tags,
            "area_ha": round(sum(ring_area_ha(r) for r in rings), 2),
            "_rings": rings,
        },
    }


def priority(tags: dict) -> int:
    for i, (k, v) in enumerate(TAG_PRIORITY):
        if k in tags and (v is None or tags[k] == v):
            return i
    return len(TAG_PRIORITY)


def select(candidates: list[dict], lat: float, lon: float) -> dict | None:
    containing = [
        c for c in candidates
        if any(point_in_ring(lon, lat, r) for r in c["properties"]["_rings"])
    ]
    if not containing:
        return None
    return min(
        containing,
        key=lambda c: (priority(c["properties"]["osm_tags"]), c["properties"]["area_ha"]),
    )


def strip_private(feature: dict) -> dict:
    f = json.loads(json.dumps(feature))
    f["properties"].pop("_rings", None)
    return f


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--only", help="un singur facility_id")
    args = ap.parse_args()

    with FACILITIES_CSV.open(encoding="utf-8", newline="") as f:
        rows = [r for r in csv.DictReader(f) if not args.only or r["facility_id"] == args.only]

    all_candidates, selected = [], []
    for r in rows:
        fid, lat, lon = r["facility_id"], float(r["latitude"]), float(r["longitude"])
        print(f"[{fid}] {r['name']} ({lat}, {lon})")
        result = run_overpass(overpass_query(lat, lon))
        feats = [f for f in (element_to_feature(e) for e in result.get("elements", [])) if f]
        for feat in feats:
            feat["properties"]["facility_id"] = fid
        print(f"    {len(feats)} poligoane candidate")
        for feat in sorted(feats, key=lambda x: x["properties"]["area_ha"]):
            p = feat["properties"]
            print(f"      - {p['osm_url']}  {p['area_ha']:>8} ha  {p['osm_name']!r}")

        best = select(feats, lat, lon)
        if best:
            sel = strip_private(best)
            sel["properties"].update(
                {"facility_id": fid, "name": r["name"],
                 "perimeter_status": "candidate_from_osm_needs_visual_check"}
            )
            selected.append(sel)
            print(f"    ales: {sel['properties']['osm_url']} ({sel['properties']['area_ha']} ha)")
        else:
            print("    NICIUN poligon nu conține punctul -> desenează perimetrul manual.")
        all_candidates += [strip_private(x) for x in feats]
        time.sleep(2)  # politețe față de serverul public Overpass

    attribution = "© OpenStreetMap contributors, ODbL 1.0"
    processed = {r["facility_id"] for r in rows}
    for path, feats in ((OUT_CANDIDATES, all_candidates), (OUT_SELECTED, selected)):
        # Păstrăm fabricile care NU au fost procesate acum (ex. la rularea cu --only).
        if path.exists():
            old = json.loads(path.read_text(encoding="utf-8")).get("features", [])
            kept = [f for f in old if f.get("properties", {}).get("facility_id") not in processed]
            feats = kept + feats
        path.write_text(
            json.dumps({"type": "FeatureCollection", "attribution": attribution,
                        "features": feats}, indent=2, ensure_ascii=False) + "\n",
            encoding="utf-8",
        )
        print(f"Scris: {path.relative_to(REPO_ROOT)} ({len(feats)} features)")


if __name__ == "__main__":
    main()