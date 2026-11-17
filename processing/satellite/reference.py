"""
RH-10.1 – RH-10.4 — Zona de referință și anomalia termică pe o singură scenă.

Zona de referință a unei fabrici = un INEL în jurul conturului ei:
    între INNER_M și OUTER_M de marginea fabricii,
    MINUS toate fabricile-pilot (lărgite cu NEIGHBOUR_BUFFER_M),
    fără apă permanentă (ESA WorldCover clasa 80).

Două referințe, din ACEEAȘI scenă Landsat ca fabrica:
    "built"  (principală) – doar celule de 100 m cu >= BUILT_MIN_FRACTION zonă construită
                            (ESA WorldCover clasa 50): acoperișuri, drumuri, sate.
    "land"   (secundară)  – tot terenul din inel (inclusiv câmpuri).

Anomalia unei observații = mediana fabricii − mediana referinței (°C).

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.reference --project heatharvest-514719
    python -m processing.satellite.reference --project heatharvest-514719 --date 2024-07-17
"""

from __future__ import annotations

import argparse
import json
import os
import sys
from datetime import date, timedelta

import ee

from processing.satellite.ee_check import init_ee
from processing.satellite.facility_io import PILOT_DIR, REPO_ROOT, load_pilot_facility
from processing.satellite.landsat import add_lst_celsius, landsat_collection
from processing.satellite.stats import (
    NEIGHBOUR_BUFFER_M, SCALE_M, _features, build_aoi, format_stats, scene_stats,
)

INNER_M = 500               # inelul începe la 500 m de fabrică (evităm „scurgerea" căldurii)
OUTER_M = 2000              # și se termină la 2 km
BUILT_MIN_FRACTION = 0.5    # celula de 100 m e „construită" dacă >= 50% e clasa 50
THERMAL_GRID_M = 100        # rezoluția nativă a benzii termice
GRID_CRS = "EPSG:32635"     # UTM 35N — zona UTM a regiunii Ploiești
WORLDCOVER_ID = "ESA/WorldCover/v200"
WORLDCOVER_CLASSES = {
    10: "copaci", 20: "arbuști", 30: "pajiște", 40: "teren agricol", 50: "construit",
    60: "teren gol", 70: "zăpadă/gheață", 80: "apă", 90: "zonă umedă",
    95: "mangrove", 100: "mușchi/licheni",
}
AOI_DIR = PILOT_DIR / "aoi"


# ---------------------------------------------------------------- zona de referință

def build_reference_ring(facility_id: str,
                         inner_m: float = INNER_M,
                         outer_m: float = OUTER_M,
                         neighbour_buffer_m: float = NEIGHBOUR_BUFFER_M) -> tuple[ee.Geometry, dict]:
    feats = _features()
    own = [f for f in feats if f["properties"].get("facility_id") == facility_id]
    if not own:
        raise ValueError(f"{facility_id} nu are contur în perimeters.geojson")
    perimeter = ee.Geometry(own[0]["geometry"])

    ring = perimeter.buffer(outer_m, 1).difference(perimeter.buffer(inner_m, 1), 1)
    excluded = []
    for f in feats:
        fid = f["properties"].get("facility_id")
        if fid == facility_id:
            continue
        other = ee.Geometry(f["geometry"]).buffer(neighbour_buffer_m, 1)
        if ring.intersects(other, 1).getInfo():
            ring = ring.difference(other, 1)
            excluded.append(fid)

    info = {
        "facility_id": facility_id,
        "inner_m": inner_m,
        "outer_m": outer_m,
        "neighbour_buffer_m": neighbour_buffer_m,
        "excluded_pilot_facilities": excluded,
        "ring_area_ha": round(ring.area(1).getInfo() / 1e4, 1),
    }
    return ring, info


def reference_masks() -> dict[str, ee.Image]:
    """Măști 0/1 pentru cele două referințe, pe grila termică de 100 m."""
    wc = ee.ImageCollection(WORLDCOVER_ID).first().select("Map")
    proj = ee.Projection(GRID_CRS).atScale(THERMAL_GRID_M)
    built_frac = (wc.eq(50).reduceResolution(ee.Reducer.mean(), maxPixels=1024)
                  .reproject(proj).rename("built_frac"))
    water_frac = (wc.eq(80).reduceResolution(ee.Reducer.mean(), maxPixels=1024)
                  .reproject(proj))
    return {
        "built": built_frac.gte(BUILT_MIN_FRACTION).rename("m"),
        "land": water_frac.lt(0.5).rename("m"),
        "built_frac": built_frac,
    }


def ring_composition(ring: ee.Geometry) -> dict[str, float]:
    """Suprafața (ha) fiecărei clase WorldCover din inel, la 10 m."""
    wc = ee.ImageCollection(WORLDCOVER_ID).first().select("Map")
    res = (ee.Image.pixelArea().addBands(wc)
           .reduceRegion(ee.Reducer.sum().group(groupField=1, groupName="cls"),
                         ring, scale=10, maxPixels=1e10).getInfo())
    return {WORLDCOVER_CLASSES.get(g["cls"], str(g["cls"])): round(g["sum"] / 1e4, 1)
            for g in res["groups"]}


def save_reference_geojson(ring: ee.Geometry, info: dict, masks: dict) -> list[str]:
    """Salvează inelul și celulele „construite" (vectori) pentru verificare vizuală."""
    AOI_DIR.mkdir(parents=True, exist_ok=True)
    fid = info["facility_id"]
    attribution = "Derived from © OpenStreetMap contributors (ODbL) and ESA WorldCover 2021 (CC BY 4.0)"

    ring_path = AOI_DIR / f"{fid}_reference_ring.geojson"
    ring_path.write_text(json.dumps(
        {"type": "FeatureCollection", "attribution": attribution,
         "features": [{"type": "Feature", "geometry": ring.getInfo(), "properties": info}]},
        indent=2, ensure_ascii=False) + "\n", encoding="utf-8")

    built_vec = (masks["built"].selfMask()
                 .reduceToVectors(geometry=ring, crs=GRID_CRS, scale=THERMAL_GRID_M,
                                  geometryType="polygon", eightConnected=False,
                                  maxPixels=1e9)
                 .map(lambda f: ee.Feature(f.geometry().intersection(ring, 1))))
    built_path = AOI_DIR / f"{fid}_reference_built.geojson"
    built_fc = built_vec.getInfo()
    for f in built_fc["features"]:
        f["properties"] = {"facility_id": fid, "reference": "built"}
    built_fc["attribution"] = attribution
    built_path.write_text(json.dumps(built_fc, ensure_ascii=False) + "\n", encoding="utf-8")
    return [str(p.relative_to(REPO_ROOT)) for p in (ring_path, built_path)]


# ---------------------------------------------------------------- statistici referință

def reference_stats(img: ee.Image, ring: ee.Geometry, mask: ee.Image) -> ee.Dictionary:
    """Mediana, p90 și media LST pe pixelii curați din inel care trec de mască + numărători."""
    lst = img.select("LST_C").updateMask(mask)
    temps = lst.reduceRegion(
        ee.Reducer.percentile([50, 90, 99]).combine(ee.Reducer.mean(), "", True),
        ring, SCALE_M, maxPixels=1e9)
    counts = (ee.Image.cat([lst.rename("valid"), mask.selfMask().rename("total")])
              .reduceRegion(ee.Reducer.count(), ring, SCALE_M, maxPixels=1e9))
    return temps.combine(counts)


def format_reference(raw: dict) -> dict:
    total = raw.get("total") or 0
    valid = raw.get("valid") or 0
    if valid > total:
        raise ValueError(f"referință: valizi ({valid}) > total ({total})")
    r = lambda k: None if raw.get(k) is None else round(raw[k], 2)  # noqa: E731
    return {
        "pixels_total": int(total),
        "pixels_valid": int(valid),
        "valid_fraction": round(valid / total, 3) if total else 0.0,
        "lst_median_c": r("LST_C_p50"),
        "lst_p90_c": r("LST_C_p90"),
        "lst_p99_c": r("LST_C_p99"),
        "lst_mean_c": r("LST_C_mean"),
    }


def facility_hot_stats(img: ee.Image, aoi: ee.Geometry, threshold_c: float) -> dict:
    """p90/p99 ale fabricii + fracția pixelilor curați ai fabricii mai calzi decât threshold_c."""
    lst = img.select("LST_C")
    res = (lst.reduceRegion(ee.Reducer.percentile([90, 99]), aoi, SCALE_M, maxPixels=1e9)
           .combine(lst.gt(threshold_c).rename("hot")
                    .reduceRegion(ee.Reducer.mean(), aoi, SCALE_M, maxPixels=1e9))
           .getInfo())
    return {
        "lst_p90_c": res.get("LST_C_p90"),
        "lst_p99_c": res.get("LST_C_p99"),
        "hot_fraction": res.get("hot"),
    }


SEASONS = {12: "iarnă", 1: "iarnă", 2: "iarnă", 3: "primăvară", 4: "primăvară",
           5: "primăvară", 6: "vară", 7: "vară", 8: "vară", 9: "toamnă",
           10: "toamnă", 11: "toamnă"}


def pick_season_dates(facility_id: str, year: str = "all") -> list[str]:
    """Din rezultatele RH-9, cea mai senină observație 'good' din fiecare anotimp
    al fiecărui an (year='all') sau al unui singur an (ex. year='2024')."""
    import csv
    path = PILOT_DIR / "landsat" / f"{facility_id}_observations.csv"
    if not path.exists():
        raise FileNotFoundError(f"Lipsește {path} — rulează întâi run_pipeline (RH-9).")
    best: dict[str, dict] = {}
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["quality_flag"] != "good":
                continue
            if year != "all" and not r["date"].startswith(year):
                continue
            key = (r["date"][:4], SEASONS[int(r["date"][5:7])])
            if key not in best or float(r["valid_fraction"]) > float(best[key]["valid_fraction"]):
                best[key] = r
    return sorted(r["date"] for r in best.values())


# ---------------------------------------------------------------- test

def main() -> None:
    ap = argparse.ArgumentParser(description="RH-10.1: zona de referință (+ test pe o scenă)")
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"))
    ap.add_argument("--facility", default="plo_001")
    ap.add_argument("--date", nargs="*", default=[],
                    help="opțional: una sau mai multe zile pe care se calculează anomalia")
    ap.add_argument("--seasons", action="store_true",
                    help="alege automat cea mai senină zi din fiecare anotimp 2024 (din RH-9)")
    ap.add_argument("--quiet", action="store_true", help="nu mai afișa compoziția inelului")
    args = ap.parse_args()
    if not args.project:
        print("EROARE: lipsește --project")
        sys.exit(1)

    init_ee(args.project)
    pf = load_pilot_facility(args.facility)
    ring, info = build_reference_ring(args.facility)
    masks = reference_masks()

    print(f"\n=== Referință pentru {pf.facility.facility_id} — {pf.facility.name} ===")
    print(f"Inel: {info['inner_m']:.0f}–{info['outer_m']:.0f} m de la contur, "
          f"{info['ring_area_ha']} ha")
    print(f"Fabrici-pilot scoase din inel: {info['excluded_pilot_facilities'] or 'niciuna'} "
          f"(+{info['neighbour_buffer_m']} m)")

    if not args.quiet:
        comp = ring_composition(ring)
        total = sum(comp.values())
        print("\nCe e în inel (ESA WorldCover 2021, 10 m):")
        for name, ha in sorted(comp.items(), key=lambda kv: -kv[1]):
            print(f"  {name:16s} {ha:8.1f} ha  ({100 * ha / total:4.1f}%)")

        built_ha = (masks["built"].selfMask().multiply(ee.Image.pixelArea())
                    .reduceRegion(ee.Reducer.sum(), ring, THERMAL_GRID_M,
                                  crs=GRID_CRS, maxPixels=1e9).getInfo().get("m") or 0) / 1e4
        print(f"\nReferința 'built' (celule de 100 m cu >= {BUILT_MIN_FRACTION:.0%} construit): "
              f"{built_ha:.1f} ha ≈ {built_ha:.0f} pixeli termici")
        if built_ha < 20:
            print("  ! sub 20 ha construit — referința 'built' va fi instabilă")

        for p in save_reference_geojson(ring, info, masks):
            print(f"Salvat: {p}")

    dates = list(args.date)
    if args.seasons:
        dates += pick_season_dates(args.facility)
    dates = sorted(set(dates))
    if not dates:
        return

    # --- test: fabrică vs. referința 'built' — p90, p99 și procentul de pixeli fierbinți
    aoi, _ = build_aoi(args.facility)
    print(f"\nComparație pe {len(dates)} zile (°C). Anomalie = fabrică − sate ('built').")
    print("hot% = procent din fabrică mai cald decât cel mai cald 1% din sate (așteptat ~1% fără sursă proprie)")
    print(f"{'data':10s} {'anot.':9s} {'sat':3s} | {'FABRICĂ':^13s} | {'SATE built':^13s} |"
          f" {'anomalie':^15s} | {'hot%':>6s}")
    print(f"{'':10s} {'':9s} {'':3s} | {'p90':>6s} {'p99':>6s} | {'p90':>6s} {'p99':>6s} |"
          f" {'p90':>7s} {'p99':>7s} |")
    for d in dates:
        next_day = (date.fromisoformat(d) + timedelta(days=1)).isoformat()
        coll = landsat_collection(aoi, d, next_day)
        if coll.size().getInfo() == 0:
            print(f"{d:10s} — nicio scenă")
            continue
        img = add_lst_celsius(ee.Image(coll.first()))
        sensor = img.get("SENSOR").getInfo().replace("LANDSAT_", "L")
        season = SEASONS[int(d[5:7])]
        rb = format_reference(reference_stats(img, ring, masks["built"]).getInfo())
        if rb["lst_p99_c"] is None:
            print(f"{d:10s} {season:9s} {sensor:3s} | referință acoperită de nori")
            continue
        fac = facility_hot_stats(img, aoi, rb["lst_p99_c"])
        if fac["lst_p90_c"] is None:
            print(f"{d:10s} {season:9s} {sensor:3s} | fabrică acoperită de nori")
            continue
        print(f"{d:10s} {season:9s} {sensor:3s} |"
              f" {fac['lst_p90_c']:6.1f} {fac['lst_p99_c']:6.1f} |"
              f" {rb['lst_p90_c']:6.1f} {rb['lst_p99_c']:6.1f} |"
              f" {fac['lst_p90_c'] - rb['lst_p90_c']:+7.2f} {fac['lst_p99_c'] - rb['lst_p99_c']:+7.2f} |"
              f" {100 * fac['hot_fraction']:5.1f}%")


if __name__ == "__main__":
    main()