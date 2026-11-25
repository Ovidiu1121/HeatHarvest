"""
RH-10 — Anomalia termică pe toate observațiile utilizabile din RH-9 + rezultatul final
în formatul SatelliteAnalysis al backend-ului.

Metodă (pentru fiecare scenă, totul din ACEEAȘI imagine Landsat):
    fabrică   = zona de analiză RH-9 (data/pilot/aoi/<id>_aoi.geojson)
    referință = inel 500–2000 m, doar celule de 100 m construite >= 50% (ESA WorldCover)
    anomalie principală  = p99(fabrică) − p99(referință)        [°C]
    hot_fraction         = fracția din fabrică mai caldă decât p99(referință)
                           (fără sursă proprie de căldură ≈ 0.01)
    observație anomală   = anomalie principală >= ANOMALY_THRESHOLD_C

Intrare:  data/pilot/landsat/<id>_observations.csv          (RH-9)
Ieșiri:   data/pilot/landsat/<id>_anomalies.csv/.json        (un rând pe observație)
          data/pilot/landsat/<id>_satellite_analysis.json    (rezultat final, SatelliteAnalysis)
          data/pilot/facilities/*.json + facilities.json     (regenerate cu satellite_analysis)

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.anomaly --project heatharvest-514719
"""

from __future__ import annotations

import argparse
import csv
import json
import os
import sys
from datetime import datetime, timezone
from statistics import mean

import ee

from processing.satellite.ee_check import init_ee
from processing.satellite.facility_io import PILOT_DIR, REPO_ROOT, load_pilot_facility
from processing.satellite.landsat import add_lst_celsius, landsat_collection
from processing.satellite.reference import (
    BUILT_MIN_FRACTION, SEASONS, build_reference_ring, reference_masks,
)
from processing.satellite.stats import MIN_VALID_FRACTION, SCALE_M, build_aoi, save_aoi_geojson

from backend.app.models.facility import SatelliteAnalysis  # noqa: E402

ANOMALY_THRESHOLD_C = 1.0   # observație „anomală" dacă p99(fabrică) − p99(sate) >= 1.0 °C
MIN_REF_VALID_FRACTION = 0.5
LANDSAT_DIR = PILOT_DIR / "landsat"
META_PROPS = ["DATE_ACQUIRED", "LANDSAT_PRODUCT_ID", "SENSOR"]

CSV_COLUMNS = [
    "facility_id", "date", "season", "sensor", "scene_id",
    "fac_valid_fraction", "ref_valid_fraction",
    "fac_p50_c", "fac_p90_c", "fac_p99_c",
    "ref_built_p50_c", "ref_built_p90_c", "ref_built_p99_c",
    "ref_land_p50_c", "ref_land_p99_c",
    "anomaly_median_c", "anomaly_p90_c", "anomaly_p99_c", "anomaly_p99_vs_land_c",
    "hot_fraction", "st_uncertainty_mean_k", "usable", "anomalous",
]


# ---------------------------------------------------------------- intrare RH-9

def usable_scene_ids(facility_id: str) -> list[str]:
    path = LANDSAT_DIR / f"{facility_id}_observations.csv"
    if not path.exists():
        raise FileNotFoundError(f"Lipsește {path} — rulează întâi run_pipeline (RH-9).")
    with path.open(encoding="utf-8", newline="") as f:
        return [r["scene_id"] for r in csv.DictReader(f) if r["usable"] == "True"]


# ---------------------------------------------------------------- Earth Engine

def fetch_raw(facility_id: str, scene_ids: list[str],
              use_exclusions: bool = True) -> tuple[list[dict], dict, dict]:
    aoi, aoi_info = build_aoi(facility_id, use_exclusions=use_exclusions)
    if aoi_info["excluded_areas"]:
        print("  Excluse din AOI (RH-33): " + ", ".join(
            f"{e['category']} {e['area_ha']} ha" for e in aoi_info["excluded_areas"])
            + f" -> AOI {aoi_info['aoi_area_ha']} ha")
    if use_exclusions:
        save_aoi_geojson(aoi, aoi_info)
    ring, ring_info = build_reference_ring(facility_id)
    masks = reference_masks()
    built, land = masks["built"], masks["land"]

    def to_feature(img):
        img = add_lst_celsius(ee.Image(img))
        lst = img.select("LST_C")
        pct = ee.Reducer.percentile([50, 90, 99])

        fac = lst.rename("F").reduceRegion(pct, aoi, SCALE_M, maxPixels=1e9)
        fac_cnt = (ee.Image.cat([lst.rename("fv"), img.select("clear").rename("ft")])
                   .reduceRegion(ee.Reducer.count(), aoi, SCALE_M, maxPixels=1e9))
        unc = img.select("ST_UNC_K").reduceRegion(ee.Reducer.mean(), aoi, SCALE_M, maxPixels=1e9)

        lb = lst.updateMask(built)
        ref_b = lb.rename("B").reduceRegion(pct, ring, SCALE_M, maxPixels=1e9)
        ref_cnt = (ee.Image.cat([lb.rename("bv"), built.selfMask().rename("bt")])
                   .reduceRegion(ee.Reducer.count(), ring, SCALE_M, maxPixels=1e9))
        ref_l = (lst.updateMask(land).rename("L")
                 .reduceRegion(ee.Reducer.percentile([50, 99]), ring, SCALE_M, maxPixels=1e9))

        # RH-41: dacă referința e complet acoperită de nori (ex. plo_002, inel mic), hot rămâne
        # lipsă în loc să blocheze calculul (Dictionary.set nu acceptă null).
        hot = ee.Dictionary(ee.Algorithms.If(
            ee.Number(ref_cnt.get("bv")).gt(0),
            lst.gt(ee.Number(ref_b.get("B_p99"))).rename("hot")
               .reduceRegion(ee.Reducer.mean(), aoi, SCALE_M, maxPixels=1e9),
            ee.Dictionary({}),
        ))
        props = (img.toDictionary(META_PROPS).combine(fac).combine(fac_cnt).combine(unc)
                 .combine(ref_b).combine(ref_cnt).combine(ref_l).combine(hot))
        return ee.Feature(None, props)

    coll = landsat_collection(aoi, "2013-01-01", "2100-01-01").filter(
        ee.Filter.inList("LANDSAT_PRODUCT_ID", scene_ids))

    raw = []
    years = sorted({sid.split("_")[3][:4] for sid in scene_ids})
    for y in years:
        part = coll.filterDate(f"{y}-01-01", f"{int(y) + 1}-01-01")
        feats = ee.FeatureCollection(part.map(to_feature)).getInfo()["features"]
        print(f"  {y}: {len(feats)} observații")
        raw += [f["properties"] for f in feats]
    return raw, aoi_info, ring_info


# ---------------------------------------------------------------- procesare locală

def _r(v, n=2):
    return None if v is None else round(v, n)


def build_records(raw: list[dict], facility_id: str, threshold: float) -> list[dict]:
    recs = []
    for p in raw:
        ft, fv = p.get("ft") or 0, p.get("fv") or 0
        bt, bv = p.get("bt") or 0, p.get("bv") or 0
        if fv > ft or bv > bt:
            raise ValueError(f"{p.get('LANDSAT_PRODUCT_ID')}: numărare inconsecventă")
        fac_vf = fv / ft if ft else 0.0
        ref_vf = bv / bt if bt else 0.0
        f50, f90, f99 = p.get("F_p50"), p.get("F_p90"), p.get("F_p99")
        b50, b90, b99 = p.get("B_p50"), p.get("B_p90"), p.get("B_p99")
        l50, l99 = p.get("L_p50"), p.get("L_p99")
        usable = (fac_vf >= MIN_VALID_FRACTION and ref_vf >= MIN_REF_VALID_FRACTION
                  and None not in (f99, b99))
        diff = lambda a, b: None if (a is None or b is None) else round(a - b, 2)  # noqa: E731
        a99 = diff(f99, b99)
        recs.append({
            "facility_id": facility_id,
            "date": p.get("DATE_ACQUIRED"),
            "season": SEASONS[int(p["DATE_ACQUIRED"][5:7])],
            "sensor": p.get("SENSOR"),
            "scene_id": p.get("LANDSAT_PRODUCT_ID"),
            "fac_valid_fraction": round(fac_vf, 3),
            "ref_valid_fraction": round(ref_vf, 3),
            "fac_p50_c": _r(f50), "fac_p90_c": _r(f90), "fac_p99_c": _r(f99),
            "ref_built_p50_c": _r(b50), "ref_built_p90_c": _r(b90), "ref_built_p99_c": _r(b99),
            "ref_land_p50_c": _r(l50), "ref_land_p99_c": _r(l99),
            "anomaly_median_c": diff(f50, b50),
            "anomaly_p90_c": diff(f90, b90),
            "anomaly_p99_c": a99,
            "anomaly_p99_vs_land_c": diff(f99, l99),
            "hot_fraction": _r(p.get("hot"), 4),
            "st_uncertainty_mean_k": _r(p.get("ST_UNC_K")),
            "usable": usable,
            "anomalous": bool(usable and a99 is not None and a99 >= threshold),
        })
    recs.sort(key=lambda r: (r["date"], r["sensor"]))
    return recs


def season_table(recs: list[dict]) -> dict[str, dict]:
    out = {}
    for s in ["iarnă", "primăvară", "vară", "toamnă"]:
        rs = [r for r in recs if r["usable"] and r["season"] == s]
        if not rs:
            continue
        out[s] = {
            "n": len(rs),
            "mean_anomaly_p99_c": round(mean(r["anomaly_p99_c"] for r in rs), 2),
            "anomaly_frequency": round(sum(r["anomalous"] for r in rs) / len(rs), 2),
            "mean_hot_fraction": round(mean(r["hot_fraction"] or 0 for r in rs), 4),
        }
    return out


SEASON_EN = {"iarnă": "winter", "primăvară": "spring", "vară": "summer", "toamnă": "autumn"}


def confidence(n: int, freq: float, seasons: dict) -> tuple[str, str]:
    """Reguli documentate pentru data_confidence."""
    strong = [s for s, v in seasons.items() if v["n"] >= 3 and v["mean_anomaly_p99_c"] >= 1.0]
    weak = [s for s, v in seasons.items() if v["n"] >= 3 and v["mean_anomaly_p99_c"] >= 0.5]
    if n < 10:
        return "unknown", f"fewer than 10 usable observations ({n})"
    if n >= 60 and freq >= 0.5 and len(strong) >= 3:
        return "high", f"n={n}, frequency {freq:.2f}, mean p99 anomaly >= 1.0 °C in {len(strong)} seasons"
    weak_en = ", ".join(SEASON_EN[s] for s in weak)
    if n >= 30 and len(weak) >= 2:
        return "medium", f"n={n}, mean p99 anomaly >= 0.5 °C in {len(weak)} seasons ({weak_en})"
    if not weak:
        return "low", f"n={n}, mean p99 anomaly >= 0.5 °C in no season"
    return "low", f"n={n}, mean p99 anomaly >= 0.5 °C in only {len(weak)} season(s) ({weak_en})"


def build_summary(recs, aoi_info, ring_info, threshold) -> tuple[dict, dict]:
    use = [r for r in recs if r["usable"]]
    n = len(use)
    freq = round(sum(r["anomalous"] for r in use) / n, 3) if n else None
    seasons = season_table(recs)
    conf, why = confidence(n, freq or 0.0, seasons)
    unc = [r["st_uncertainty_mean_k"] for r in use if r["st_uncertainty_mean_k"] is not None]

    notes = [
        f"RH-10 method: anomaly = p99 LST of facility AOI ({aoi_info['aoi_area_ha']} ha) minus p99 LST "
        f"of built-up reference (ring {ring_info['inner_m']:.0f}-{ring_info['outer_m']:.0f} m, "
        f"100 m cells >= {BUILT_MIN_FRACTION:.0%} ESA WorldCover built-up), same Landsat scene.",
        f"Anomalous observation: p99 anomaly >= {threshold} °C. Pilot facilities excluded from reference: "
        f"{ring_info['excluded_pilot_facilities']}.",
        "Seasonal mean p99 anomaly: " + "; ".join(
            f"{SEASON_EN[s]} {v['mean_anomaly_p99_c']:+.2f} °C (n={v['n']}, freq {v['anomaly_frequency']:.2f})"
            for s, v in seasons.items()) + ".",
        f"data_confidence '{conf}': {why}.",
        "Signal is clearest in winter (low solar heating); in summer solar heating of industrial "
        "surfaces cannot be separated from process heat.",
        "Thermal resolution ~100 m: small hot units are diluted; p99 covers ~3 thermal pixels.",
    ]
    if unc:
        notes.append(f"Mean USGS ST uncertainty over usable observations: {mean(unc):.2f} K per pixel.")
    notes.append("Surface temperature anomaly only; not recoverable heat (no MW/MWh derived).")

    analysis = SatelliteAnalysis(
        sensor="Landsat 8/9",
        start_date=min(r["date"] for r in use) if use else None,
        end_date=max(r["date"] for r in use) if use else None,
        valid_observations=n,
        mean_anomaly_c=round(mean(r["anomaly_p99_c"] for r in use), 2) if use else None,
        anomaly_frequency=freq,
        data_confidence=conf,
        quality_notes=notes,
    ).model_dump(mode="json")
    return analysis, seasons


def write_outputs(recs, analysis, meta, facility_id, draft: bool = False) -> list[str]:
    """draft=True: rezultatul final se salvează ca *_draft.json, pe care
    build_facility_json NU îl preia (nu ajunge în facilities.json / API)."""
    LANDSAT_DIR.mkdir(parents=True, exist_ok=True)
    csv_path = LANDSAT_DIR / f"{facility_id}_anomalies.csv"
    json_path = LANDSAT_DIR / f"{facility_id}_anomalies.json"
    suffix = "_draft" if draft else ""
    an_path = LANDSAT_DIR / f"{facility_id}_satellite_analysis{suffix}.json"
    with csv_path.open("w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=CSV_COLUMNS)
        w.writeheader()
        w.writerows(recs)
    json_path.write_text(json.dumps({"metadata": meta, "observations": recs},
                                    indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    an_path.write_text(json.dumps(analysis, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")
    return [str(p.relative_to(REPO_ROOT)) for p in (csv_path, json_path, an_path)]


def print_report(recs, analysis, seasons, threshold) -> None:
    use = [r for r in recs if r["usable"]]
    print(f"\nObservații primite: {len(recs)}, utilizabile pentru anomalie: {len(use)}")
    print(f"\nPe anotimpuri (anomalie p99 = fabrică − sate; prag anomalie {threshold:+.1f} °C):")
    print(f"  {'anotimp':10s} {'n':>4s} {'anomalie medie':>15s} {'frecvență':>10s} {'hot% mediu':>11s}")
    for s, v in seasons.items():
        print(f"  {s:10s} {v['n']:4d} {v['mean_anomaly_p99_c']:+13.2f} °C "
              f"{v['anomaly_frequency']:10.2f} {100 * v['mean_hot_fraction']:10.1f}%")
    print("\nRezultat final (satellite_analysis):")
    for k in ["start_date", "end_date", "valid_observations", "mean_anomaly_c",
              "anomaly_frequency", "data_confidence"]:
        print(f"  {k:20s} {analysis[k]}")


# ---------------------------------------------------------------- main

def main() -> None:
    ap = argparse.ArgumentParser(description="RH-10: anomalii termice + satellite_analysis")
    ap.add_argument("--project", default=os.environ.get("EE_PROJECT"))
    ap.add_argument("--facility", default="plo_001")
    ap.add_argument("--threshold", type=float, default=ANOMALY_THRESHOLD_C)
    ap.add_argument("--no-exclusions", action="store_true",
                    help="nu scoate zonele din data/pilot/aoi/exclusions.geojson (metoda veche, RH-10)")
    ap.add_argument("--no-update-facility", action="store_true",
                    help="nu regenera facilities.json; rezultatul se salvează ca *_draft.json "
                         "și nu ajunge în API")
    args = ap.parse_args()
    if not args.project:
        print("EROARE: lipsește --project")
        sys.exit(1)

    init_ee(args.project)
    pf = load_pilot_facility(args.facility)
    ids = usable_scene_ids(args.facility)
    print(f"{pf.facility.facility_id} — {pf.facility.name}: {len(ids)} observații utilizabile din RH-9")
    print("Calculez fabrica + referința pe fiecare scenă (poate dura 2–5 minute)...")

    raw, aoi_info, ring_info = fetch_raw(args.facility, ids, use_exclusions=not args.no_exclusions)
    recs = build_records(raw, args.facility, args.threshold)
    analysis, seasons = build_summary(recs, aoi_info, ring_info, args.threshold)
    meta = {
        "facility_id": args.facility,
        "generated_at_utc": datetime.now(timezone.utc).isoformat(timespec="seconds"),
        "input": f"data/pilot/landsat/{args.facility}_observations.csv (usable rows)",
        "anomaly_definition": "p99(facility AOI) - p99(built-up reference), same scene, °C",
        "anomaly_threshold_c": args.threshold,
        "reference": {**ring_info, "worldcover": "ESA/WorldCover/v200 class 50",
                      "built_min_fraction_100m": BUILT_MIN_FRACTION},
        "aoi": aoi_info,
        "season_summary": seasons,
    }
    paths = write_outputs(recs, analysis, meta, args.facility, draft=args.no_update_facility)
    print_report(recs, analysis, seasons, args.threshold)
    print("\nFișiere scrise:")
    for p in paths:
        print(f"  {p}")

    if not args.no_update_facility:
        from processing.pilot import build_facility_json
        print("\nRegenerez data/pilot/facilities/*.json cu satellite_analysis:")
        build_facility_json.main()


if __name__ == "__main__":
    main()