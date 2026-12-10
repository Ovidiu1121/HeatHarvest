# HeatHarvest

Satellite-based industrial waste heat opportunity analysis platform.

HeatHarvest detects industrial surface heat in Landsat thermal data and matches each facility with potential heat consumers within 10 km. The pilot covers 5 plants in Ploiești (`data/pilot`).

## Project layout

| Folder | Contents |
|---|---|
| `backend/` | FastAPI API. No database: it reads the JSON and CSV files in `data/pilot`. |
| `frontend/` | React + Vite web app, with Playwright end-to-end tests in `frontend/e2e`. |
| `data/pilot/` | Published pilot data: facilities, consumers, Landsat anomalies. |
| `processing/satellite/` | Earth Engine pipeline that produces the Landsat data. See [its README](processing/satellite/README.md). |
| `processing/gis/` | Shared distance and 10 km radius search, used by the backend. |
| `docs/` | [API and data contract](docs/api-contract.md). |

## Prerequisites

- Python 3.12. Use 3.12 even if you have a newer Python installed.
- Node.js 22 and npm.
- Git.

The commands below are for PowerShell on Windows. On macOS or Linux, replace `.\.venv\Scripts\python.exe` with `.venv/bin/python`.

## Setup

Run this once after cloning.

### Backend

```powershell
cd backend
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install -r requirements-dev.txt
```

`requirements-dev.txt` includes the runtime packages plus `pypdf`, which the tests use. If pip times out on a slow connection, add `--timeout 120 --retries 10` and run it again.

### Frontend

```powershell
cd frontend
npm install
```

**Aerial imagery (optional).** The Explore map shows Esri World Imagery when the frontend has an ArcGIS Location Platform API key. Without a key it falls back to OpenStreetMap street tiles.

1. Create a free [ArcGIS Location Platform](https://location.arcgis.com/) account. ArcGIS Online accounts don't work for this.
2. Create an API key with the privilege **Location services > Basemaps > Static basemap tiles**. Restrict it to the site's address, because the key ships in the browser bundle.
3. Copy `frontend/.env.example` to `frontend/.env.local` and set `VITE_ARCGIS_API_KEY`. For a hosted build, set the same variable in the build environment.

The free tier covers a limited number of tiles; see [pricing](https://location.arcgis.com/pricing/). The map shows the required "Powered by Esri" credit and data sources in its corner.

## Run the app

Start the backend and the frontend in two terminals.

**Backend** (http://127.0.0.1:8000):

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload
```

You can browse the API docs at http://127.0.0.1:8000/docs.

**Frontend** (http://localhost:5173):

```powershell
cd frontend
npm run dev
```

Open the app at **http://localhost:5173**. Other addresses don't work:

- The backend only accepts requests from exactly `http://localhost:5173`.
- Opening the app at `http://127.0.0.1:5173` fails.
- If port 5173 is busy, Vite moves to 5174, and that fails too. Free port 5173 first.

## Tests

| What | Where to run | Command |
|---|---|---|
| Backend unit tests | `backend/` | `.\.venv\Scripts\python.exe -m unittest discover -s tests` |
| Frontend unit tests | `frontend/` | `npm test` |
| Frontend lint | `frontend/` | `npm run lint` |
| End-to-end tests | `frontend/` | `npm run test:e2e` |
| Radius search tests | repository root | `backend\.venv\Scripts\python.exe -m processing.gis.test_radius_search` |

### Backend unit tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m unittest discover -s tests
```

The tests cover every endpoint for all 5 pilot facilities, including the PDF reports. Expected values are read from `data/pilot`, so updating the pilot data doesn't require test changes. To run one file, add `-p test_pilot_facilities.py`.

### End-to-end tests (Playwright)

The end-to-end tests drive the real app in Chromium for all 5 facilities. They cover:

- the consumer panel and the map
- selecting a facility on the map
- downloading the PDF report, with and without a scenario
- the Opportunity Analysis page

They run locally only; there is no CI setup.

Before the first run, install the browser and set up the backend virtual environment (see [Setup](#setup)):

```powershell
cd frontend
npx playwright install chromium
```

Run the tests:

```powershell
cd frontend
npm run test:e2e
```

- **Servers:** Playwright starts a dedicated test backend on port 18040 and directs browser API requests to it. It starts the frontend on port 5173 or reuses a running frontend there. It stops the servers that it starts.
- **Map tiles:** the tests serve blank map tiles, so no internet connection is needed.
- **Console errors:** a test fails if the browser console shows any error.

Useful options:

```powershell
npm run test:e2e -- --headed               # watch the browser
npm run test:e2e -- --ui                   # interactive mode
npm run test:e2e -- -g plo_004             # only one facility
npx playwright show-report                 # HTML report of the last run
```

### Radius search tests

These are a plain script in `processing/gis`, not part of the backend suite. Run them from the repository root with the backend's Python:

```powershell
backend\.venv\Scripts\python.exe -m processing.gis.test_radius_search
```

It prints `ALL TESTS PASSED` when everything passes.

## AI assistant (optional)

HeatHarvest can show an assistant that explains the page you are on. It is **off by default**; with it off, nothing of it is shown or downloaded.

1. Copy `backend/.env.example` to `backend/.env` (git ignores it) and set the values:
   - `ASSISTANT_ENABLED=true` turns it on. `false` is the kill switch: set it and restart the backend.
   - A real model, with a pinned `ASSISTANT_MODEL`:
     - `ASSISTANT_PROVIDER=gemini` with `GEMINI_API_KEY` (from [Google AI Studio](https://aistudio.google.com/apikey)). Gemini has a free tier with daily limits; on it, Google may use what is sent to improve its products. Pick a model the [pricing page](https://ai.google.dev/gemini-api/docs/pricing) lists as free.
     - `ASSISTANT_PROVIDER=openai` with `OPENAI_API_KEY` (paid).
   - Optional `ASSISTANT_FALLBACK_MODEL`: a second model from the same provider, used when the main one is refused for quota or rate limits (HTTP 429). Gemini's free tier has small daily limits per model.
   - Or `ASSISTANT_PROVIDER=fake` for an offline assistant that answers from the knowledge cards by keyword (development and demos, no key, no cost; it does not understand the question).
   - Optional limits: `ASSISTANT_PER_CLIENT_PER_MINUTE` (10), `ASSISTANT_PER_CLIENT_PER_DAY` (100), `ASSISTANT_DAILY_REQUEST_CAP` (300), `ASSISTANT_TIMEOUT_S` (40), `ASSISTANT_MAX_OUTPUT_TOKENS` (600).
2. Start the backend with the file:

```powershell
cd backend
.\.venv\Scripts\python.exe -m uvicorn app.main:app --reload --env-file .env
```

The key stays on the backend; never put it in a `VITE_*` variable. On a paid account, the owner should also set a spending limit in the provider's dashboard; a question costs well under one US cent at "mini" or "flash" model prices (see the cost section of the design document). The API contract has an "AI assistant" section, and `docs/future/AI-Assistant-Implementation-Prompt.md` has the design.

The assistant's backend tests use a fake provider. A test against the real provider is skipped unless you opt in, and it uses the provider's quota (a few cents on a paid account):

```powershell
cd backend
$env:ASSISTANT_INTEGRATION = "1"; .\.venv\Scripts\python.exe -m unittest tests.test_assistant_api
```

It also needs `ASSISTANT_PROVIDER`, that provider's key and `ASSISTANT_MODEL` in the environment.

## Data and satellite pipeline

- **Data:** the backend serves what is published in `data/pilot`.
- **Pipeline:** the Landsat pipeline needs an Earth Engine project. Its setup is separate; see [processing/satellite/README.md](processing/satellite/README.md).
- **Shared rules:** changes to `data/pilot` or the shared models in `backend/app/models` follow the team rules in [docs/api-contract.md](docs/api-contract.md).
