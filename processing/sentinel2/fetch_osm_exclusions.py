"""
RH-33.3a — Candidate EXCLUSION areas inside the pilot perimeters, from OpenStreetMap.

Some surfaces inside a facility get hot in the sun for reasons unrelated to the
industrial process, and Landsat cannot tell them apart from process heat:

    solar   — photovoltaic panels (50–65 °C in summer sun)
    water   — lagoons / basins / ponds (e.g. acid-tar lagoons at Vega: black, absorb sunlight)

This script asks Overpass for such polygons in the area of data/pilot/perimeters.geojson
and keeps those whose centre lies inside a pilot perimeter. They are CANDIDATES only:
each must be checked visually (Sentinel-2 previews / Google satellite) before it is
removed from a Landsat AOI.

Output: data/pilot/aoi/exclusion_candidates_osm.geojson
Data © OpenStreetMap contributors, ODbL 1.0.

Run (from the repository root):
    python -m processing.sentinel2.fetch_osm_exclusions
    python -m processing.sentinel2.fetch_osm_exclusions --refresh     # ignore the local cache
"""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from processing.consumers.fetch_osm_consumers import cache_path, CACHE_DIR, overpass
from processing.pilot.fetch_osm_perimeters import element_to_feature, point_in_ring, ring_area_ha

REPO_ROOT = Path(__file__).resolve().parents[2]
PERIMETERS = REPO_ROOT / "data" / "pilot" / "perimeters.geojson"
OUT = REPO_ROOT / "data" / "pilot" / "aoi" / "exclusion_candidates_osm.geojson"
PAD_DEG = 0.003  # ~300 m around the perimeters

QUERIES = {
    "solar": ['nwr["generator:source"="solar"]', 'nwr["plant:source"="solar"]'],
    "water": ['nwr["natural"="water"]', 'nwr["landuse"="basin"]', 'nwr["water"]'],
}


def perimeters() -> list[dict]:
    feats = json.loads(PERIMETERS.read_text(encoding="utf-8"))["features"]
    out = []
    for f in feats:
        g = f["geometry"]
        rings = [g["coordinates"][0]] if g["type"] == "Polygon" else [p[0] for p in g["coordinates"]]
        out.append({"facility_id": f["properties"]["facility_id"], "rings": rings,
                    "area_ha": sum(ring_area_ha(r) for r in rings)})
    # smallest first: an object inside CET 2 Brazi (plo_002) is also inside Petrobrazi (plo_001);
    # it belongs to the most specific perimeter.
    return sorted(out, key=lambda p: p["area_ha"])


def bbox(perims: list[dict]) -> tuple[float, float, float, float]:
    pts = [p for f in perims for r in f["rings"] for p in r]
    lons, lats = [p[0] for p in pts], [p[1] for p in pts]
    return (min(lats) - PAD_DEG, min(lons) - PAD_DEG, max(lats) + PAD_DEG, max(lons) + PAD_DEG)


def fetch(category: str, filters: list[str], bb: tuple, refresh: bool) -> list[dict]:
    s, w, n, e = (f"{v:.5f}" for v in bb)
    body = "\n".join(f"  {flt}({s},{w},{n},{e});" for flt in filters)
    query = f"[out:json][timeout:90];\n(\n{body}\n);\nout tags geom;"
    cp = cache_path(query)
    if cp.exists() and not refresh:
        data = json.loads(cp.read_text(encoding="utf-8"))
        print(f"  {category:38s} {len(data.get('elements', []))} obiecte (din cache)")
    else:
        data = overpass(query)
        if data.get("remark"):
            raise RuntimeError(f"răspuns incomplet Overpass: {data['remark']}")
        CACHE_DIR.mkdir(exist_ok=True)
        cp.write_text(json.dumps(data), encoding="utf-8")
        print(f"  {category:38s} {len(data.get('elements', []))} obiecte")
    return data.get("elements", [])


def centroid(ring: list[list[float]]) -> tuple[float, float]:
    pts = ring[:-1] if ring[0] == ring[-1] else ring
    return sum(p[0] for p in pts) / len(pts), sum(p[1] for p in pts) / len(pts)


def main() -> None:
    ap = argparse.ArgumentParser(description="RH-33.3a OSM exclusion candidates")
    ap.add_argument("--refresh", action="store_true")
    args = ap.parse_args()

    perims = perimeters()
    bb = bbox(perims)
    print(f"Caut panouri solare și bazine în zona perimetrelor {tuple(round(v, 4) for v in bb)}")

    features, seen, failed = [], set(), []
    for category, filters in QUERIES.items():
        elements = []
        for p in perims:                       # one small query per facility and filter
            pb = bbox([p])
            for flt in filters:
                try:
                    elements += fetch(f"{p['facility_id']} {flt}", [flt], pb, args.refresh)
                except RuntimeError as exc:
                    failed.append(f"{p['facility_id']} {flt}")
                    print(f"      EȘUAT: {exc}")
        for el in elements:
            key = (el["type"], el["id"])
            if key in seen:
                continue
            feat = element_to_feature(el)          # nodes (single panels) are skipped
            if feat is None:
                continue
            rings = feat["properties"].pop("_rings")
            lon, lat = centroid(rings[0])
            inside = [p["facility_id"] for p in perims
                      if any(point_in_ring(lon, lat, r) for r in p["rings"])]
            if not inside:
                continue
            seen.add(key)
            feat["properties"].update({"category": category, "facility_id": inside[0],
                                       "status": "candidate_needs_visual_check"})
            features.append(feat)

    features.sort(key=lambda f: (f["properties"]["facility_id"], f["properties"]["category"],
                                 -f["properties"]["area_ha"]))
    OUT.write_text(json.dumps({"type": "FeatureCollection",
                               "attribution": "© OpenStreetMap contributors, ODbL 1.0",
                               "failed_queries": failed,
                               "features": features}, ensure_ascii=False, indent=2) + "\n",
                   encoding="utf-8")

    print("\nPe fabrici (doar obiecte cu centrul în perimetru):")
    for p in sorted(perims, key=lambda p: p["facility_id"]):
        fid = p["facility_id"]
        mine = [f["properties"] for f in features if f["properties"]["facility_id"] == fid]
        if not mine:
            gaps = any(q.startswith(fid + " ") for q in failed)
            print(f"  {fid}: " + ("NECUNOSCUT (cereri eșuate)" if gaps else "nimic în OSM"))
            continue
        for cat in QUERIES:
            sel = [m for m in mine if m["category"] == cat]
            if sel:
                print(f"  {fid}  {cat:6s} {len(sel):3d} poligoane, {sum(m['area_ha'] for m in sel):6.2f} ha  "
                      f"(cel mai mare: {max(sel, key=lambda m: m['area_ha'])['osm_url']})")
    if failed:
        print(f"\n! {len(failed)} cereri au eșuat (servere Overpass aglomerate): {failed}")
        print("  Rezultatul e INCOMPLET. Rulează din nou peste câteva minute — cererile reușite vin din cache.")
    print(f"\nScris: {OUT.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()
