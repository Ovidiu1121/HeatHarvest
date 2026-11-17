"""
Marchează coordonata și/sau perimetrul unei fabrici ca verificate vizual de echipă.

Modifică:
    data/pilot/facilities.csv        coloana coordinate_status
    data/pilot/perimeters.geojson    proprietatea perimeter_status

Rulare (din rădăcina repository-ului):
    python processing/pilot/mark_verified.py --facility plo_001 --coordinate --perimeter --by Stefi
"""

from __future__ import annotations

import argparse
import csv
import json
from datetime import date
from pathlib import Path

REPO_ROOT = Path(__file__).resolve().parents[2]
PILOT_DIR = REPO_ROOT / "data" / "pilot"
FACILITIES_CSV = PILOT_DIR / "facilities.csv"
PERIMETERS = PILOT_DIR / "perimeters.geojson"


def main() -> None:
    ap = argparse.ArgumentParser()
    ap.add_argument("--facility", required=True)
    ap.add_argument("--coordinate", action="store_true", help="coordonata a fost verificată vizual")
    ap.add_argument("--perimeter", action="store_true", help="perimetrul a fost verificat vizual")
    ap.add_argument("--by", required=True, help="cine a verificat")
    args = ap.parse_args()
    if not (args.coordinate or args.perimeter):
        ap.error("alege --coordinate și/sau --perimeter")

    stamp = f"visually_checked_{date.today().isoformat()}_by_{args.by}"

    if args.coordinate:
        with FACILITIES_CSV.open(encoding="utf-8", newline="") as f:
            reader = csv.DictReader(f)
            fields, rows = reader.fieldnames, list(reader)
        hit = [r for r in rows if r["facility_id"] == args.facility]
        if not hit:
            raise SystemExit(f"{args.facility} nu există în facilities.csv")
        hit[0]["coordinate_status"] = stamp
        with FACILITIES_CSV.open("w", encoding="utf-8", newline="") as f:
            w = csv.DictWriter(f, fieldnames=fields, lineterminator="\n")
            w.writeheader()
            w.writerows(rows)
        print(f"facilities.csv: {args.facility} coordinate_status = {stamp}")

    if args.perimeter:
        data = json.loads(PERIMETERS.read_text(encoding="utf-8"))
        hit = [f for f in data["features"] if f["properties"].get("facility_id") == args.facility]
        if not hit:
            raise SystemExit(f"{args.facility} nu are perimetru în perimeters.geojson")
        hit[0]["properties"]["perimeter_status"] = stamp
        PERIMETERS.write_text(json.dumps(data, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
        print(f"perimeters.geojson: {args.facility} perimeter_status = {stamp}")


if __name__ == "__main__":
    main()