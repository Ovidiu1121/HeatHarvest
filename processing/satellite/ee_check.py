"""
RH-6 / RH-9.2 (început) — Verifică conexiunea la Google Earth Engine și
dacă există scene Landsat 8/9 (Collection 2, Level 2, Tier 1) peste o fabrică-pilot.

Nu descarcă nicio imagine: cere doar metadate (date, nori, path/row).

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.ee_check --project heatharvest-514719
    python -m processing.satellite.ee_check --project heatharvest-514719 --facility plo_001 --start 2024-01-01 --end 2025-01-01
"""

from __future__ import annotations

import argparse
import os
import sys

import ee

from processing.satellite.facility_io import load_pilot_facility

COLLECTIONS = {
    "Landsat 8": "LANDSAT/LC08/C02/T1_L2",
    "Landsat 9": "LANDSAT/LC09/C02/T1_L2",
}


def init_ee(project: str) -> None:
    """Conectare la Earth Engine cu proiectul Google Cloud dat."""
    try:
        ee.Initialize(project=project)
    except Exception as exc:
        print("Nu m-am putut conecta la Earth Engine.")
        print(f"Detalii: {exc}")
        print("\nRulează o dată:  earthengine authenticate   și apoi încearcă din nou.")
        sys.exit(1)


def main() -> None:
    ap = argparse.ArgumentParser(description="Test conexiune Earth Engine + scene Landsat")
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"),
                    help="ID-ul proiectului Google Cloud (ex. heatharvest-514719)")
    ap.add_argument("--facility", default="plo_001")
    ap.add_argument("--start", default="2024-01-01")
    ap.add_argument("--end", default="2025-01-01", help="dată exclusivă")
    args = ap.parse_args()

    if not args.project:
        print("EROARE: lipsește --project (ex. --project heatharvest-514719)")
        sys.exit(1)

    # 1. Conectare
    init_ee(args.project)
    print(ee.String("Conectat la Earth Engine.").getInfo())

    # 2. Fabrica (din RH-9.1)
    pf = load_pilot_facility(args.facility)
    point = ee.Geometry.Point([pf.lon, pf.lat])   # ATENȚIE: Earth Engine vrea [lon, lat]
    print(f"Fabrica: {pf.facility.facility_id} — {pf.facility.name} ({pf.lat}, {pf.lon})")
    print(f"Perioada: {args.start} -> {args.end} (exclusiv)\n")

    # 3. Scene care acoperă punctul
    for sensor, coll_id in COLLECTIONS.items():
        coll = (ee.ImageCollection(coll_id)
                .filterBounds(point)
                .filterDate(args.start, args.end)
                .sort("system:time_start"))

        n = coll.size().getInfo()
        print(f"{sensor} ({coll_id}): {n} scene")
        if n == 0:
            continue

        # Doar metadate — câte o listă pentru toate scenele, într-un singur apel.
        info = ee.Dictionary({
            "date": coll.aggregate_array("DATE_ACQUIRED"),
            "cloud": coll.aggregate_array("CLOUD_COVER"),
            "path": coll.aggregate_array("WRS_PATH"),
            "row": coll.aggregate_array("WRS_ROW"),
            "id": coll.aggregate_array("LANDSAT_PRODUCT_ID"),
        }).getInfo()

        bands = coll.first().bandNames().getInfo()
        print(f"  benzi în prima scenă include ST_B10: {'ST_B10' in bands}, "
              f"QA_PIXEL: {'QA_PIXEL' in bands}")

        tracks = sorted({(p, r) for p, r in zip(info["path"], info["row"])})
        print(f"  path/row WRS-2: {', '.join(f'{p}/{r}' for p, r in tracks)}")
        low_cloud = sum(1 for c in info["cloud"] if c is not None and c < 30)
        print(f"  scene cu CLOUD_COVER < 30% (pe toată scena): {low_cloud}")

        print("  primele 5 scene:")
        for d, c, p, r, i in list(zip(info["date"], info["cloud"], info["path"],
                                      info["row"], info["id"]))[:5]:
            print(f"    {d}  nori={c:5.1f}%  {p}/{r}  {i}")
        print()


if __name__ == "__main__":
    main()