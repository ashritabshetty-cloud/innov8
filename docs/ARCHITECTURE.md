# GreenSched AI Architecture

GreenSched AI separates concerns cleanly into four independent layers:

1. **Frontend (`frontend/`)**
   - Built with **React 18 + Vite + TypeScript**, **Tailwind CSS**, reusable **shadcn/ui** components, **Recharts**, **React Leaflet**, and **Framer Motion**.
   - Communicates exclusively over versioned REST APIs (`/api/v1/*`).
   - Displays a persistent `FallbackBanner` with exact dataset source and timestamp whenever live external grid APIs are unconfigured or unreachable.

2. **Backend API & Domain Services (`backend/app/`)**
   - **FastAPI** routers (`api/endpoints/*`) enforce Pydantic v2 schema validation and return structured JSON errors via `core/exceptions.py`.
   - **Services** (`services/`) coordinate PostgreSQL queries, ML forecasts, multi-constraint optimization (`scheduler.py`), and SimPy simulations (`simulation_service.py`).
   - **Database** (`database/`, `models/`, `alembic/`) uses **SQLAlchemy 2.0** + **PostgreSQL** (`psycopg`) with **Alembic** schema migrations.

3. **Machine Learning Carbon Forecasting (`backend/app/ml/`)**
   - `features.py` engineers cyclical IST time-of-day features, solar elevation window proxies, weekend indicators, and autoregressive lag/rolling carbon intensity features across India's 5 regional grids (`IN-WE`, `IN-SO`, `IN-NO`, `IN-EA`, `IN-NE`).
   - `trainer.py` benchmarks **XGBoostRegressor** vs **RandomForestRegressor** on a strict chronological 80/20 split and persists the best model + metadata to `ml_models/`.
   - `forecaster.py` performs recursive multi-step 24h–96h carbon intensity forecasting with prediction intervals.

4. **Discrete-Event Cluster Simulation (`backend/app/simulation/`)**
   - `engine.py` uses **SimPy** (`simpy.Environment` and `simpy.Container`) to model finite compute capacity pools across Indian data centres.
   - Executes side-by-side comparisons between **Baseline Carbon-Unaware Execution** and **GreenSched Spatiotemporal Scheduling**, tracking emissions (kg CO2), SLA deadline adherence, queue wait times, and per-DC utilization.
