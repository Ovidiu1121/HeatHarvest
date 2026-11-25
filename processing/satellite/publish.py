"""
RH-41 — Publish validated RH-10 Landsat results to the HeatHarvest data contract.

`anomaly.py --no-update-facility` writes a DRAFT (`<id>_satellite_analysis_draft.json`) that the
API ignores. This script turns a reviewed draft into the published result:

    data/pilot/landsat/<id>_satellite_analysis.json   -> read by build_facility_json -> facilities.json / API
    data/pilot/landsat/<id>_anomalies.json            -> read by GET /facilities/<id>/thermal/observations

Decisions per facility (why it can be published, what the reader must know) are kept in
PUBLICATION below, so publication is reproducible and reviewable in git.

Optional `until`: only observations up to that date are published (e.g. Petrotel, shut down
in Oct 2025). Later observations stay in `<id>_anomalies.csv` (full record, used by
before_after.py) but are marked `usable: false` + `outside_published_period: true` in the JSON,
so the API count always matches `valid_observations`.

Run (from the repository root; no Earth Engine call):
    python -m processing.satellite.publish                  # all facilities in PUBLICATION
    python -m processing.satellite.publish --facility plo_004
"""
from __future__ import annotations

import argparse
import json
import sys

from processing.satellite.anomaly import build_summary
from processing.satellite.facility_io import PILOT_DIR, REPO_ROOT

LANDSAT_DIR = PILOT_DIR / "landsat"

PUBLICATION: dict[str, dict] = {
    "plo_002": {
        "until": None,
        "notes": [
            "Published 2026-11-25 (RH-41). The analysis area (4.4 ha, ~4 thermal pixels) lies inside "
            "the Petrobrazi refinery perimeter; ~100 m thermal pixels also see adjacent refinery units, "
            "so the winter signal cannot be attributed to the power plant alone.",
        ],
    },
    "plo_003": {
        "until": None,
        "notes": [
            "Published 2026-11-25 (RH-41). Inconclusive: only 9 usable winter observations, the main "
            "operating season of a district-heating CHP. Absence of an anomaly is not evidence of "
            "absence of waste heat.",
        ],
    },
    "plo_004": {
        "until": "2025-09-30",
        "notes": [
            "Published 2026-11-25 (RH-41) for the operating period only (until 2025-09-30). The refinery "
            "was shut down from 17 Oct 2025 to Nov 2026; observations after the shutdown are withheld here "
            "but kept in plo_004_anomalies.csv.",
            "The drop of the anomaly after the shutdown was validated against Petrobrazi as control "
            "(net winter change -2.03 °C; before_after_plo_004_vs_plo_001.json).",
            "A ~28 ha photovoltaic park inside the fence was excluded from the analysis area (RH-33); "
            "sun-heated panels would otherwise inflate summer anomalies.",
        ],
    },
    "plo_005": {
        "until": None,
        "notes": [
            "Published 2026-11-25 (RH-41). No detectable anomaly in any season. On-site acid-tar lagoons "
            "were excluded from the analysis area (RH-33); with them included, sun-heated black surfaces "
            "produce a false anomaly in 29% of observations.",
            "Small analysis area (16.7 ha, ~17 thermal pixels) dominated by tanks and grass; the refinery "
            "has processed only semi-finished products since 2004. A small heat source may be undetectable "
            "at 100 m thermal resolution.",
        ],
    },
}


def publish(facility_id: str) -> None:
    cfg = PUBLICATION[facility_id]
    json_path = LANDSAT_DIR / f"{facility_id}_anomalies.json"
    if not json_path.exists():
        sys.exit(f"Lipsește {json_path.relative_to(REPO_ROOT)} — rulează întâi anomaly.py")
    data = json.loads(json_path.read_text(encoding="utf-8"))
    meta, recs = data["metadata"], data["observations"]
    if meta.get("facility_id") != facility_id:
        sys.exit(f"{json_path.name}: facility_id din metadata nu e {facility_id}")

    until = cfg["until"]
    threshold = meta["anomaly_threshold_c"]
    withheld = 0
    for r in recs:
        if r.pop("outside_published_period", False):      # re-run: restore the analysis flags first
            r["usable"] = True
            r["anomalous"] = r["anomaly_p99_c"] is not None and r["anomaly_p99_c"] >= threshold
        if until and r["date"] > until and r["usable"]:
            r["usable"] = False
            r["anomalous"] = False
            r["outside_published_period"] = True
            withheld += 1
    meta["published_period_until"] = until

    analysis, seasons = build_summary(recs, meta["aoi"], meta["reference"], meta["anomaly_threshold_c"])
    meta["season_summary"] = seasons
    analysis["quality_notes"] += cfg["notes"]

    json_path.write_text(json.dumps({"metadata": meta, "observations": recs}, indent=2,
                                    ensure_ascii=False) + "\n", encoding="utf-8")
    out = LANDSAT_DIR / f"{facility_id}_satellite_analysis.json"
    out.write_text(json.dumps(analysis, indent=4, ensure_ascii=False) + "\n", encoding="utf-8")

    usable = sum(r["usable"] for r in recs)
    assert usable == analysis["valid_observations"], "API count would not match valid_observations"
    print(f"{facility_id}: publicat {analysis['valid_observations']} observații "
          f"({analysis['start_date']} → {analysis['end_date']}), mean {analysis['mean_anomaly_c']} °C, "
          f"freq {analysis['anomaly_frequency']}, confidence {analysis['data_confidence']}"
          + (f"; {withheld} observații după {until} reținute" if withheld else ""))


def main() -> None:
    ap = argparse.ArgumentParser(description="RH-41: publică rezultatele Landsat validate")
    ap.add_argument("--facility", nargs="*", help=f"implicit: {sorted(PUBLICATION)}")
    args = ap.parse_args()
    ids = args.facility or sorted(PUBLICATION)
    unknown = [i for i in ids if i not in PUBLICATION]
    if unknown:
        sys.exit(f"Fără decizie de publicare pentru {unknown}. Adaug-o în PUBLICATION.")
    for fid in ids:
        publish(fid)

    from processing.pilot import build_facility_json
    print("\nRegenerez data/pilot/facilities/*.json și facilities.json:")
    build_facility_json.main()


if __name__ == "__main__":
    main()
