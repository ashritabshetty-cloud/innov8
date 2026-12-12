from __future__ import annotations

from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import List

import pandas as pd
from sqlalchemy import func, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import logger
from app.models.audit_log import AuditLog
from app.models.datacenter import DataCenter
from app.models.grid_telemetry import GridTelemetry

INDIA_DATACENTERS: List[dict] = [
    {
        "code": "MUM-WE-01",
        "name": "Simulated candidate site — Mumbai",
        "city": "Mumbai",
        "state": "Maharashtra",
        "grid_zone": "IN-WE",
        "latitude": 19.0760,
        "longitude": 72.8777,
        "total_compute_units": 640,
        "max_power_kw": 2800.0,
        "pue": 1.32,
        "base_latency_ms": 11.5,
        "renewable_ppa_pct": 34.0,
        "tier": "Tier-IV",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
    {
        "code": "PUN-WE-02",
        "name": "Simulated candidate site — Pune",
        "city": "Pune",
        "state": "Maharashtra",
        "grid_zone": "IN-WE",
        "latitude": 18.5204,
        "longitude": 73.8567,
        "total_compute_units": 480,
        "max_power_kw": 2100.0,
        "pue": 1.29,
        "base_latency_ms": 14.0,
        "renewable_ppa_pct": 42.0,
        "tier": "Tier-III",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
    {
        "code": "BLR-SO-03",
        "name": "Simulated candidate site — Bengaluru",
        "city": "Bengaluru",
        "state": "Karnataka",
        "grid_zone": "IN-SO",
        "latitude": 12.9716,
        "longitude": 77.5946,
        "total_compute_units": 720,
        "max_power_kw": 3100.0,
        "pue": 1.24,
        "base_latency_ms": 15.2,
        "renewable_ppa_pct": 62.0,
        "tier": "Tier-IV",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
    {
        "code": "HYD-SO-04",
        "name": "Simulated candidate site — Hyderabad",
        "city": "Hyderabad",
        "state": "Telangana",
        "grid_zone": "IN-SO",
        "latitude": 17.3850,
        "longitude": 78.4867,
        "total_compute_units": 560,
        "max_power_kw": 2400.0,
        "pue": 1.27,
        "base_latency_ms": 16.5,
        "renewable_ppa_pct": 54.0,
        "tier": "Tier-III",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
    {
        "code": "MAA-SO-05",
        "name": "Simulated candidate site — Chennai",
        "city": "Chennai",
        "state": "Tamil Nadu",
        "grid_zone": "IN-SO",
        "latitude": 13.0827,
        "longitude": 80.2707,
        "total_compute_units": 440,
        "max_power_kw": 1950.0,
        "pue": 1.28,
        "base_latency_ms": 19.0,
        "renewable_ppa_pct": 58.0,
        "tier": "Tier-III",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
    {
        "code": "DEL-NO-06",
        "name": "Simulated candidate site — Delhi NCR",
        "city": "Noida",
        "state": "Uttar Pradesh",
        "grid_zone": "IN-NO",
        "latitude": 28.5355,
        "longitude": 77.3910,
        "total_compute_units": 600,
        "max_power_kw": 2650.0,
        "pue": 1.36,
        "base_latency_ms": 13.0,
        "renewable_ppa_pct": 28.0,
        "tier": "Tier-IV",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
    {
        "code": "CCU-EA-07",
        "name": "Simulated candidate site — Kolkata",
        "city": "Kolkata",
        "state": "West Bengal",
        "grid_zone": "IN-EA",
        "latitude": 22.5726,
        "longitude": 88.3639,
        "total_compute_units": 320,
        "max_power_kw": 1450.0,
        "pue": 1.44,
        "base_latency_ms": 22.0,
        "renewable_ppa_pct": 14.0,
        "tier": "Tier-III",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
    {
        "code": "GAU-NE-08",
        "name": "Simulated candidate site — Guwahati",
        "city": "Guwahati",
        "state": "Assam",
        "grid_zone": "IN-NE",
        "latitude": 26.1445,
        "longitude": 91.7362,
        "total_compute_units": 220,
        "max_power_kw": 980.0,
        "pue": 1.26,
        "base_latency_ms": 34.0,
        "renewable_ppa_pct": 78.0,
        "tier": "Tier-III",
        "data_residency_zone": "IN-MAIN",
        "is_active": True,
    },
]


def seed_datacenters(db: Session) -> List[DataCenter]:
    existing_count = db.scalar(select(func.count(DataCenter.id))) or 0
    if existing_count > 0:
        return list(db.scalars(select(DataCenter).order_by(DataCenter.id)).all())

    created: List[DataCenter] = []
    for item in INDIA_DATACENTERS:
        enriched = dict(item)
        enriched.setdefault("total_cpu_cores", item["total_compute_units"] * 4)
        enriched.setdefault("total_ram_gb", item["total_compute_units"] * 16)
        dc = DataCenter(**enriched)
        db.add(dc)
        created.append(dc)
    db.commit()
    for dc in created:
        db.refresh(dc)
    logger.info("Seeded %d Indian data centres into database.", len(created))
    return created


def seed_grid_telemetry(db: Session, hours_per_zone: int = 168) -> int:
    existing_count = db.scalar(select(func.count(GridTelemetry.id))) or 0
    if existing_count > 0:
        return existing_count

    settings = get_settings()
    raw_csv: Path = settings.raw_data_dir / "india_grid_telemetry.csv"
    if not raw_csv.exists():
        # Dynamically invoke baseline dataset generator if not yet generated
        from scripts.generate_baseline_data import save_baseline_datasets

        save_baseline_datasets(days=60)

    df = pd.read_csv(raw_csv)
    df["recorded_at"] = pd.to_datetime(df["recorded_at"], utc=True)
    df["source_timestamp"] = pd.to_datetime(df["source_timestamp"], utc=True)

    # Shift timestamps cleanly so the fallback dataset ends at the current UTC hour
    max_ts = df["recorded_at"].max()
    now_hour = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    delta = now_hour - max_ts.to_pydatetime()
    df["recorded_at"] = df["recorded_at"] + delta
    df["source_timestamp"] = now_hour

    # Keep latest `hours_per_zone` per region in PostgreSQL for fast API queries
    df = df.sort_values(["grid_zone", "recorded_at"])
    recent_df = df.groupby("grid_zone", group_keys=False).tail(hours_per_zone)

    objs = [
        GridTelemetry(
            grid_zone=str(row["grid_zone"]),
            recorded_at=row["recorded_at"].to_pydatetime(),
            carbon_intensity_gco2_kwh=float(row["carbon_intensity_gco2_kwh"]),
            renewable_pct=float(row["renewable_pct"]),
            solar_mw=float(row["solar_mw"]),
            wind_mw=float(row["wind_mw"]),
            hydro_mw=float(row["hydro_mw"]),
            thermal_mw=float(row["thermal_mw"]),
            nuclear_mw=float(row["nuclear_mw"]),
            demand_mw=float(row["demand_mw"]),
            temperature_c=float(row["temperature_c"]),
            is_fallback=bool(row["is_fallback"]),
            source_name=str(row["source_name"]),
            source_timestamp=row["source_timestamp"].to_pydatetime(),
        )
        for _, row in recent_df.iterrows()
    ]
    db.bulk_save_objects(objs)
    db.commit()
    logger.info("Seeded %d hourly grid telemetry rows across 5 India zones.", len(objs))
    return len(objs)


def seed_initial_workloads_and_simulation(db: Session) -> None:
    from app.models.simulation_run import SimulationRun
    from app.models.workload import Workload
    from app.services.simulation_service import create_and_run_simulation
    from app.services.workload_service import create_and_schedule_workload
    from app.schemas.simulation import SimulationCreateRequest
    from app.schemas.workload import WorkloadCreate

    wl_count = db.scalar(select(func.count(Workload.id))) or 0
    if wl_count == 0:
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        dcs = {dc.code: dc for dc in db.scalars(select(DataCenter)).all()}

        starter_jobs = [
            WorkloadCreate(
                name="IndicLLM-7B Finetune Checkpoint",
                workload_type="ai_training",
                priority="high",
                required_compute_units=96,
                estimated_power_kw=185.0,
                duration_hours=6,
                earliest_start=now,
                deadline=now + timedelta(hours=24),
                max_latency_ms=40.0,
                eligible_zones=["ALL"],
                preferred_datacenter_id=dcs["DEL-NO-06"].id if "DEL-NO-06" in dcs else None,
                is_interruptible=True,
                auto_schedule=True,
            ),
            WorkloadCreate(
                name="UPI Fraud Graph Nightly ETL",
                workload_type="batch_etl",
                priority="medium",
                required_compute_units=64,
                estimated_power_kw=95.0,
                duration_hours=4,
                earliest_start=now,
                deadline=now + timedelta(hours=20),
                max_latency_ms=35.0,
                eligible_zones=["IN-WE", "IN-SO"],
                preferred_datacenter_id=dcs["MUM-WE-01"].id if "MUM-WE-01" in dcs else None,
                is_interruptible=True,
                auto_schedule=True,
            ),
            WorkloadCreate(
                name="Monsoon Radar WRF Weather Ensemble",
                workload_type="risk_simulation",
                priority="medium",
                required_compute_units=80,
                estimated_power_kw=140.0,
                duration_hours=5,
                earliest_start=now + timedelta(hours=1),
                deadline=now + timedelta(hours=30),
                max_latency_ms=50.0,
                eligible_zones=["ALL"],
                preferred_datacenter_id=dcs["CCU-EA-07"].id if "CCU-EA-07" in dcs else None,
                is_interruptible=True,
                auto_schedule=True,
            ),
            WorkloadCreate(
                name="Genomics Variant Alignment Batch",
                workload_type="genomics_pipeline",
                priority="low",
                required_compute_units=48,
                estimated_power_kw=72.0,
                duration_hours=6,
                earliest_start=now,
                deadline=now + timedelta(hours=36),
                max_latency_ms=45.0,
                eligible_zones=["IN-SO", "IN-NE"],
                preferred_datacenter_id=dcs["BLR-SO-03"].id if "BLR-SO-03" in dcs else None,
                is_interruptible=True,
                auto_schedule=True,
            ),
        ]

        for job in starter_jobs:
            create_and_schedule_workload(db, job)

    sim_count = db.scalar(select(func.count(SimulationRun.id))) or 0
    if sim_count == 0:
        create_and_run_simulation(
            db,
            SimulationCreateRequest(
                name="India 48h Baseline Fleet Benchmark",
                scenario_type="mixed_batch",
                duration_hours=48,
                workload_count=24,
                grid_zone_filter="ALL",
            ),
        )

    audit_count = db.scalar(select(func.count(AuditLog.id))) or 0
    if audit_count == 0:
        db.add(
            AuditLog(
                event_type="SYSTEM_BOOTSTRAP",
                entity_type="platform",
                entity_id="greensched-v1",
                message="Initialised Indian data centres, fallback telemetry, and baseline ML scheduler.",
                details_json={"datacenters": 8, "zones": 5},
            )
        )
        db.commit()


def ensure_seed_data(db: Session) -> None:
    """Idempotently seed all reference data, telemetry, starter workloads, and baseline simulation."""
    seed_datacenters(db)
    seed_grid_telemetry(db)
    seed_initial_workloads_and_simulation(db)
