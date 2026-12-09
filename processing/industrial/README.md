# RH-28 industrial reporting enrichment

Matches the five pilot facilities to EU ETS installations and extracts their verified greenhouse-gas emissions. The method, the match decisions and the limitations are in [docs/RH-28-industrial-data-enrichment.md](../../docs/RH-28-industrial-data-enrichment.md).

## Inputs

Download the two Excel files from the European Commission Union Registry page and save them in `data/raw/eu_ets/`. That folder is git-ignored, so the files are not committed.

| File | Link |
|---|---|
| `verified_emissions_2025_en.xlsx` | https://climate.ec.europa.eu/document/download/53018483-62b3-499e-9ab9-b4a831cc44f4_en?filename=verified_emissions_2025_en.xlsx |
| `policy_ets_registry_operators_ets_en.xlsx` | https://climate.ec.europa.eu/document/download/ab2c1214-decb-40bc-bb0d-d37f080bdebd_en?filename=policy_ets_registry_operators_ets_en.xlsx |

Check the SHA-256 against `data/research/RH-28-source-checksums.json`. The Commission republishes these files every year; a newer file gives different results.

The match decisions are in `data/research/RH-28-eu-ets-match-review.csv`, one row per facility and installation, with a reason.

## Run

From the repository root, with the backend virtual environment:

```powershell
.\backend\.venv\Scripts\python.exe -m pip install -r processing/industrial/requirements.txt
.\backend\.venv\Scripts\python.exe -m processing.industrial.eu_ets_match
.\backend\.venv\Scripts\python.exe -m unittest processing.industrial.test_eu_ets_match
```

The first command is needed once. The script writes:

- `data/research/RH-28-eu-ets-candidates.csv`: every installation found by the name search, with the review decision. A candidate without a decision is listed as `unreviewed`.
- `data/research/RH-28-industrial-reporting.csv`: verified emissions per facility and year (2013–2025) for confirmed, probable and related installations.
- `data/research/RH-28-source-checksums.json`: SHA-256 of the two input files.

Use `--out-dir` to write somewhere else and compare with the committed files.

## Rules the script follows

- Values are copied as published. `n/a` and `Excluded` stay empty with the status `not_reported` or `excluded`.
- A facility without a review row stops the script, so all five facilities are always decided (`no_match` is allowed).
- Emissions are never converted to energy or heat.
- The API, `data/pilot` and the frontend are not changed.
