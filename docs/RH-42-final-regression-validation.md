# RH-42 Final MVP Regression Testing and Release Validation

**Validation date:** 10 December 2026
**Revision tested:** `7293d25` on `main` (includes `ec2a718` demo-day UI polish and shareable links, and RH-28)
**Earlier run:** [RH-42-regression-validation.md](RH-42-regression-validation.md) (3 December, revision `e25ea4d`)
**Release decision:** **GO** for the December MVP, delivered as a locally run demo video. Hosted deployment is out of scope for this release (see [Hosted application](#hosted-application)).

## Environment

| Item | Version |
|---|---|
| OS | Windows 11 |
| Python (backend virtual environment) | 3.12 |
| Node.js / npm | 26.13.1 / 11.20.0 |
| Browser for end-to-end tests | Playwright Chromium (Chrome for Testing 159.0.8154.6) |

## Automated test results

All commands were run from a clean `main` checkout. See [Reproduce](#reproduce).

| Check | Command | Result |
|---|---|---|
| Backend API, schemas, input validation, error paths | `python -m unittest discover -s tests` | **PASS** – 117 tests |
| Geographic radius search | `python -m processing.gis.test_radius_search` | **PASS** – boundary, 2/5/10 km radii, invalid radius, missing coordinates |
| RH-28 industrial reporting workflow | `python -m unittest processing.industrial.test_eu_ets_match` | **PASS** – 6 tests |
| Frontend unit tests | `npm test` | **PASS** – 78 tests, 0 failed |
| Frontend lint | `npm run lint` | **PASS** – no findings |
| TypeScript checks and production build | `npm run build` | **PASS** – code-split bundle, no size warning |
| Browser end-to-end workflows | `npx playwright test` | **PASS** – 82 tests (3 workers, 1.9 min) |
| Production dependency audit | `npm audit --omit=dev` | **PASS** – 0 vulnerabilities |

The backend run logs warnings such as "ECOSTRESS publication unavailable" and "Could not load facility data". These come from tests that deliberately feed missing or corrupt files; the application answers with an "unavailable" state instead of failing, which is the behaviour under test.

## Workflow coverage

| Area to validate | Covered by | Result |
|---|---|---|
| Backend API endpoints and data validation | Backend suite (facilities, thermal observations, matching, ranking, consumers and filters, development sites, heat sources, evidence, scenarios, comparison, PDF reports, unknown IDs, invalid inputs, data failures) | PASS |
| Development site and existing consumer exploration | `opportunity-exploration.spec.ts`, `explore-layout.spec.ts`; `developmentSites`, `exploreList`, `exploreDetails` unit tests | PASS |
| Geographic matching and location-based source discovery | Radius search tests; `consumerMatching`, `heatSources` unit tests; heat-source search from a map point in the end-to-end suite | PASS |
| Map filters and layer switching | `explore-layout.spec.ts`, `opportunity-exploration.spec.ts`; `consumerFilters`, `explorePrimitives` unit tests | PASS |
| Industrial facility profiles | `main-flow.spec.ts` (profile per facility, source links, thermal evidence navigation); `facilityProfile` unit tests | PASS |
| Opportunity ranking and facility comparison | `compare-audit.spec.ts`; `comparison` unit tests; backend ranking and comparison tests | PASS |
| Energy scenario calculations | `main-flow.spec.ts` (live estimate against `/scenarios`); `scenario` unit tests; backend scenario tests | PASS |
| Satellite evidence and thermal visualization | `evidence.spec.ts`, Opportunity Analysis checks in `main-flow.spec.ts`; `evidence` unit tests | PASS |
| PDF report generation | `main-flow.spec.ts` (with and without scenario, all 5 facilities); backend PDF tests (text extracted with pypdf) | PASS |
| Shareable links (added 8 December) | `share-links.spec.ts`; `urlState` unit tests | PASS |
| Missing data, invalid inputs, error handling | Backend error-path tests; frontend tests for malformed payloads, API errors, missing and unavailable data; end-to-end error messages | PASS |
| Hosted application | Not tested end-to-end | OUT OF SCOPE (see below) |

## Data consistency check

Done on 10 December directly against the files served by the API:

- `facilities.json` (served by the API) matches the source list `facilities.csv` for all five facilities: name, coordinates and operator.
- The published satellite summary matches the published Landsat observations exactly. The observation counts are 147, 142, 137, 102 and 150, and the start and end dates match. Petrotel-Lukoil ends on 2025-09-30 by design (operating period only, RH-41).
- The values shown in the app on 3 December (e.g. Petrobrazi: +0.29 °C contrast, 147 observations, 24.5 % anomaly frequency, low confidence; Compare & Audit observation counts) are the same as in the data files.
- Reported energy: one value only (plo_002, 5,010,000 MWh/year, 2022, with source), displayed as such in the profile and in Compare & Audit. All other facilities show "Not reported".

## Hosted application

**Decision (10 December):** the December deliverable is a demo video of the features, recorded from a local run. Public hosting is not required for this release, so the hosted end-to-end check is out of scope and does not block the release.

Observations, for whoever restores hosting later:

- `heatharvest.onrender.com` showed Render's "Service waking up / Application loading" page. A request at 00:29:57 had not gone live by 00:37. After a refresh, the start-up sequence began again at 00:37:14. A normal free-tier wake-up takes under a minute, so the service most likely fails to start, or a deploy is stuck or failing.
- The same 503 / loading page was reported on 3 December, so the problem predates the commits of 8 and 10 December.
- The repository has no Render configuration file and the README does not describe the deployment. Diagnosis needs access to the Render account: check deploy **Events** and **Logs** for both services, plus the `VITE_API_URL` (frontend) and `FRONTEND_ORIGINS` (API) settings.

## Release validation checklist

- [x] Backend endpoints, schemas, invalid-input and error-path tests pass (117).
- [x] Geographic search, matching and boundary behaviour pass.
- [x] RH-28 data workflow tests pass.
- [x] Frontend unit tests pass (78).
- [x] Frontend lint passes.
- [x] TypeScript checks and production build pass.
- [x] Browser end-to-end suite passes (82/82).
- [x] All workflows in the task scope are covered by automated tests (see Workflow coverage).
- [x] Geographic and satellite data are displayed consistently with the published data files.
- [x] No production dependency vulnerabilities.
- [x] No critical release-blocking issues remain for the local-demo release.
- [x] Known non-critical limitations are documented (below).
- [ ] Hosted application tested end-to-end. **Out of scope for the December release**; re-run the hosted checks when hosting is restored.

## Known non-critical limitations

**Product and data:**

- The pilot covers five Ploiești–Brazi facilities and does not claim regional completeness.
- The consumer inventory is explicitly partial. Matches and geographic priority are screening indicators, not measured demand, recoverable heat or economic feasibility.
- Satellite evidence is land-surface temperature with low data confidence for all five facilities. It is not a measurement of recoverable heat. ECOSTRESS evidence is not yet published for the pilot facilities ("Not published yet").
- Energy scenarios are user-assumption estimates, not measured output, revenue or profit.
- Development-site screening is preliminary. It does not confirm ownership, buildability, flood clearance or engineering feasibility.
- RH-28: EEA Industrial Reporting was unavailable (official EEA service disruption). Verified EU ETS emissions are documented in `data/research` but not shown in the app, and CET Brazi is a probable, not confirmed, match.

**Engineering:**

- Development-only dependencies: `npm audit` reports `cross-spawn` (critical) and `minimatch` (low). They are used by build and lint tooling only, not shipped to the browser (`--omit=dev` is clean). Fix with `npm audit fix` and re-run the frontend checks after the demo.
- End-to-end tests stub OpenStreetMap tiles, so live basemap delivery is not covered.
- First start after cloning needs `npm install` and `npx playwright install chromium` (about 330 MB of browser downloads).
- `data/ML_test` (exploratory, not used by the app): the README commands point to `data\ML\…` instead of `data\ML_test\…`, and about 15 MB of regenerable `.joblib` models are committed.

## Running the MVP for the demo recording

```powershell
# Window 1: API on http://127.0.0.1:8000
cd C:\Projects\HeatHarvest\backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app

# Window 2: app on http://localhost:5173 (exactly this address, see README)
cd C:\Projects\HeatHarvest\frontend
npm run dev
```

Shareable links help with recording, for example `http://localhost:5173/?page=analysis&facility=plo_002` opens Opportunity Analysis for Petrom Brazi directly.

## Reproduce

```powershell
cd C:\Projects\HeatHarvest\backend
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
.\.venv\Scripts\python.exe -m unittest discover -s tests
cd ..
.\backend\.venv\Scripts\python.exe -m pip install -r processing/industrial/requirements.txt
.\backend\.venv\Scripts\python.exe -m unittest processing.industrial.test_eu_ets_match
.\backend\.venv\Scripts\python.exe -m processing.gis.test_radius_search
cd frontend
npm install
npm test
npm run lint
npm run build
npx playwright install chromium
npx playwright test --reporter=line
npm audit --omit=dev
```

Stop any running backend or `npm run dev` first: the end-to-end suite starts its own servers.
