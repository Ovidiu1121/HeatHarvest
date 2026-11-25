"""
RH-9.5 — Zona de analiză (AOI) și statisticile de temperatură pentru o scenă.

Zona de analiză a unei fabrici =
    conturul ei din data/pilot/perimeters.geojson
    MINUS conturul fabricilor-pilot vecine, lărgit cu NEIGHBOUR_BUFFER_M
    MICȘORAT spre interior cu EDGE_BUFFER_M

De ce:
  * Pixelul termic Landsat are ~100 m nativ (livrat pe grilă de 30 m), deci un pixel
    de lângă o margine „vede" și ce e dincolo de ea. Scoatem o bandă de siguranță.
  * Petrom Brazi (plo_002) e ÎN conturul OSM al rafinăriei -> trebuie scăzută.

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.stats --project heatharvest-514719 --date 2024-02-01
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, timedelta

import ee

from processing.satellite.ee_check import init_ee
from processing.satellite.facility_io import PERIMETERS_GEOJSON, PILOT_DIR, load_pilot_facility
from processing.satellite.landsat import add_lst_celsius, landsat_collection

EDGE_BUFFER_M = 50          # bandă scoasă de pe marginea interioară a fabricii
NEIGHBOUR_BUFFER_M = 100    # bandă de siguranță în jurul fabricilor vecine
SCALE_M = 30                # grila produsului Landsat C2 L2
MIN_VALID_FRACTION = 0.5    # sub acest procent de pixeli curați, observația e „slabă"
AOI_DIR = PILOT_DIR / "aoi"
EXCLUSIONS_GEOJSON = AOI_DIR / "exclusions.geojson"   # RH-33: suprafețe calde ne-industriale
EXCLUSION_BUFFER_M = 50     # aceeași bandă ca marginea: pixelul termic nativ are 100 m


# ---------------------------------------------------------------- zona de analiză

def _features() -> list[dict]:
    if not PERIMETERS_GEOJSON.exists():
        raise FileNotFoundError("Lipsește data/pilot/perimeters.geojson (rulează fetch_osm_perimeters.py)")
    return json.loads(PERIMETERS_GEOJSON.read_text(encoding="utf-8"))["features"]


def build_aoi(facility_id: str,
              edge_buffer_m: float = EDGE_BUFFER_M,
              neighbour_buffer_m: float = NEIGHBOUR_BUFFER_M,
              use_exclusions: bool = True) -> tuple[ee.Geometry, dict]:
    """Întoarce (geometria AOI în Earth Engine, informații despre construcție)."""
    feats = _features()
    own = [f for f in feats if f["properties"].get("facility_id") == facility_id]
    if not own:
        raise ValueError(f"{facility_id} nu are contur în perimeters.geojson")
    perimeter = ee.Geometry(own[0]["geometry"])

    aoi = perimeter
    excluded, inside_of = [], []
    for f in feats:
        other_id = f["properties"].get("facility_id")
        if other_id == facility_id:
            continue
        other = ee.Geometry(f["geometry"])
        # RH-41: o fabrică poate fi ÎN INTERIORUL alteia (CCPP Brazi, plo_002, e în incinta
        # Petrobrazi). Nu scădem „părintele” — altfel AOI-ul ar fi gol; notăm contaminarea.
        if perimeter.containedIn(other, 1).getInfo():
            inside_of.append(other_id)
            continue
        neighbour = other.buffer(neighbour_buffer_m, 1)
        if perimeter.intersects(neighbour, 1).getInfo():
            aoi = aoi.difference(neighbour, 1)
            excluded.append(other_id)

    # RH-33: scoatem suprafețele care se încălzesc la soare din alte motive decât procesul
    # (panouri fotovoltaice, batale) — vezi data/pilot/aoi/exclusions.geojson
    excluded_areas = []
    if use_exclusions and EXCLUSIONS_GEOJSON.exists():
        ex = json.loads(EXCLUSIONS_GEOJSON.read_text(encoding="utf-8")).get("features", [])
        for f in ex:
            p = f.get("properties", {})
            if p.get("facility_id") != facility_id:
                continue
            aoi = aoi.difference(ee.Geometry(f["geometry"]).buffer(EXCLUSION_BUFFER_M, 1), 1)
            excluded_areas.append({"category": p.get("category"), "area_ha": p.get("area_ha"),
                                   "source": p.get("source")})

    if edge_buffer_m:
        aoi = aoi.buffer(-edge_buffer_m, 1)

    info = {
        "facility_id": facility_id,
        "perimeter_source": (own[0]["properties"].get("osm_url")
                             or own[0]["properties"].get("perimeter_status")),
        "perimeter_area_ha": round(perimeter.area(1).getInfo() / 1e4, 1),
        "aoi_area_ha": round(aoi.area(1).getInfo() / 1e4, 1),
        "excluded_neighbours": excluded,
        "inside_perimeter_of": inside_of,
        "edge_buffer_m": edge_buffer_m,
        "neighbour_buffer_m": neighbour_buffer_m,
        "excluded_areas": excluded_areas,
        "exclusion_buffer_m": EXCLUSION_BUFFER_M if excluded_areas else None,
    }
    return aoi, info


def save_aoi_geojson(aoi: ee.Geometry, info: dict) -> str:
    """Salvează AOI ca GeoJSON mic, ca să poată fi verificat în geojson.io."""
    AOI_DIR.mkdir(parents=True, exist_ok=True)
    path = AOI_DIR / f"{info['facility_id']}_aoi.geojson"
    fc = {"type": "FeatureCollection",
          "attribution": "Derived from © OpenStreetMap contributors, ODbL 1.0",
          "features": [{"type": "Feature", "geometry": aoi.getInfo(), "properties": info}]}
    path.write_text(json.dumps(fc, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    return str(path.relative_to(PILOT_DIR.parents[1]))


# ---------------------------------------------------------------- statistici

def lst_reducer() -> ee.Reducer:
    """Media, percentilele 10/50/90, min/max și abaterea standard.
    (Funcție, nu constantă: Earth Engine trebuie să fie inițializat înainte.)"""
    return (
        ee.Reducer.mean()
        .combine(ee.Reducer.percentile([10, 50, 90]), "", True)
        .combine(ee.Reducer.minMax(), "", True)
        .combine(ee.Reducer.stdDev(), "", True)
    )


def scene_stats(img: ee.Image, aoi: ee.Geometry) -> ee.Dictionary:
    """Statistici LST pe AOI pentru o imagine trecută prin add_lst_celsius().
    Rezultatul e calculat pe serverul Earth Engine (nu se descarcă pixeli)."""
    lst = img.select("LST_C").reduceRegion(lst_reducer(), aoi, SCALE_M, maxPixels=1e9)
    unc = img.select("ST_UNC_K").reduceRegion(ee.Reducer.mean(), aoi, SCALE_M, maxPixels=1e9)
    # Ambele numărători în ACELAȘI apel, cu ACELAȘI reducer -> aceeași regulă de
    # includere a pixelilor de la margine (altfel valid poate ieși > total).
    #   'clear' are valoare (0/1) pe toți pixelii scenei -> total pixeli în AOI
    #   'LST_C' are valoare doar pe pixelii curați      -> pixeli valizi
    counts = img.select(["LST_C", "clear"]).reduceRegion(
        ee.Reducer.count(), aoi, SCALE_M, maxPixels=1e9)
    return lst.combine(unc).combine(counts)


def format_stats(raw: dict) -> dict:
    """Redenumește cheile Earth Engine în nume clare și calculează fracția validă."""
    total = raw.get("clear") or 0
    valid = raw.get("LST_C") or 0
    if valid > total:
        raise ValueError(f"pixeli valizi ({valid}) > total ({total}) — numărare inconsecventă")
    r = lambda k: None if raw.get(k) is None else round(raw[k], 2)  # noqa: E731
    return {
        "pixels_total": int(total),
        "pixels_valid": int(valid),
        "valid_fraction": round(valid / total, 3) if total else 0.0,
        "lst_mean_c": r("LST_C_mean"),
        "lst_median_c": r("LST_C_p50"),
        "lst_p10_c": r("LST_C_p10"),
        "lst_p90_c": r("LST_C_p90"),
        "lst_min_c": r("LST_C_min"),
        "lst_max_c": r("LST_C_max"),
        "lst_std_c": r("LST_C_stdDev"),
        "st_uncertainty_mean_k": r("ST_UNC_K"),
    }


# ---------------------------------------------------------------- test pe o scenă

def main() -> None:
    ap = argparse.ArgumentParser(description="RH-9.5: AOI + statistici pe o scenă")
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"))
    ap.add_argument("--facility", default="plo_001")
    ap.add_argument("--date", required=True)
    args = ap.parse_args()
    if not args.project:
        print("EROARE: lipsește --project")
        sys.exit(1)

    init_ee(args.project)
    pf = load_pilot_facility(args.facility)
    aoi, info = build_aoi(args.facility)
    saved = save_aoi_geojson(aoi, info)

    print(f"\n=== {pf.facility.facility_id} — {pf.facility.name} ===")
    print(f"Contur:              {info['perimeter_area_ha']} ha  ({info['perimeter_source']})")
    print(f"Vecini scăzuți:      {info['excluded_neighbours'] or 'niciunul'} "
          f"(+{info['neighbour_buffer_m']} m în jur)")
    print(f"Margine scoasă:      {info['edge_buffer_m']} m spre interior")
    print(f"Zona de analiză:     {info['aoi_area_ha']} ha  -> salvată în {saved}")
    print(f"  ≈ {info['aoi_area_ha'] * 1e4 / 900:.0f} pixeli de 30 m, dar doar "
          f"≈ {info['aoi_area_ha'] * 1e4 / 1e4:.0f} pixeli termici independenți (~100 m)")

    next_day = (date.fromisoformat(args.date) + timedelta(days=1)).isoformat()
    coll = landsat_collection(aoi, args.date, next_day)
    if coll.size().getInfo() == 0:
        print(f"\nNicio scenă pe {args.date}.")
        sys.exit(1)
    img = add_lst_celsius(ee.Image(coll.first()))
    scene_id = img.get("LANDSAT_PRODUCT_ID").getInfo()
    s = format_stats(scene_stats(img, aoi).getInfo())

    print(f"\nScena: {scene_id}")
    print(f"  pixeli în zonă: {s['pixels_total']}, curați: {s['pixels_valid']} "
          f"({100 * s['valid_fraction']:.1f}%)")
    if s["pixels_valid"] == 0:
        print("  Niciun pixel curat — observația nu se poate folosi.")
        return
    print(f"  medie   {s['lst_mean_c']:6.2f} °C     mediană {s['lst_median_c']:6.2f} °C")
    print(f"  p10     {s['lst_p10_c']:6.2f} °C     p90     {s['lst_p90_c']:6.2f} °C")
    print(f"  min     {s['lst_min_c']:6.2f} °C     max     {s['lst_max_c']:6.2f} °C")
    print(f"  abatere standard {s['lst_std_c']:.2f} °C, incertitudine USGS medie "
          f"±{s['st_uncertainty_mean_k']:.2f} K")
    if s["valid_fraction"] < MIN_VALID_FRACTION:
        print(f"  ! sub {MIN_VALID_FRACTION:.0%} pixeli curați -> observație slabă")


if __name__ == "__main__":
    main()