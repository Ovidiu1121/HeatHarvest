"""
RH-9.6 + RH-9.7 — Procesează TOATE scenele Landsat 8/9 dintr-o perioadă pentru o
fabrică și exportă observațiile individuale + un rezumat compatibil cu backend-ul.

Ieșiri (fișiere mici, text — se pot pune pe GitHub):
    data/pilot/landsat/<id>_observations.csv    un rând per scenă
    data/pilot/landsat/<id>_observations.json   aceleași date + metadatele metodei
    data/pilot/landsat/<id>_satellite_summary.json
        rezumat în formatul SatelliteAnalysis (backend). Câmpurile de anomalie
        rămân null: le calculează RH-10. Fișierul facility JSON NU este modificat.

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.run_pipeline --project heatharvest-514719
    python -m processing.satellite.run_pipeline --project heatharvest-514719 --start 2023-01-01 --end 2026-11-17
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from collections import Counter
from datetime import date, datetime, timedelta, timezone

import ee

from processing.satellite.ee_check import init_ee
from processing.satellite.facility_io import PILOT_DIR, REPO_ROOT, load_pilot_facility
from processing.satellite.landsat import (
    COLLECTIONS, DEFAULT_START, KELVIN_TO_C, REJECT_FLAGS, ST_OFFSET, ST_SCALE,
    add_lst_celsius, landsat_collection,
)
from processing.satellite.stats import (
    MIN_VALID_FRACTION, SCALE_M, build_aoi, format_stats, save_aoi_geojson, scene_stats,
)

from backend.app.models.facility import SatelliteAnalysis  # noqa: E402

OUT_DIR = PILOT_DIR / "landsat"
GOOD_FRACTION = 0.8   # >= 80% pixeli curați -> „good"

META_PROPS = ["DATE_ACQUIRED", "SCENE_CENTER_TIME", "LANDSAT_PRODUCT_ID", "SENSOR",
              "CLOUD_COVER", "WRS_PATH", "WRS_ROW"]

CSV_COLUMNS = [
    "facility_id", "date", "scene_center_time_utc", "sensor", "scene_id",
    "wrs_path", "wrs_row", "scene_cloud_cover_pct",
    "pixels_total", "pixels_valid", "valid_fraction", "quality_flag", "usable",
    "lst_mean_c", "lst_median_c", "lst_p10_c", "lst_p90_c", "lst_min_c", "lst_max_c",
    "lst_std_c", "st_uncertainty_mean_k",
]


# ---------------------------------------------------------------- Earth Engine

def fetch_raw_observations(aoi: ee.Geometry, start: str, end: str) -> list[dict]:
    """Un dicționar per scenă (metadate + statistici), calculat pe server.
    Cerem câte un an odată ca să nu depășim limitele unui singur apel getInfo."""

    def to_feature(img):
        img = add_lst_celsius(ee.Image(img))
        props = img.toDictionary(META_PROPS).combine(scene_stats(img, aoi))
        return ee.Feature(None, props)

    raw = []
    y0, y1 = int(start[:4]), int(end[:4])
    for year in range(y0, y1 + 1):
        s = max(start, f"{year}-01-01")
        e = min(end, f"{year + 1}-01-01")
        if s >= e:
            continue
        fc = ee.FeatureCollection(landsat_collection(aoi, s, e).map(to_feature))
        feats = fc.getInfo()["features"]
        print(f"  {year}: {len(feats)} scene")
        raw += [f["properties"] for f in feats]
    return raw


# ---------------------------------------------------------------- procesare locală

def quality_flag(valid_fraction: float, pixels_valid: int) -> str:
    if pixels_valid == 0:
        return "no_valid_pixels"
    if valid_fraction >= GOOD_FRACTION:
        return "good"
    if valid_fraction >= MIN_VALID_FRACTION:
        return "partial"
    return "poor"


def build_records(raw: list[dict], facility_id: str) -> list[dict]:
    records = []
    for p in raw:
        s = format_stats(p)
        flag = quality_flag(s["valid_fraction"], s["pixels_valid"])
        records.append({
            "facility_id": facility_id,
            "date": p.get("DATE_ACQUIRED"),
            "scene_center_time_utc": (p.get("SCENE_CENTER_TIME") or "")[:8] or None,
            "sensor": p.get("SENSOR"),
            "scene_id": p.get("LANDSAT_PRODUCT_ID"),
            "wrs_path": p.get("WRS_PATH"),
            "wrs_row": p.get("WRS_ROW"),
            "scene_cloud_cover_pct": p.get("CLOUD_COVER"),
            **s,
            "quality_flag": flag,
            "usable": flag in ("good", "partial"),
        })
    records.sort(key=lambda r: (r["date"] or "", r["sensor"] or ""))
    ids = [r["scene_id"] for r in records]
    dup = {i for i in ids if ids.count(i) > 1}
    if dup:
        raise ValueError(f"Scene duplicate: {sorted(dup)}")
    return records


def build_summary(records: list[dict], aoi_info: dict, start: str, end: str) -> dict:
    usable = [r for r in records if r["usable"]]
    unc = [r["st_uncertainty_mean_k"] for r in usable if r["st_uncertainty_mean_k"] is not None]
    notes = [
        f"RH-9 output: {len(records)} Landsat 8/9 C2 L2 T1 scenes between {start} and {end}; "
        f"{len(usable)} usable (>= {MIN_VALID_FRACTION:.0%} clear pixels in AOI).",
        f"AOI: OSM perimeter {aoi_info['perimeter_source']} minus pilot neighbours "
        f"{aoi_info['excluded_neighbours']} (+{aoi_info['neighbour_buffer_m']} m), "
        f"inner edge buffer {aoi_info['edge_buffer_m']} m, {aoi_info['aoi_area_ha']} ha. "
        "Perimeter not officially validated.",
        "Thermal band native resolution ~100 m (resampled to 30 m): about "
        f"{aoi_info['aoi_area_ha']:.0f} independent thermal pixels in AOI.",
        "Masked QA_PIXEL flags: " + ", ".join(REJECT_FLAGS)
        + ". Steam plumes or bright roofs may be flagged as cloud/snow, removing some hot pixels.",
        "Land surface temperature only; not recoverable heat. Anomaly fields pending RH-10.",
    ]
    if unc:
        notes.append(f"Mean USGS ST uncertainty over usable scenes: {sum(unc) / len(unc):.2f} K.")

    summary = SatelliteAnalysis(
        sensor="Landsat 8/9",
        start_date=min(r["date"] for r in usable) if usable else None,
        end_date=max(r["date"] for r in usable) if usable else None,
        valid_observations=len(usable),
        mean_anomaly_c=None,          # RH-10
        anomaly_frequency=None,       # RH-10
        data_confidence="unknown",    # RH-10
        quality_notes=notes,
    )
    return summary.model_dump(mode="json")


def write_outputs(records: list[dict], summary: dict, meta: dict, facility_id: str) -> list[str]:
    OUT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = OUT_DIR / f"{facility_id}_observations.csv"
    json_path = OUT_DIR / f"{facility_id}_observations.json"
    sum_path = OUT_DIR / f"{facility_id}_satellite_summary.json"

    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(records)
    json_path.write_text(json.dumps({"metadata": meta, "observations": records},
                                    indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    sum_path.write_text(json.dumps(summary, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    return [str(p.relative_to(REPO_ROOT)) for p in (csv_path, json_path, sum_path)]


def print_report(records: list[dict]) -> None:
    flags = Counter(r["quality_flag"] for r in records)
    usable = [r for r in records if r["usable"]]
    print(f"\nScene procesate: {len(records)}")
    for k in ("good", "partial", "poor", "no_valid_pixels"):
        print(f"  {k:16s} {flags.get(k, 0)}")
    print(f"Observații utilizabile: {len(usable)}")
    if not usable:
        return

    seasons = {12: "iarnă", 1: "iarnă", 2: "iarnă", 3: "primăvară", 4: "primăvară",
               5: "primăvară", 6: "vară", 7: "vară", 8: "vară", 9: "toamnă",
               10: "toamnă", 11: "toamnă"}
    by_season = Counter(seasons[int(r["date"][5:7])] for r in usable)
    print("Pe anotimpuri: " + ", ".join(f"{k} {v}" for k, v in by_season.items()))

    med = sorted(r["lst_median_c"] for r in usable)
    print(f"Mediana pe zonă variază între {med[0]:.1f} °C și {med[-1]:.1f} °C")
    hottest = max(usable, key=lambda r: r["lst_p90_c"])
    coldest = min(usable, key=lambda r: r["lst_p90_c"])
    print(f"p90 maxim:  {hottest['lst_p90_c']:.1f} °C pe {hottest['date']} ({hottest['sensor']})")
    print(f"p90 minim:  {coldest['lst_p90_c']:.1f} °C pe {coldest['date']} ({coldest['sensor']})")

    print("\nPrimele 5 observații utilizabile:")
    for r in usable[:5]:
        print(f"  {r['date']}  {r['sensor']}  curați {100 * r['valid_fraction']:5.1f}%  "
              f"mediană {r['lst_median_c']:6.2f} °C  p90 {r['lst_p90_c']:6.2f} °C")


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description="RH-9.6/9.7: toate scenele + export")
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"))
    ap.add_argument("--facility", default="plo_001")
    ap.add_argument("--start", default=DEFAULT_START)
    ap.add_argument("--end", default=(date.today() + timedelta(days=1)).isoformat(),
                    help="dată exclusivă (implicit: mâine, ca să includă azi)")
    args = ap.parse_args()
    if not args.project:
        print("EROARE: lipsește --project")
        sys.exit(1)

    init_ee(args.project)
    pf = load_pilot_facility(args.facility)
    aoi, aoi_info = build_aoi(args.facility)
    save_aoi_geojson(aoi, aoi_info)
    print(f"{pf.facility.facility_id} — {pf.facility.name}: zonă {aoi_info['aoi_area_ha']} ha, "
          f"perioada {args.start} -> {args.end} (exclusiv)")
    print("Cer statisticile de la Earth Engine (poate dura 1–3 minute)...")

    raw = fetch_raw_observations(aoi, args.start, args.end)
    records = build_records(raw, args.facility)
    summary = build_summary(records, aoi_info, args.start, args.end)

    meta = {
        "facility_id": args.facility,
        "facility_name": pf.facility.name,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "period_start": args.start,
        "period_end_exclusive": args.end,
        "collections": list(COLLECTIONS.values()),
        "band": "ST_B10",
        "conversion": f"LST_C = DN * {ST_SCALE} + {ST_OFFSET} - {KELVIN_TO_C}",
        "masked_qa_flags": REJECT_FLAGS,
        "scale_m": SCALE_M,
        "usable_rule": f"valid_fraction >= {MIN_VALID_FRACTION}",
        "aoi": aoi_info,
        "aoi_file": f"data/pilot/aoi/{args.facility}_aoi.geojson",
    }
    paths = write_outputs(records, summary, meta, args.facility)
    print_report(records)
    print("\nFișiere scrise:")
    for p in paths:
        print(f"  {p}")


if __name__ == "__main__":
    main()