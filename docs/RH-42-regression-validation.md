# RH-42 December MVP Regression Validation

**Validation date:** 2026-12-03  
**Revision tested:** `e25ea4d` (`RH-48: read the backend address and allowed frontend origins from settings`)  
**Result:** Local validation passed. **Release sign-off is blocked** because the hosted frontend and API returned HTTP 503 throughout the hosted smoke test.

## Test results

| Area                                                        | Result  | Evidence                                                                                                                                                                                                                                                    |
| ----------------------------------------------------------- | ------- | ----------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------------- |
| Backend API, contracts, input validation and error handling | PASS    | `python -m unittest discover -s tests -v`: 117 tests passed. Covers facility and thermal routes, matching/ranking, consumer filters, development sites, evidence, scenarios, comparison, PDF reports, unknown facilities, invalid inputs and data failures. |
| Geographic matching                                         | PASS    | `python -m processing.gis.test_radius_search`: boundary/radius, invalid radius and missing-coordinate checks passed. Backend and browser suites also verify sorted distances, inclusive boundaries and location-based heat-source discovery.                |
| Frontend unit tests                                         | PASS    | `npm test`: 75 tests passed. Includes consumer matching and filters, facility profiles, heat-source discovery, comparison, evidence, scenarios, development sites and API errors.                                                                           |
| Frontend lint                                               | PASS    | `npm run lint` completed successfully.                                                                                                                                                                                                                      |
| Production build                                            | PASS    | `npm run build` completed TypeScript project checks and Vite production bundling successfully.                                                                                                                                                              |
| Browser end-to-end workflows                                | PASS    | `npm run test:e2e`: all 76 Chromium tests passed against the local FastAPI backend and Vite app.                                                                                                                                                            |
| Hosted frontend                                             | BLOCKED | [`heatharvest.onrender.com`](https://heatharvest.onrender.com/) returned HTTP 503 and Render's “Application loading / Service waking up” page on repeated attempts.                                                                                         |
| Hosted API health                                           | BLOCKED | [`heatharvest-api.onrender.com/health`](https://heatharvest-api.onrender.com/health) returned HTTP 503 and the same Render loading page. Hosted workflows could not proceed.                                                                                |

### Workflow coverage

The local Playwright suite exercised the five pilot facilities and the implemented consumer/facility journeys: map selection, industrial profiles, nearby consumer matching, location-based source discovery, consumer and site filters, map layer changes, development-site details, rankings and facility comparison, published satellite evidence, energy scenarios, and PDF downloads with and without a scenario. It also checked error messaging, partial/unavailable data, request races, keyboard/touch use, small viewports, reduced motion, map attribution, and browser console errors.

## Release validation checklist

- [x] Backend endpoint, schema, invalid-input and error-path tests pass.
- [x] Geographic search, matching and boundary behavior pass.
- [x] Frontend unit tests pass.
- [x] Frontend lint passes.
- [x] TypeScript checks and production build pass.
- [x] Local Chromium end-to-end suite passes (76/76).
- [x] Local UI/API results for facility, consumer, site, ranking and evidence workflows are covered by automated checks.
- [ ] Hosted frontend and API smoke tests return healthy responses.
- [ ] Repeat core hosted workflows, including filters/layers, facility comparison, scenario calculation and PDF download.
- [ ] Release owner confirms hosted validation and removes the release hold.

**Release decision: NO-GO pending hosted availability and hosted end-to-end verification.** The local test results do not establish that the deployed frontend is configured for the deployed API or that production data, CORS, satellite assets and PDF downloads work in the hosted environment. Re-run the unchecked items after both Render services are healthy.

## Known limitations

- The application and published facility dataset cover five Ploiești pilot facilities; results do not establish regional completeness.
- The published consumer inventory is explicitly incomplete. Nearby matches and geographic priority are provisional and must not be interpreted as measured demand, recoverable heat, or economic feasibility.
- Satellite surface-temperature evidence has stated coverage and quality limitations and is not a direct measurement of recoverable heat. Scenarios are assumption-only estimates, not measured output or profit.
- Development-site screening and displayed search areas/distances are preliminary geographic indicators, not confirmation of parcel ownership, buildability, flood clearance, or engineering feasibility.
- E2E tests stub OpenStreetMap tiles to avoid network dependence; live basemap tile delivery was not validated by the local suite.
- During local Playwright teardown, Python on Windows logged a transient Proactor `ConnectionResetError`; all 76 tests passed and no browser-console errors were reported by the suite.
- Hosted service availability is an unresolved release gate, not a non-critical product limitation: both checked URLs were still serving 503 loading pages during this validation.
