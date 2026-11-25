"""
RH-33.1 — Sentinel-2 snapshots for visual review of the pilot facilities.

For each pilot facility it builds a cloud-free summer composite from
Sentinel-2 L2A (COPERNICUS/S2_SR_HARMONIZED, 10 m), masks clouds with
Cloud Score+, draws our geometries on top and saves a small JPG:

    red     = facility perimeter (data/pilot/perimeters.geojson; OSM, or digitized for plo_005)
    magenta = RH-33 exclusion areas (data/pilot/aoi/exclusions.geojson), if any
    yellow  = Landsat AOI used in RH-10 (data/pilot/aoi/<id>_aoi.geojson), if any
    cyan    = reference ring 500–2000 m (data/pilot/aoi/<id>_reference_ring.geojson), if any
    white   = facility point (data/pilot/facilities.csv)

Two products per year:
    rgb   — natural colour (B4, B3, B2): what the eye sees
    swir  — false colour (B12, B8, B4): bare soil, roofs and PV panels stand out
            from vegetation. It is still reflected sunlight, NOT temperature.

Sentinel-2 is an optical sensor: these images are spatial context, not heat measurements.

Run (from the repository root):
    python -m processing.sentinel2.s2_snapshots --project heatharvest-514719
    python -m processing.sentinel2.s2_snapshots --project heatharvest-514719 --facility plo_001 --years 2023 2026
"""
from __future__ import annotations

import argparse
import csv
import json
import os
import sys
import urllib.request
from pathlib import Path

import ee

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT_DIR = REPO_ROOT / "data" / "pilot"
FACILITIES_CSV = PILOT_DIR / "facilities.csv"
PERIMETERS = PILOT_DIR / "perimeters.geojson"
AOI_DIR = PILOT_DIR / "aoi"
EXCLUSIONS = AOI_DIR / "exclusions.geojson"
OUT_DIR = PILOT_DIR / "sentinel2" / "previews"

S2_ID = "COPERNICUS/S2_SR_HARMONIZED"
CS_PLUS_ID = "GOOGLE/CLOUD_SCORE_PLUS/V1/S2_HARMONIZED"
CLEAR_THRESHOLD = 0.60          # cs_cdf >= 0.60 -> pixel considered clear (Google's recommended range 0.5–0.65)
SEASON = ("06-01", "08-31")     # summer: lowest cloud cover, full vegetation contrast
VIEW_RADIUS_M = 2500            # covers the reference ring (2 km) with a margin
THUMB_PX = 1024

PRODUCTS = {
    "rgb": {"bands": ["B4", "B3", "B2"], "min": 0, "max": 3000, "gamma": 1.3},
    "swir": {"bands": ["B12", "B8", "B4"], "min": 0, "max": [4000, 5000, 3000]},
}
COLORS = {"perimeter": "ff0000", "aoi": "ffff00", "ring": "00ffff", "point": "ffffff",
          "exclusion": "ff00ff"}


def init_ee(project: str | None) -> None:
    if not project:
        sys.exit("Lipsește --project (ex. --project heatharvest-514719)")
    try:
        ee.Initialize(project=project)
    except Exception as exc:  # noqa: BLE001
        sys.exit(f"Nu m-am putut conecta la Earth Engine: {exc}\n"
                 "Rulează o dată:  earthengine authenticate")


def read_facilities() -> dict[str, dict]:
    with FACILITIES_CSV.open(encoding="utf-8", newline="") as f:
        return {r["facility_id"]: r for r in csv.DictReader(f)}


def read_features(path: Path, facility_id: str | None = None) -> list[dict]:
    if not path.exists():
        return []
    feats = json.loads(path.read_text(encoding="utf-8")).get("features", [])
    if facility_id is not None:
        feats = [f for f in feats if f.get("properties", {}).get("facility_id") == facility_id]
    return feats


def to_fc(features: list[dict]) -> ee.FeatureCollection:
    return ee.FeatureCollection([ee.Feature(ee.Geometry(f["geometry"]), {}) for f in features])


def summer_composite(region: ee.Geometry, year: int) -> tuple[ee.Image, int]:
    start, end = f"{year}-{SEASON[0]}", f"{year}-{SEASON[1]}"
    s2 = ee.ImageCollection(S2_ID).filterBounds(region).filterDate(start, end)
    cs = ee.ImageCollection(CS_PLUS_ID).filterBounds(region).filterDate(start, end)
    linked = s2.linkCollection(cs, ["cs_cdf"])
    clear = linked.map(lambda img: img.updateMask(img.select("cs_cdf").gte(CLEAR_THRESHOLD)))
    n_scenes = s2.size().getInfo()
    return clear.median(), n_scenes


def overlay(fc: ee.FeatureCollection, color: str, width: int = 2) -> ee.Image:
    return fc.style(color=color, fillColor="00000000", width=width)


def render(facility_id: str, row: dict, year: int, region: ee.Geometry) -> list[Path]:
    composite, n_scenes = summer_composite(region, year)
    if n_scenes == 0:
        print(f"  {year}: nicio scenă Sentinel-2 — sar peste")
        return []

    layers = []
    perim = read_features(PERIMETERS, facility_id)
    aoi = read_features(AOI_DIR / f"{facility_id}_aoi.geojson")
    ring = read_features(AOI_DIR / f"{facility_id}_reference_ring.geojson")
    if ring:
        layers.append(overlay(to_fc(ring), COLORS["ring"], 1))
    if perim:
        layers.append(overlay(to_fc(perim), COLORS["perimeter"], 2))
    if aoi:
        layers.append(overlay(to_fc(aoi), COLORS["aoi"], 2))
    excl = read_features(EXCLUSIONS, facility_id)
    if excl:
        layers.append(overlay(to_fc(excl), COLORS["exclusion"], 2))
    point = ee.Geometry.Point(float(row["longitude"]), float(row["latitude"]))
    layers.append(ee.FeatureCollection([ee.Feature(point.buffer(25))])
                  .style(color=COLORS["point"], fillColor=COLORS["point"], width=1))

    written = []
    for name, vis in PRODUCTS.items():
        img = composite.visualize(**vis)
        for layer in layers:
            img = img.blend(layer)
        url = img.getThumbURL({"region": region, "dimensions": THUMB_PX, "format": "jpg"})
        out = OUT_DIR / f"{facility_id}_{year}_{name}.jpg"
        with urllib.request.urlopen(url, timeout=180) as resp:
            out.write_bytes(resp.read())
        written.append(out)
    print(f"  {year}: {n_scenes} scene în {SEASON[0]}..{SEASON[1]} -> "
          + ", ".join(p.name for p in written))
    return written


def main() -> None:
    ap = argparse.ArgumentParser(description="RH-33.1 Sentinel-2 snapshots")
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"))
    ap.add_argument("--facility", nargs="*", help="ex. plo_001 plo_004 (implicit: toate)")
    ap.add_argument("--years", nargs="*", type=int, default=[2023, 2026],
                    help="ani de comparat (implicit 2023 = începutul analizei Landsat, 2026 = acum)")
    args = ap.parse_args()

    init_ee(args.project)
    facilities = read_facilities()
    ids = args.facility or sorted(facilities)
    unknown = [i for i in ids if i not in facilities]
    if unknown:
        sys.exit(f"ID-uri necunoscute: {unknown}. Disponibile: {sorted(facilities)}")

    OUT_DIR.mkdir(parents=True, exist_ok=True)
    for fid in ids:
        row = facilities[fid]
        has = [n for n, p in (("perimetru", read_features(PERIMETERS, fid)),
                              ("AOI", read_features(AOI_DIR / f"{fid}_aoi.geojson")),
                              ("inel", read_features(AOI_DIR / f"{fid}_reference_ring.geojson"))) if p]
        print(f"\n{fid} — {row['name']}  (straturi: {', '.join(has) or 'doar punctul'})")
        region = ee.Geometry.Point(float(row["longitude"]), float(row["latitude"])) \
            .buffer(VIEW_RADIUS_M).bounds()
        for year in args.years:
            render(fid, row, year, region)

    print(f"\nImagini în: {OUT_DIR.relative_to(REPO_ROOT)}")
    print("Legendă: roșu = perimetru, galben = AOI Landsat, cyan = inel de referință, "
          "mov = zone excluse (RH-33), alb = punct")


if __name__ == "__main__":
    main()
