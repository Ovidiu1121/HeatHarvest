"""
RH-28 — Match the five pilot facilities to EU ETS installations and extract
their verified greenhouse-gas emissions.

Why EU ETS: the EEA Industrial Reporting servers (industry.eea.europa.eu,
sdi.eea.europa.eu, air.discomap.eea.europa.eu) did not respond on 25.11 and
27.11.2026 from three different networks. The EU ETS Union Registry files are
official, published by the European Commission on a different server, and cover
the same large installations. See docs/RH-28-industrial-data-enrichment.md.

Inputs (not committed, data/raw/ is git-ignored; download links in the doc):
    data/raw/eu_ets/verified_emissions_2025_en.xlsx
    data/raw/eu_ets/policy_ets_registry_operators_ets_en.xlsx
    data/pilot/facilities.csv
    data/research/RH-28-eu-ets-match-review.csv   (manual match decisions)

Outputs:
    data/research/RH-28-eu-ets-candidates.csv     every installation found by the search
    data/research/RH-28-industrial-reporting.csv  verified emissions per facility and year
    data/research/RH-28-source-checksums.json     SHA-256 of the input files

Values are copied exactly as published. "n/a" and "Excluded" stay empty with a
status; nothing is estimated. Emissions are not energy use and not recoverable
heat, and the script never converts them.

Run from the repository root:
    python -m processing.industrial.eu_ets_match
"""

from __future__ import annotations

import argparse
import csv
import hashlib
import json
import re
import unicodedata
from pathlib import Path

ROOT = Path(__file__).resolve().parents[2]
RAW_DIR = ROOT / "data" / "raw" / "eu_ets"
EMISSIONS_FILE = "verified_emissions_2025_en.xlsx"
OPERATORS_FILE = "policy_ets_registry_operators_ets_en.xlsx"
FACILITIES_CSV = ROOT / "data" / "pilot" / "facilities.csv"
RESEARCH_DIR = ROOT / "data" / "research"
REVIEW_CSV = RESEARCH_DIR / "RH-28-eu-ets-match-review.csv"
CANDIDATES_CSV = RESEARCH_DIR / "RH-28-eu-ets-candidates.csv"
REPORTING_CSV = RESEARCH_DIR / "RH-28-industrial-reporting.csv"
CHECKSUMS_JSON = RESEARCH_DIR / "RH-28-source-checksums.json"

SOURCE_URLS = {
    EMISSIONS_FILE: "https://climate.ec.europa.eu/document/download/53018483-62b3-499e-9ab9-b4a831cc44f4_en?filename=verified_emissions_2025_en.xlsx",
    OPERATORS_FILE: "https://climate.ec.europa.eu/document/download/ab2c1214-decb-40bc-bb0d-d37f080bdebd_en?filename=policy_ets_registry_operators_ets_en.xlsx",
}

COUNTRY = "RO"
# Phase III onwards; earlier years are not comparable (see the file's Read Me, note 2).
YEARS = range(2013, 2026)

# Search terms per facility (lowercase, no diacritics). Deliberately broad: every
# hit is written to the candidates file and must be decided in the review file.
SEARCH_TERMS = {
    "plo_001": ["petrobrazi"],
    "plo_002": ["brazi", "ciclu combinat", "c c c c"],
    "plo_003": ["termo ploiesti", "termo prahova", "cet brazi", "brazi"],
    "plo_004": ["petrotel", "lukoil"],
    "plo_005": ["vega"],
}

MATCH_STATUSES = {"confirmed", "probable", "related_not_summed", "rejected", "no_match"}
EXTRACTED_STATUSES = {"confirmed", "probable", "related_not_summed"}

REPORTING_FIELDS = [
    "facility_id", "facility_name", "parameter", "value", "unit", "reference_year",
    "publication_year", "evidence_type", "source_url", "source_locator", "data_status",
    "match_status", "ets_installation_id", "ets_installation_name", "limitations",
]
CANDIDATE_FIELDS = [
    "facility_id", "matched_term", "ets_installation_id", "installation_name",
    "name_in_emissions_file", "account_holder", "activity_type", "permit_id",
    "permit_status", "contact_city", "latest_verified_year", "latest_verified_emissions_t_co2e",
    "decision",
]

LIMITATION = (
    "EU ETS verified greenhouse-gas emissions of the whole installation, in tonnes of CO2 "
    "equivalent. Not energy use and not recoverable waste heat; not converted to heat."
)


def normalize(text: object) -> str:
    """Lowercase, strip diacritics and collapse punctuation to single spaces."""
    text = unicodedata.normalize("NFKD", str(text or ""))
    text = "".join(c for c in text if not unicodedata.combining(c)).lower()
    return " ".join(re.sub(r"[^a-z0-9]+", " ", text).split())


def classify_value(raw: object) -> tuple[str, str]:
    """Return (value, data_status). Published text markers are never turned into numbers."""
    if isinstance(raw, bool) or raw is None:
        return "", "not_reported"
    if isinstance(raw, (int, float)):
        return (str(int(raw)) if float(raw).is_integer() else str(raw)), "available"
    text = str(raw).strip()
    if text.lower() == "excluded":
        return "", "excluded"
    if text.lower() in {"n/a", ""}:
        return "", "not_reported"
    raise ValueError(f"Unexpected verified-emissions value: {raw!r}")


def find_candidates(installations: list[dict], terms_by_facility: dict[str, list[str]]) -> list[dict]:
    """Every installation whose names or account holder contain a facility's search term."""
    found = []
    for facility_id, terms in terms_by_facility.items():
        for inst in installations:
            haystack = " | ".join(normalize(inst.get(k)) for k in (
                "installation_name", "name_in_emissions_file", "account_holder"))
            term = next((t for t in terms if normalize(t) in haystack), None)
            if term:
                found.append({"facility_id": facility_id, "matched_term": term, **inst})
    return found


def latest_verified(emissions: dict) -> tuple[str, str]:
    for year in sorted(YEARS, reverse=True):
        value, status = classify_value(emissions.get(year))
        if status == "available":
            return str(year), value
    return "", ""


def emission_rows(facility: dict, review: dict, inst: dict, emissions: dict,
                  publication_year: str) -> list[dict]:
    rows = []
    for year in YEARS:
        value, status = classify_value(emissions.get(year))
        rows.append({
            "facility_id": facility["facility_id"],
            "facility_name": facility["name"],
            "parameter": "eu_ets_verified_emissions",
            "value": value,
            "unit": "t_CO2e",
            "reference_year": str(year),
            "publication_year": publication_year,
            "evidence_type": "official_reported",
            "source_url": SOURCE_URLS[EMISSIONS_FILE],
            "source_locator": f"{EMISSIONS_FILE}, sheet data, REGISTRY_CODE={COUNTRY}, "
                              f"INSTALLATION_IDENTIFIER={inst['ets_installation_id']}, "
                              f"VERIFIED_EMISSIONS_{year}",
            "data_status": status,
            "match_status": review["match_status"],
            "ets_installation_id": inst["ets_installation_id"],
            "ets_installation_name": inst["installation_name"] or inst["name_in_emissions_file"],
            "limitations": " ".join(filter(None, [LIMITATION, review.get("note", "")])),
        })
    return rows


def build_outputs(facilities: list[dict], installations: list[dict], emissions_by_id: dict,
                  reviews: list[dict], publication_year: str,
                  terms_by_facility: dict[str, list[str]] = SEARCH_TERMS) -> tuple[list[dict], list[dict]]:
    by_id = {i["ets_installation_id"]: i for i in installations}
    decisions = {(r["facility_id"], r["ets_installation_id"]): r for r in reviews}

    for r in reviews:
        if r["match_status"] not in MATCH_STATUSES:
            raise ValueError(f"Unknown match_status {r['match_status']!r} in review file")
        if r["match_status"] != "no_match" and r["ets_installation_id"] not in by_id:
            raise ValueError(f"Review refers to unknown installation {r['ets_installation_id']}")
    reviewed = {r["facility_id"] for r in reviews}
    missing = [f["facility_id"] for f in facilities if f["facility_id"] not in reviewed]
    if missing:
        raise ValueError(f"No review decision for {missing}; add a row (no_match if none).")

    candidates = []
    for cand in find_candidates(installations, terms_by_facility):
        year, value = latest_verified(emissions_by_id.get(cand["ets_installation_id"], {}))
        decision = decisions.get((cand["facility_id"], cand["ets_installation_id"]))
        candidates.append({**{k: cand.get(k, "") for k in CANDIDATE_FIELDS},
                           "latest_verified_year": year,
                           "latest_verified_emissions_t_co2e": value,
                           "decision": decision["match_status"] if decision else "unreviewed"})

    reporting = []
    names = {f["facility_id"]: f for f in facilities}
    for review in reviews:
        if review["match_status"] in EXTRACTED_STATUSES:
            inst = by_id[review["ets_installation_id"]]
            reporting += emission_rows(names[review["facility_id"]], review, inst,
                                       emissions_by_id.get(inst["ets_installation_id"], {}),
                                       publication_year)
    return candidates, reporting


# --- Excel loading -------------------------------------------------------------

def _rows(path: Path, sheet: str, header_row: int):
    from openpyxl import load_workbook  # only needed when reading the real files

    wb = load_workbook(path, read_only=True, data_only=True)
    try:
        it = wb[sheet].iter_rows(values_only=True)
        for _ in range(header_row - 1):
            next(it)
        header = [str(h).strip() if h is not None else "" for h in next(it)]
        for row in it:
            yield dict(zip(header, row))
    finally:
        wb.close()


def load_registry(raw_dir: Path) -> tuple[list[dict], dict]:
    """Romanian installations and their verified emissions by year."""
    emissions_by_id, names_in_emissions = {}, {}
    for row in _rows(raw_dir / EMISSIONS_FILE, "data", header_row=3):
        if row.get("REGISTRY_CODE") != COUNTRY:
            continue
        inst_id = str(row["INSTALLATION_IDENTIFIER"])
        emissions_by_id[inst_id] = {y: row.get(f"VERIFIED_EMISSIONS_{y}") for y in YEARS}
        names_in_emissions[inst_id] = str(row.get("IDENTIFIER_IN_REG") or "").strip()

    installations, seen = [], set()
    for row in _rows(raw_dir / OPERATORS_FILE, "data", header_row=1):
        if row.get("MS Registry") != COUNTRY:
            continue
        inst_id = str(row["Installation ID"])
        seen.add(inst_id)
        installations.append({
            "ets_installation_id": inst_id,
            "installation_name": str(row.get("Installation Name") or "").strip(),
            "name_in_emissions_file": names_in_emissions.get(inst_id, ""),
            "account_holder": str(row.get("Account Holder Name") or "").strip(),
            "activity_type": str(row.get("Activity Type") or "").strip(),
            "permit_id": str(row.get("Permit ID") or "").strip(),
            "permit_status": str(row.get("Permit Expiry/Revocation Date") or "").strip(),
            "contact_city": str(row.get("Contact City") or "").strip(),
        })
    for inst_id, name in names_in_emissions.items():  # stationary installations missing from the list
        if inst_id not in seen:
            installations.append({"ets_installation_id": inst_id, "installation_name": "",
                                  "name_in_emissions_file": name, "account_holder": "",
                                  "activity_type": "", "permit_id": "", "permit_status": "",
                                  "contact_city": ""})

    return installations, emissions_by_id


def extraction_year(raw_dir: Path) -> str:
    from openpyxl import load_workbook

    wb = load_workbook(raw_dir / EMISSIONS_FILE, read_only=True, data_only=True)
    try:
        for label, value in wb["Read Me"].iter_rows(min_col=1, max_col=2, values_only=True):
            if str(label).strip().lower() == "date of extraction":
                return str(getattr(value, "year", "") or "")
    finally:
        wb.close()
    return ""


def sha256(path: Path) -> str:
    digest = hashlib.sha256()
    with path.open("rb") as handle:
        for chunk in iter(lambda: handle.read(1 << 20), b""):
            digest.update(chunk)
    return digest.hexdigest()


def read_csv(path: Path) -> list[dict]:
    with path.open(encoding="utf-8-sig", newline="") as handle:
        return list(csv.DictReader(handle))


def write_csv(path: Path, fields: list[str], rows: list[dict]) -> None:
    with path.open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        writer.writerows(rows)


def main(argv: list[str] | None = None) -> None:
    parser = argparse.ArgumentParser(description=__doc__.splitlines()[1])
    parser.add_argument("--raw-dir", type=Path, default=RAW_DIR)
    parser.add_argument("--out-dir", type=Path, default=RESEARCH_DIR)
    args = parser.parse_args(argv)

    for name in (EMISSIONS_FILE, OPERATORS_FILE):
        if not (args.raw_dir / name).exists():
            raise SystemExit(f"Missing {args.raw_dir / name}. Download it from {SOURCE_URLS[name]}")

    facilities = read_csv(FACILITIES_CSV)
    reviews = read_csv(REVIEW_CSV)
    installations, emissions_by_id = load_registry(args.raw_dir)
    candidates, reporting = build_outputs(facilities, installations, emissions_by_id, reviews,
                                          extraction_year(args.raw_dir))

    args.out_dir.mkdir(parents=True, exist_ok=True)
    write_csv(args.out_dir / CANDIDATES_CSV.name, CANDIDATE_FIELDS, candidates)
    write_csv(args.out_dir / REPORTING_CSV.name, REPORTING_FIELDS, reporting)
    checksums = [{"filename": name, "sha256": sha256(args.raw_dir / name),
                  "bytes": (args.raw_dir / name).stat().st_size, "bundled": False,
                  "source_url": SOURCE_URLS[name]} for name in (EMISSIONS_FILE, OPERATORS_FILE)]
    (args.out_dir / CHECKSUMS_JSON.name).write_text(json.dumps(checksums, indent=2) + "\n",
                                                    encoding="utf-8")

    unreviewed = [c for c in candidates if c["decision"] == "unreviewed"]
    print(f"Candidates: {len(candidates)} ({len(unreviewed)} unreviewed)")
    for review in reviews:
        print(f"  {review['facility_id']}: {review['match_status']:<18} "
              f"ETS {review['ets_installation_id'] or '-'}")
    print(f"Reporting rows: {len(reporting)} -> {args.out_dir / REPORTING_CSV.name}")


if __name__ == "__main__":
    main()
