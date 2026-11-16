"""
RH-9.2 – RH-9.4 — Colecția Landsat, măștile de calitate și conversia în °C.

Funcțiile de aici sunt „cărămizi" refolosite de pașii următori (stats, pipeline).
Rularea directă face un TEST pe o singură scenă, ca să vezi ce face fiecare mască.

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.landsat --project heatharvest-514719 --date 2024-02-01
    python -m processing.satellite.landsat --project heatharvest-514719 --date 2024-01-16
"""

from __future__ import annotations

import argparse
import os
import sys
from datetime import date, timedelta

import ee

from processing.satellite.ee_check import init_ee
from processing.satellite.facility_io import load_pilot_facility

# ---------------------------------------------------------------- RH-9.2: colecții

COLLECTIONS = {
    "LANDSAT_8": "LANDSAT/LC08/C02/T1_L2",
    "LANDSAT_9": "LANDSAT/LC09/C02/T1_L2",
}
DEFAULT_START = "2023-01-01"

# ---------------------------------------------------------------- RH-9.4: conversie
# Factori oficiali USGS pentru Landsat Collection 2 Level 2, banda ST_B10:
#   T[K] = DN * 0.00341802 + 149.0
ST_SCALE = 0.00341802
ST_OFFSET = 149.0
KELVIN_TO_C = 273.15
ST_QA_SCALE = 0.01        # ST_QA = incertitudinea temperaturii, în Kelvin * 100

# ---------------------------------------------------------------- RH-9.3: măști
# Biții din banda QA_PIXEL (Collection 2). Un bit = 1 înseamnă „condiția e prezentă".
QA_BITS = {
    "fill": 0,            # pixel fără date
    "dilated_cloud": 1,   # margine de nor (nori „umflați" cu câțiva pixeli)
    "cirrus": 2,          # nori subțiri, înalți
    "cloud": 3,
    "cloud_shadow": 4,
    "snow": 5,
}
# Toate condițiile de mai sus fac pixelul NEUTILIZABIL pentru temperatură.
REJECT_FLAGS = list(QA_BITS)


def dn_to_celsius(dn: float) -> float:
    """Aceeași conversie, în Python simplu — folosită ca verificare încrucișată."""
    return dn * ST_SCALE + ST_OFFSET - KELVIN_TO_C


def landsat_collection(region: ee.Geometry, start: str, end: str) -> ee.ImageCollection:
    """L8 + L9 C2 L2 T1 care ating regiunea, cu proprietatea SENSOR adăugată."""
    parts = []
    for sensor, coll_id in COLLECTIONS.items():
        parts.append(
            ee.ImageCollection(coll_id)
            .filterBounds(region)
            .filterDate(start, end)
            .map(lambda img, s=sensor: img.set("SENSOR", s))
        )
    return parts[0].merge(parts[1]).sort("system:time_start")


def qa_flags(img: ee.Image) -> ee.Image:
    """O bandă 0/1 pentru fiecare condiție din QA_BITS."""
    qa = img.select("QA_PIXEL")
    return ee.Image.cat([
        qa.bitwiseAnd(1 << bit).neq(0).rename(name) for name, bit in QA_BITS.items()
    ])


def clear_mask(img: ee.Image) -> ee.Image:
    """1 = pixel bun pentru temperatură: niciun flag de respingere ȘI ST_B10 are valoare."""
    flags = qa_flags(img)
    bad = flags.select(REJECT_FLAGS).reduce(ee.Reducer.max())
    has_st = img.select("ST_B10").gt(0)        # 0 = fill în banda ST
    return bad.Not().And(has_st).rename("clear")


def add_lst_celsius(img: ee.Image) -> ee.Image:
    """Adaugă banda LST_C (temperatura suprafeței în °C), DOAR pe pixelii curați,
    și ST_UNC_K (incertitudinea în Kelvin)."""
    lst = (img.select("ST_B10").multiply(ST_SCALE).add(ST_OFFSET)
           .subtract(KELVIN_TO_C).rename("LST_C"))
    unc = img.select("ST_QA").multiply(ST_QA_SCALE).rename("ST_UNC_K")
    clear = clear_mask(img)
    return img.addBands([lst.updateMask(clear), unc.updateMask(clear), clear])


# ---------------------------------------------------------------- test pe o scenă

def _test_one_scene(project: str, facility_id: str, day: str, buffer_m: int) -> None:
    init_ee(project)
    pf = load_pilot_facility(facility_id)
    point = ee.Geometry.Point([pf.lon, pf.lat])
    # Zonă DOAR pentru acest test (cerc). Zona reală de analiză se alege în RH-9.5.
    test_zone = point.buffer(buffer_m)

    next_day = (date.fromisoformat(day) + timedelta(days=1)).isoformat()
    coll = landsat_collection(point, day, next_day)
    if coll.size().getInfo() == 0:
        print(f"Nicio scenă pe {day} peste {facility_id}. Alege o dată din lista ee_check.")
        sys.exit(1)

    img = add_lst_celsius(ee.Image(coll.first()))
    meta = img.toDictionary(["SENSOR", "LANDSAT_PRODUCT_ID", "CLOUD_COVER",
                             "WRS_PATH", "WRS_ROW"]).getInfo()
    print(f"\nScena: {meta['LANDSAT_PRODUCT_ID']}")
    print(f"  {meta['SENSOR']}, path/row {meta['WRS_PATH']}/{meta['WRS_ROW']}, "
          f"nori pe toată scena: {meta['CLOUD_COVER']}%")

    # --- RH-9.3: ce elimină fiecare mască în zona de test
    flags = qa_flags(img)
    counts = (flags.addBands(img.select("clear"))
              .addBands(img.select("ST_B10").gt(0).rename("has_st"))
              .addBands(ee.Image.constant(1).rename("total"))
              .reduceRegion(ee.Reducer.sum(), test_zone, scale=30, maxPixels=1e8)
              .getInfo())
    total = counts["total"]
    print(f"\nRH-9.3 — Măști în cercul de test ({buffer_m} m, pixeli de 30 m):")
    print(f"  pixeli în total:        {total:7.0f}")
    print(f"  cu valoare ST_B10:      {counts['has_st']:7.0f}")
    for name in REJECT_FLAGS:
        print(f"  marcați '{name}':{' ' * (16 - len(name))}{counts[name]:7.0f}")
    print(f"  => pixeli CURAȚI:       {counts['clear']:7.0f}  "
          f"({100 * counts['clear'] / total:.1f}%)")
    print("  (un pixel poate avea mai multe flaguri, deci sumele nu se adună exact)")

    # --- RH-9.4: conversia, verificată de două ori
    sample = (img.select(["ST_B10", "LST_C", "ST_UNC_K", "QA_PIXEL"])
              .reduceRegion(ee.Reducer.first(), point, scale=30).getInfo())
    print(f"\nRH-9.4 — Conversie la punctul fabricii ({pf.lat}, {pf.lon}):")
    dn = sample.get("ST_B10")
    if dn is None or sample.get("LST_C") is None:
        print(f"  pixelul de la punct e mascat (QA_PIXEL={sample.get('QA_PIXEL')}) — "
              "normal dacă e nor; încearcă altă dată.")
    else:
        print(f"  ST_B10 brut (DN):          {dn}")
        print(f"  °C calculat în Earth Engine: {sample['LST_C']:.2f}")
        print(f"  °C calculat în Python:       {dn_to_celsius(dn):.2f}   (trebuie să fie identic)")
        print(f"  incertitudine USGS:          ±{sample['ST_UNC_K']:.2f} K")

    # Context: cât de cald e restul cercului (doar pixeli curați)
    rng = (img.select("LST_C")
           .reduceRegion(ee.Reducer.minMax().combine(ee.Reducer.median(), "", True),
                         test_zone, scale=30, maxPixels=1e8).getInfo())
    if rng.get("LST_C_min") is not None:
        print(f"\nTemperaturi în cercul de test (doar pixeli curați): "
              f"min {rng['LST_C_min']:.1f} °C, mediană {rng['LST_C_median']:.1f} °C, "
              f"max {rng['LST_C_max']:.1f} °C")


def main() -> None:
    ap = argparse.ArgumentParser(description="RH-9.3/9.4: test măști + conversie pe o scenă")
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"))
    ap.add_argument("--facility", default="plo_001")
    ap.add_argument("--date", required=True, help="data scenei, ex. 2024-02-01")
    ap.add_argument("--buffer", type=int, default=1000, help="raza cercului de test, m")
    args = ap.parse_args()
    if not args.project:
        print("EROARE: lipsește --project")
        sys.exit(1)
    _test_one_scene(args.project, args.facility, args.date, args.buffer)


if __name__ == "__main__":
    main()