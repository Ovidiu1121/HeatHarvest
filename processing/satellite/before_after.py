"""
Test de validare a metodei RH-10: anomalia termică ÎNAINTE vs. DUPĂ oprirea unei fabrici,
comparată cu o fabrică-martor care a funcționat continuu.

Fabrica testată: plo_004 Petrotel-Lukoil — oprită pentru revizie pe 17.10.2025, apoi
nerepornită până în noiembrie 2026 (CET-ul a repornit la începutul lui noiembrie 2026).
Martor: plo_001 Petrobrazi — a funcționat în toată perioada.

Perioade (lunile de tranziție sunt excluse):
    funcționare  2023-01-01 … 2025-09-30
    oprire       2025-11-01 … 2026-10-31

Intrare:  data/pilot/landsat/<id>_anomalies.csv   (rezultat RH-10, coloana usable=True)
Ieșire:   data/pilot/landsat/before_after_<test>_vs_<martor>.json

Semnificație: test de permutare (10 000 permutări, seed fix) pe diferența mediilor
dintre perioade — „cât de des ar apărea o diferență atât de mare doar din întâmplare?"

Rulare (din rădăcina repository-ului):
    python -m processing.satellite.before_after
    python -m processing.satellite.before_after --test plo_004 --control plo_001
"""

from __future__ import annotations

import argparse
import csv
import json
import random
from statistics import mean

from processing.satellite.facility_io import PILOT_DIR, REPO_ROOT

LANDSAT_DIR = PILOT_DIR / "landsat"
ON = ("2023-01-01", "2025-09-30")
OFF = ("2025-11-01", "2026-10-31")
SEASON_ORDER = ["iarnă", "primăvară", "vară", "toamnă"]
N_PERM = 10_000
SEED = 42


def load(facility_id: str, tag: str = "") -> list[dict]:
    path = LANDSAT_DIR / f"{facility_id}_anomalies{tag}.csv"
    if not path.exists():
        raise FileNotFoundError(f"Lipsește {path} — rulează întâi anomaly (RH-10) pentru {facility_id}.")
    out = []
    with path.open(encoding="utf-8", newline="") as f:
        for r in csv.DictReader(f):
            if r["usable"] != "True" or not r["anomaly_p99_c"]:
                continue
            d = r["date"]
            period = "on" if ON[0] <= d <= ON[1] else "off" if OFF[0] <= d <= OFF[1] else None
            if period is None:
                continue
            out.append({
                "date": d, "season": r["season"], "period": period,
                "a99": float(r["anomaly_p99_c"]),
                "hot": float(r["hot_fraction"]) if r["hot_fraction"] else 0.0,
            })
    return out


def perm_pvalue(a: list[float], b: list[float], rng: random.Random) -> float | None:
    """p bilateral pentru |mean(b) − mean(a)|, prin permutarea etichetelor."""
    if len(a) < 2 or len(b) < 2:
        return None
    obs = abs(mean(b) - mean(a))
    pooled, na = a + b, len(a)
    hits = 0
    for _ in range(N_PERM):
        rng.shuffle(pooled)
        if abs(mean(pooled[na:]) - mean(pooled[:na])) >= obs - 1e-12:
            hits += 1
    return (hits + 1) / (N_PERM + 1)


def compare(rows: list[dict], rng: random.Random) -> dict:
    groups = {s: [r for r in rows if r["season"] == s] for s in SEASON_ORDER}
    groups["TOT ANUL"] = rows
    res = {}
    for name, rs in groups.items():
        on = [r for r in rs if r["period"] == "on"]
        off = [r for r in rs if r["period"] == "off"]
        if not on or not off:
            res[name] = {"n_on": len(on), "n_off": len(off)}
            continue
        a_on, a_off = [r["a99"] for r in on], [r["a99"] for r in off]
        h_on, h_off = [r["hot"] for r in on], [r["hot"] for r in off]
        res[name] = {
            "n_on": len(on), "n_off": len(off),
            "anomaly_p99_on_c": round(mean(a_on), 2),
            "anomaly_p99_off_c": round(mean(a_off), 2),
            "change_c": round(mean(a_off) - mean(a_on), 2),
            "p_value_anomaly": perm_pvalue(a_on, a_off, rng),
            "hot_pct_on": round(100 * mean(h_on), 1),
            "hot_pct_off": round(100 * mean(h_off), 1),
            "p_value_hot": perm_pvalue(h_on, h_off, rng),
        }
    return res


def fmt_p(p):
    if p is None:
        return "  —  "
    return "<.001" if p < 0.001 else f"{p:5.3f}"


def print_table(fid: str, label: str, res: dict) -> None:
    print(f"\n=== {fid} — {label} ===")
    print(f"{'':10s} {'n':>9s} | {'anomalie p99 (°C)':^26s} | {'hot% (normal ~1%)':^22s}")
    print(f"{'':10s} {'pornit/op':>9s} | {'pornit':>7s} {'oprit':>7s} {'Δ':>6s} {'p':>5s}"
          f" | {'pornit':>6s} {'oprit':>6s} {'p':>6s}")
    for name, v in res.items():
        if "change_c" not in v:
            print(f"{name:10s} {v['n_on']:>4d}/{v['n_off']:<4d} | date insuficiente într-una din perioade")
            continue
        print(f"{name:10s} {v['n_on']:>4d}/{v['n_off']:<4d} |"
              f" {v['anomaly_p99_on_c']:+7.2f} {v['anomaly_p99_off_c']:+7.2f} {v['change_c']:+6.2f}"
              f" {fmt_p(v['p_value_anomaly'])} |"
              f" {v['hot_pct_on']:5.1f}% {v['hot_pct_off']:5.1f}% {fmt_p(v['p_value_hot'])}")


def main() -> None:
    ap = argparse.ArgumentParser(description="Test înainte/după oprire, cu martor")
    ap.add_argument("--test", default="plo_004", help="fabrica oprită")
    ap.add_argument("--control", default="plo_001", help="fabrica martor, activă continuu")
    ap.add_argument("--test-tag", default="",
                    help="citește <test>_anomalies<TAG>.csv, ex. --test-tag _with_pv (varianta fără excluderi RH-33)")
    args = ap.parse_args()

    rng = random.Random(SEED)
    print(f"Perioade: funcționare {ON[0]} … {ON[1]}  |  oprire {OFF[0]} … {OFF[1]}")
    print("Δ = oprit − pornit.  p = probabilitatea ca o diferență cel puțin atât de mare "
          "să apară din întâmplare (p < 0.05 = semnificativ).")

    test = compare(load(args.test, args.test_tag), rng)
    ctrl = compare(load(args.control), rng)
    print_table(args.test, "FABRICA OPRITĂ (test)", test)
    print_table(args.control, "MARTOR, activ tot timpul (aceleași perioade)", ctrl)

    print("\nDiferența netă (schimbare test − schimbare martor), în °C:")
    for name in [*SEASON_ORDER, "TOT ANUL"]:
        t, c = test.get(name, {}), ctrl.get(name, {})
        if "change_c" in t and "change_c" in c:
            print(f"  {name:10s} {t['change_c'] - c['change_c']:+6.2f}")

    out = {
        "test_facility": args.test, "control_facility": args.control,
        "test_input": f"data/pilot/landsat/{args.test}_anomalies{args.test_tag}.csv",
        "period_on": ON, "period_off": OFF,
        "method": f"mean anomaly_p99_c and hot_fraction per period; two-sided permutation test "
                  f"({N_PERM} permutations, seed {SEED})",
        "test": test, "control": ctrl,
    }
    path = LANDSAT_DIR / f"before_after_{args.test}{args.test_tag}_vs_{args.control}.json"
    path.write_text(json.dumps(out, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")
    print(f"\nSalvat: {path.relative_to(REPO_ROOT)}")


if __name__ == "__main__":
    main()