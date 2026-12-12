# GreenSched AI

**GreenSched AI** is a full-stack, carbon-aware workload scheduling platform for data centres in India. It predicts cleaner electricity periods across India's 5 regional electricity grids (`IN-WE`, `IN-SO`, `IN-NO`, `IN-EA`, `IN-NE`), recommends optimal execution windows and eligible Indian data centres while respecting deadlines, latency, and compute capacity, and benchmarks cluster performance with a **SimPy** discrete-event simulator.

## Key Capabilities

- **ML Carbon Forecasting (`XGBoost` & `Scikit-learn`)**: Trains on 60 days of hourly Indian regional grid telemetry (`CEA CO2 Baseline v19.0 & POSOCO Regional Fallback Dataset`) and predicts 24hâ€“72h carbon intensity with uncertainty bounds and Top-3 cleanest execution windows.
- **Multi-Constraint Workload Optimizer**: Evaluates eligible Indian data centres across PUE, compute unit availability, latency ceilings, grid residency zones, and hard SLA deadlines.
- **SimPy Discrete-Event Cluster Simulator**: Compares carbon-unaware immediate scheduling vs GreenSched spatiotemporal scheduling under finite `simpy.Container` compute pools.
- **Reproducible Hackathon Demo Mode**: Runs Traditional, Carbon-aware and Multi-region policies against a fixed-seed, explicitly assumed sample grid dataset. Each run and hourly metric is persisted; no demo value is presented as measured electricity data.
- **Honest Telemetry Provenance**: When no live `ELECTRICITY_MAPS_API_KEY` is configured (or if the external API is unreachable), all API responses and UI pages display a clearly labelled fallback telemetry banner with dataset source and timestamp.
- **Full Persistence**: PostgreSQL + SQLAlchemy 2.0 + Alembic migrations for DataCentres, GridTelemetry, Workloads, ScheduleRecommendations, SimulationRuns, and AuditLogs.

## Project Structure

```text
GreenSched-AI/
  frontend/             # React + Vite + TypeScript + Tailwind + shadcn/ui + Recharts + React Leaflet
  backend/
    app/
      api/              # FastAPI versioned routes (/api/v1/*)
      core/             # Config, structured logging, exception handlers
      database/         # SQLAlchemy engine/session, Base, idempotent seed
      ml/               # Feature engineering, XGBoost/RF trainer, recursive forecaster
      models/           # PostgreSQL ORM models
      schemas/          # Pydantic v2 request/response schemas
      services/         # Grid telemetry, optimizer, workload, simulation, analytics
      simulation/       # SimPy discrete-event cluster simulation engine
    alembic/            # Database migrations
    tests/              # Pytest API, ML, scheduler & simulation tests
  data/
    raw/                # Baseline India grid telemetry CSV
    processed/          # Engineered ML feature matrix CSV
  ml_models/            # Persisted carbon_forecaster.joblib & model_metadata.json
  scripts/              # Baseline data generator, ML trainer, Windows setup/dev scripts
  docs/                 # Architecture & API documentation
  docker-compose.yml    # PostgreSQL + FastAPI + Vite full-stack containers
  .env.example
```

## Quick Start on Windows

Prerequisites: Python 3.10 through 3.13 and Node.js 20 LTS or newer. Setup prefers Python 3.13 when it is installed because the pinned scientific packages do not provide compatible wheels for Python 3.14. The local demo uses SQLite and stores its database in `data/greensched_local.db`; no database server or PostgreSQL account is needed. PostgreSQL can still be used by setting `DATABASE_URL` in `.env` to a PostgreSQL connection string.

Do not commit `.env`.

1. Open PowerShell in the `GreenSched-AI` folder.
2. If PowerShell blocks local scripts, run `Set-ExecutionPolicy -Scope Process Bypass` in each PowerShell window you use for setup or running the app.
3. Run `.\scripts\setup_windows.ps1`. Setup installs Python and frontend dependencies and generates the baseline model data. In SQLite mode, the backend creates its tables automatically at startup.
4. Open **two PowerShell windows** in the `GreenSched-AI` folder. In the first, run `.\scripts\start_backend.ps1`. In the second, run `.\scripts\start_frontend.ps1`. Keep both windows open while using the app; press Ctrl+C in each to stop its server.

You can instead run `.\scripts\run_dev.ps1` once to open both server windows for you.

- Frontend: http://localhost:5173
- Backend health: http://localhost:8000/api/v1/health
- API documentation: http://localhost:8000/docs
- Local database: `data/greensched_local.db`

The local SQLite database file is created automatically the first time the backend starts. If switching from PostgreSQL, set `DATABASE_URL=sqlite:///data/greensched_local.db` in `.env` and restart the backend.

Use **Demo Mode** in the left navigation for the three-policy presentation. It uses dataset `greensched-india-grid-demo-v1`, seed `42`, assumed diurnal grid profiles and assumed virtual-site capacity. The endpoint `POST /api/v1/simulations/demo` runs and persists all three scenarios.

To build the frontend, run `npm.cmd run build` from `frontend`. To run backend tests, run `backend\\.venv\\Scripts\\python.exe -m pytest -q` from `backend`.

## Running Tests

```powershell
cd backend
.\.venv\Scripts\python.exe -m pytest -v
```

---

## Real Indian Electricity Data Integration

GreenSched AI includes a real, provenance-tracked electricity data ingestion pipeline located in `backend/app/services/ingestion/`:

- `data_validator.py` â€” UTC timezone normalization, `Asia/Kolkata` display formatting, physical-bounds validation, null preservation (never invents missing values), and deduplication.
- `electricity_maps_service.py` â€” Electricity Maps REST integration (`/v3/carbon-intensity/latest`, `/v3/carbon-intensity/history`, `/v4/carbon-intensity/forecast`, `/v3/power-breakdown/latest`).
- `india_energy_service.py` â€” India Energy Atlas (`energymap.in`) REST integration (`/api/health`, `/developer/v1/grid/demand/latest`, `/developer/v1/carbon-intensity/latest`, and optional tier-gated `/v1/carbon-intensity/latest/{state}`).
- `cea_data_service.py` â€” Central Electricity Authority (CEA) via Open Government Data (`api.data.gov.in/resource/{resource_id}`) with `offset`/`limit` pagination and official downloaded CSV ingestion from `data/cea/`.
- `data_ingestion.py` â€” Orchestrator persisting into `electricity_data`, `energy_mix`, and `data_sources` PostgreSQL tables with explicit `live`, `stale_cache`, and `demo` modes.
- `data_scheduler.py` â€” Configurable periodic `asyncio` ingestion scheduler integrated into FastAPI's lifespan.

### Coverage Across Indian States & Grid Zones

| Source | Coverage | Update Frequency | Notes |
| --- | --- | --- | --- |
| **Electricity Maps API** | `IN-SO`, `IN-WE`, `IN-NO`, `IN-EA`, `IN-NE`, `IN` | Hourly | RLDC regional grid granularity (actual, estimated & forecast). Does not expose state-level slugs directly. |
| **India Energy Atlas** (`energymap.in`) | National (`IN`) + State slugs (Pro/Institutional/Enterprise tiers) | Hourly / Real-time model | Carbon intensity is model-derived (`is_estimated=true`) using CEA emission factors. |
| **CEA via `data.gov.in` & CSV** | Karnataka, Maharashtra, Tamil Nadu, Telangana, Andhra Pradesh, Gujarat, Rajasthan, Delhi, Uttar Pradesh, West Bengal | Monthly | Official monthly generation, installed capacity, and fuel-wise statistics. |

### Environment Variables

Configure these in `.env` (see `.env.example`):

- **Electricity Maps API** (`https://app.electricitymaps.com/docs`):
  - `ELECTRICITY_MAPS_API_KEY` â€” Sent via `auth-token` header.
  - `ELECTRICITY_MAPS_BASE_URL` â€” Default `https://api.electricitymaps.com/v3`.
- **India Energy Atlas** (`https://www.energymap.in/data`):
  - `INDIA_ENERGY_ATLAS_API_KEY` â€” Sent via `X-API-Key` header.
  - `INDIA_ENERGY_ATLAS_BASE_URL` â€” Default `https://api.energymap.in`.
  - `INDIA_ENERGY_ATLAS_ENABLE_STATE_ENDPOINTS` â€” Set `true` only if your API tier unlocks `/v1/carbon-intensity/latest/{state}` (`false` by default).
- **Central Electricity Authority (`https://data.gov.in/`)**:
  - `DATA_GOV_IN_API_KEY` â€” OGD API key passed via `api-key` query parameter.
  - `DATA_GOV_IN_BASE_URL` â€” Default `https://api.data.gov.in/resource`.
  - `CEA_GENERATION_RESOURCE_ID`, `CEA_CAPACITY_RESOURCE_ID`, `CEA_RENEWABLE_RESOURCE_ID` â€” Dataset UUIDs from `data.gov.in`.
  - `CEA_CSV_DIR` â€” Local directory for official CEA CSV downloads (default `../data/cea`).
- **Scheduler & Staleness Controls**:
  - `ENABLE_INGESTION_SCHEDULER` (`true`/`false`), `INGESTION_INTERVAL_MINUTES` (`15`), `STALE_THRESHOLD_MINUTES` (`90`), `GRID_API_TIMEOUT_SECONDS` (`8`).

### Ingestion REST Endpoints

- `GET /api/v1/ingestion/sources` â€” View registered sources (`electricity_maps`, `india_energy_atlas`, `cea_data_gov_in`), last sync timestamps, and errors.
- `GET /api/v1/ingestion/electricity` â€” Query persisted `ElectricityData` & `EnergyMix` with explicit `mode` (`live` | `stale_cache` | `demo`), `is_stale`, and `Asia/Kolkata` timestamps.
- `GET /api/v1/ingestion/coverage` â€” Inspect coverage across all 10 supported Indian states and 5 RLDC zones.
- `POST /api/v1/ingestion/sync` â€” Trigger an immediate ingestion sync across configured sources.
