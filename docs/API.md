# GreenSched AI REST API Reference

Base URL: `http://localhost:8000/api/v1`  
Interactive OpenAPI Docs: `http://localhost:8000/docs` (Swagger UI) and `http://localhost:8000/redoc` (ReDoc).

## Endpoints

### Health
- `GET /health` — Verifies PostgreSQL connectivity, loaded ML model status, and grid telemetry mode.

### India Grid Telemetry
- `GET /grid/status` — Returns latest carbon intensity (`gCO2eq/kWh`), renewable share, generation mix (solar/wind/hydro/thermal/nuclear MW), and `source_meta` (`is_fallback`, `source_name`, `source_timestamp`) for all 5 Indian grid zones (`IN-WE`, `IN-SO`, `IN-NO`, `IN-EA`, `IN-NE`).
- `GET /grid/history?grid_zone=IN-SO&hours=48` — Returns historical hourly telemetry for the specified zone.

### ML Carbon Forecasting
- `GET /forecasts?grid_zone=IN-SO&horizon_hours=48&window_hours=4` — Returns hourly XGBoost/Scikit-learn carbon intensity predictions, uncertainty bounds, Top-3 cleanest contiguous windows, and model benchmark metrics.

### Data Centres
- `GET /datacenters?grid_zone=ALL&active_only=false` — Lists all 8 Indian data centres with free compute units, PUE, latency, and regional grid carbon intensity.
- `PATCH /datacenters/{id}` — Updates active status, compute capacity, or renewable PPA %.

### Workload Scheduling & Optimization
- `GET /workloads?status=ALL&grid_zone=ALL` — Lists persisted workloads and their ranked schedule recommendations.
- `POST /workloads` — Submits a flexible workload, validates deadline/latency/capacity constraints, computes Top-5 optimal `(datacenter, start_time)` candidates, and persists the schedule to PostgreSQL.
- `POST /workloads/{id}/optimize` — Switches a workload to a specific recommendation ID or datacentre ID.
- `PATCH /workloads/{id}/status?new_status=completed` — Transitions workload lifecycle status (`pending`, `scheduled`, `running`, `completed`, `cancelled`).
- `DELETE /workloads/{id}` — Deletes a workload from PostgreSQL.

### SimPy Cluster Simulation
- `GET /simulations?limit=20` — Lists saved SimPy simulation runs.
- `POST /simulations` — Runs a side-by-side SimPy baseline vs GreenSched cluster simulation and persists timeline & per-DC utilization results.

### Analytics & Audit
- `GET /analytics/overview` — Returns fleet-wide carbon savings, utilization, cleanest/heaviest grid regions, and regional workload distribution.
- `GET /analytics/audit-logs?limit=50` — Returns immutable audit log entries.
