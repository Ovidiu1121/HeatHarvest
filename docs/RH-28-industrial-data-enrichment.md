# RH-28 Industrial data enrichment

**Status:** EU ETS part done. EEA Industrial Reporting part blocked by server availability.
**Date:** 3 December 2026 (EEA availability rechecked 10 December 2026)
**Workflow:** [`processing/industrial`](../processing/industrial/README.md)

## Summary

All five pilot facilities were searched in the EU Emissions Trading System (EU ETS) Union Registry. Four have a confirmed installation match, and one (CET Brazi) has a probable match. For each match, the verified greenhouse-gas emissions for 2013–2025 are in [`data/research/RH-28-industrial-reporting.csv`](../data/research/RH-28-industrial-reporting.csv), with unit, year, source file and cell locator.

These are **emissions in tonnes of CO2 equivalent**. They are not energy use and not recoverable waste heat, and they were not converted into either.

## Sources

### EEA Industrial Reporting (planned, not reachable)

The planned source was the EEA Industrial Reporting database, version 16 (February 2026, DOI 10.2909/657ac3cb-affa-4295-a4a9-27b4f539adab, CC BY 4.0). It has facility coordinates, E-PRTR pollutant releases and energy input for large combustion plants.

All three EEA data hosts timed out:

| Host | 25.11.2026 | 27.11.2026 | 10.12.2026 |
|---|---|---|---|
| `industry.eea.europa.eu` | timeout | timeout | EEA disruption notice |
| `sdi.eea.europa.eu` (downloads) | timeout | timeout | not retested |
| `air.discomap.eea.europa.eu` (map service) | timeout | timeout | not retested |

On 27.11 the main site `www.eea.europa.eu` loaded normally from the same laptop. `industry.eea.europa.eu` also failed from a phone on mobile data, so the problem is on the EEA side, not the local network or a firewall. On 10.12.2026 `industry.eea.europa.eu` showed an official EEA page, "Temporary disruption to European Environment Agency online services", saying services are being restored and that only the main website remains available.

### EU ETS Union Registry (used)

Published by the European Commission on `climate.ec.europa.eu`. Downloaded on 27.11.2026.

| File | Content | SHA-256 |
|---|---|---|
| `verified_emissions_2025_en.xlsx` | Verified emissions per installation, 2008–2025. Extraction date 1 April 2026. | `8f4e628d…6b99a` |
| `policy_ets_registry_operators_ets_en.xlsx` | Installation list: name, account holder, activity, permit, contact address | `fb28c060…bb1fd23cd` |

Full checksums and links: [`RH-28-source-checksums.json`](../data/research/RH-28-source-checksums.json). The files are not committed (`data/raw/` is git-ignored).

Only 2013–2025 is extracted: the file's own notes say earlier years are not comparable because the EU ETS scope changed in 2013.

## Matching method

The registry has no coordinates, so matching uses names, operator, activity and address:

1. A broad name search over all Romanian installations (installation name, name in the emissions file, account holder), with deliberately loose terms such as `brazi`. Every hit is listed in [`RH-28-eu-ets-candidates.csv`](../data/research/RH-28-eu-ets-candidates.csv).
2. Each hit was decided by hand in [`RH-28-eu-ets-match-review.csv`](../data/research/RH-28-eu-ets-match-review.csv), with the reason:
   - `confirmed`: installation name and operator both match `data/pilot/facilities.csv`, and the permit is active.
   - `probable`: operator matches but the registry does not show which site the installation covers.
   - `related_not_summed`: same site, separate historical permit. Documented, never added.
   - `rejected`: a different facility.
3. The script stops if any pilot facility has no decision.

## Results

Verified emissions, t CO2e per year:

| Facility | EU ETS installation (ID) | Match | 2022 | 2023 | 2024 | 2025 |
|---|---|---|---:|---:|---:|---:|
| plo_001 Petrobrazi Refinery | PETROBRAZI (26) | confirmed | 1,078,584 | 913,128 | 1,054,702 | 1,008,318 |
| plo_002 Petrom Brazi CCPP | Centrala de Cogenerare cu Ciclu Combinat – Brazi (292) | confirmed | 1,812,460 | 1,498,810 | 1,785,230 | 1,713,237 |
| plo_003 CET Brazi | TERMO PLOIESTI SRL (90) | **probable** | 178,562 | 207,642 | 202,691 | 225,083 |
| plo_004 Petrotel-Lukoil Refinery | SC PETROTEL – LUKOIL SA (165) | confirmed | 821,238 | 758,487 | 837,349 | 649,170 |
| plo_005 Vega Refinery | Rompetrol Rafinare – punct de lucru Vega (179) | confirmed | 41,588 | 41,553 | 37,547 | 45,732 |

The CSV has every year from 2013.

### Decisions that need attention

- **plo_003, probable.** Termo Ploiești SRL holds one EU ETS installation (permit 129), named only after the company. The 2015 national free-allocation list (Ordin MMAP 2001/2015) names the predecessor installation "Dalkia Termo Prahova – Punct de lucru Brazi", which points to CET Brazi. The current registry does not prove that the installation covers only that site. To confirm: find the permit 129 site address in the greenhouse-gas permit or the operator's annual report.
- **plo_004, related installation.** Lukoil Energy & Gas Romania SRL (ID 283, "Clădirea CET-2", same address as the refinery) had its own permit until 28.05.2019. It reported 90,556 t CO2e in 2019 and nothing after. Installation 165 rises from 431,511 t (2018) to 645,532 t (2019). This is consistent with the CET being folded into the refinery permit, but the registry does not say so. The two series are not added.
- **plo_001, activity code.** The registry lists Petrobrazi under "combustion of fuels" (code 20), not "refining of mineral oil" (code 21) as for Petrotel and Vega. The figure is the installation's verified total, but the registry does not say which refinery units are inside the installation boundary.
- **plo_004, 2025.** Last full year before the insolvency noted in `facilities.csv` (August 2026). Emissions fell 22% from 2024.

## What these values can and cannot be used for

| Can | Cannot |
|---|---|
| Show that a facility is a large, active combustion source, and its trend | Be read as energy use or heat output |
| Compare the relative size of the five facilities | Be converted into recoverable waste heat (no justified methodology yet) |
| Support data-gap reporting in Compare & Audit | Replace the satellite evidence or the RH-38 modelled excess heat |

## Existing data not overwritten

- `data/pilot/industrial_data.csv` and `facilities.json` are unchanged. The verified plo_002 electricity figure (5,010,000 MWh/year, 2022) stays as it is. EU ETS does not report electricity, so there is nothing to compare it with.
- RH-38 values (sEEnergies modelled excess heat, Hotmaps, operator capacities) are a different kind of evidence and are not touched.

## Not changed yet

- **API and frontend.** The evidence contract (RH-31) already has the `industrial` category, and `docs/api-contract.md` notes that EEA records need confirmed matches. Publishing these emissions through the API changes the JSON structure, so it needs agreement with backend and frontend first. A proposal: one `industrial` evidence record per facility and year, `value_class` reported, unit `t_CO2e`, with `match_status` carried as metadata, and only `confirmed` matches shown by default.
- **EEA.** When the servers respond, add the EEA Industrial Reporting v16 tables to the same workflow. They would add coordinates (a geographic check of the matches), E-PRTR releases and energy input for large combustion plants.

## Reproduce

See [`processing/industrial/README.md`](../processing/industrial/README.md).
