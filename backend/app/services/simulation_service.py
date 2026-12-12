from __future__ import annotations

from datetime import datetime, timezone
import math
from typing import Dict, List

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.exceptions import SchedulingConstraintError
from app.ml.features import GRID_ZONES
from app.ml.forecaster import FALLBACK_SOURCE_LABEL, forecaster
from app.models.audit_log import AuditLog
from app.models.datacenter import DataCenter
from app.models.simulation_run import SimulationRun
from app.models.simulation_metric import SimulationMetric
from app.models.workload import Workload
from app.schemas.simulation import SimulationCreateRequest, SimulationRunRead
from app.services.grid_service import get_zone_history_dicts
from app.simulation.engine import (
    SimDataCenterSpec,
    SimWorkloadSpec,
    run_comparative_simulation,
)
from app.simulation.workload_generator import build_workload_specs

# Deterministic benchmark workload templates representing realistic Indian enterprise compute mixes
BENCHMARK_TEMPLATES = [
    ("IndicBERT Pretrain Batch", "ai_training", 96, 175.0, 6, 22, 35.0, ["ALL"]),
    ("UPI Settlement Reconciliation", "batch_etl", 64, 92.0, 4, 18, 25.0, ["IN-WE", "IN-SO"]),
    ("Monsoon Flood Forecast WRF", "risk_simulation", 80, 145.0, 5, 24, 45.0, ["ALL"]),
    ("OTT 4K Regional Transcode", "video_transcode", 48, 78.0, 3, 16, 30.0, ["IN-WE", "IN-SO", "IN-NO"]),
    ("Genomics Exome Alignment", "genomics_pipeline", 64, 110.0, 6, 30, 50.0, ["ALL"]),
    ("Nightly CI/CD Regression Farm", "ci_cd_build", 32, 54.0, 2, 14, 28.0, ["ALL"]),
]


def _build_scenario_workloads(
    db: Session,
    req: SimulationCreateRequest,
    dcs: List[DataCenter],
) -> List[SimWorkloadSpec]:
    if req.scenario_type == "persisted_queue":
        db_jobs = list(db.scalars(select(Workload).order_by(Workload.id)).all())
        if db_jobs:
            now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
            specs: List[SimWorkloadSpec] = []
            for idx, job in enumerate(db_jobs):
                arr = max(0, int((job.earliest_start - now).total_seconds() // 3600))
                dl = max(arr + job.duration_hours + 1, int((job.deadline - now).total_seconds() // 3600))
                specs.append(
                    SimWorkloadSpec(
                        id=job.id,
                        name=job.name,
                        workload_type=job.workload_type,
                        required_compute_units=job.required_compute_units,
                        estimated_power_kw=job.estimated_power_kw,
                        duration_hours=job.duration_hours,
                        arrival_hour=min(arr, max(0, req.duration_hours - job.duration_hours - 1)),
                        deadline_hour=min(dl, req.duration_hours),
                        max_latency_ms=job.max_latency_ms,
                        eligible_zones=job.eligible_zones or ["ALL"],
                        preferred_datacenter_id=job.preferred_datacenter_id,
                    )
                )
            return specs

    return build_workload_specs(req, dcs, BENCHMARK_TEMPLATES)


def _persist_simulation_result(
    db: Session,
    req: SimulationCreateRequest,
    result: Dict,
    source_label: str,
) -> SimulationRunRead:
    sim_run = SimulationRun(
        name=req.name,
        scenario_type=req.scenario_type,
        duration_hours=req.duration_hours,
        workload_count=len(result["summary"]["optimized_workload_outcomes"]),
        grid_zone_filter=req.grid_zone_filter,
        baseline_emissions_kg=result["baseline_emissions_kg"],
        optimized_emissions_kg=result["optimized_emissions_kg"],
        carbon_savings_kg=result["carbon_savings_kg"],
        savings_pct=result["savings_pct"],
        baseline_sla_met_pct=result["baseline_sla_met_pct"],
        optimized_sla_met_pct=result["optimized_sla_met_pct"],
        avg_wait_hours=result["avg_wait_hours"],
        peak_power_kw=result["peak_power_kw"],
        summary_json=result["summary"],
        config_json=req.model_dump(),
        timeline_json=result["timeline"],
        datacenter_utilization_json=result["datacenter_utilization"],
        data_source=source_label,
    )
    db.add(sim_run)
    db.flush()

    for point in result["timeline"]:
        db.add(SimulationMetric(
            simulation_run_id=sim_run.id,
            data_center_id=None,
            hour_offset=point["hour_offset"],
            frame_at=datetime.fromisoformat(point["timestamp"].replace("Z", "+00:00")),
            baseline_energy_kwh=max(0.0, point["baseline_power_kw"]),
            optimized_energy_kwh=max(0.0, point["optimized_power_kw"]),
            baseline_emissions_kg=max(0.0, point["baseline_emissions_kg"]),
            optimized_emissions_kg=max(0.0, point["optimized_emissions_kg"]),
            active_workloads=max(0, point["optimized_active_jobs"]),
            average_carbon_intensity_gco2_kwh=max(0.0, point["avg_grid_carbon_gco2_kwh"]),
        ))

    db.add(AuditLog(
        event_type="SIMULATION_EXECUTED",
        entity_type="simulation_run",
        entity_id=str(sim_run.id),
        message=(
            f"Executed SimPy '{req.scenario_type}' ({sim_run.workload_count} workloads, "
            f"{req.duration_hours}h): saved {result['carbon_savings_kg']:.2f} kg CO2 "
            f"({result['savings_pct']:.1f}%)."
        ),
        details_json={"savings_pct": result["savings_pct"], "workload_count": sim_run.workload_count},
    ))
    db.commit()
    db.refresh(sim_run)
    return SimulationRunRead.model_validate(sim_run)


def create_and_run_simulation(db: Session, req: SimulationCreateRequest) -> SimulationRunRead:
    dc_stmt = select(DataCenter).where(DataCenter.is_active.is_(True))
    if req.grid_zone_filter != "ALL":
        dc_stmt = dc_stmt.where(DataCenter.grid_zone == req.grid_zone_filter)

    dcs = list(db.scalars(dc_stmt.order_by(DataCenter.id)).all())
    # This twin models only the four configurable virtual city nodes presented in the UI.
    twin_cities = {"Bengaluru", "Mumbai", "Hyderabad", "Chennai"}
    dcs = [dc for dc in dcs if dc.city in twin_cities]
    if not dcs:
        raise SchedulingConstraintError(
            f"No active data centres found for filter '{req.grid_zone_filter}'."
        )

    sim_dcs = [
        SimDataCenterSpec(
            id=dc.id,
            code=dc.code,
            name=dc.name,
            city=dc.city,
            grid_zone=dc.grid_zone,
            total_compute_units=dc.total_compute_units,
            max_power_kw=dc.max_power_kw,
            pue=dc.pue,
            base_latency_ms=dc.base_latency_ms,
        )
        for dc in dcs
    ]

    # Load ML predicted carbon intensity curves for the simulation horizon
    anchor = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    carbon_curves: Dict[str, List[float]] = {}
    source_label = FALLBACK_SOURCE_LABEL

    active_zones = sorted({dc.grid_zone for dc in dcs}) or GRID_ZONES
    for zone in active_zones:
        hist, _, src_name, _ = get_zone_history_dicts(db, zone, limit=48)
        source_label = src_name
        preds = forecaster.forecast_zone(
            grid_zone=zone,
            history_records=hist,
            horizon_hours=req.duration_hours + 24,
            start_time=anchor,
        )
        carbon_curves[zone] = [float(p["predicted_carbon_gco2_kwh"]) for p in preds]

    workloads = _build_scenario_workloads(db, req, dcs)
    result = run_comparative_simulation(
        datacenters=sim_dcs,
        workloads=workloads,
        carbon_curves=carbon_curves,
        duration_hours=req.duration_hours,
        start_time=anchor,
        scheduler_mode=req.scheduler_mode,
        renewable_availability_pct=req.renewable_availability_pct,
    )

    return _persist_simulation_result(db, req, result, source_label)


def create_demo_comparison(db: Session) -> List[SimulationRunRead]:
    """Run a reproducible three-policy demo using explicitly assumed sample grid profiles."""
    twin_cities = {"Bengaluru", "Mumbai", "Hyderabad", "Chennai"}
    dcs = list(db.scalars(
        select(DataCenter).where(DataCenter.is_active.is_(True)).order_by(DataCenter.id)
    ).all())
    dcs = [dc for dc in dcs if dc.city in twin_cities]
    if not dcs:
        raise SchedulingConstraintError("Configure the four virtual twin city nodes before running Demo Mode.")

    sim_dcs = [SimDataCenterSpec(
        id=dc.id, code=dc.code, name=dc.name, city=dc.city, grid_zone=dc.grid_zone,
        total_compute_units=dc.total_compute_units, max_power_kw=dc.max_power_kw,
        pue=dc.pue, base_latency_ms=dc.base_latency_ms,
    ) for dc in dcs]
    source_label = "GreenSched reproducible sample dataset v1 (assumed; not measured)"
    seed = 42
    base_request = SimulationCreateRequest(
        name="GreenSched Hackathon Demo · Traditional",
        scenario_type="mixed_batch",
        duration_hours=48,
        workload_count=32,
        grid_zone_filter="ALL",
        scheduler_mode="traditional",
        arrival_rate_per_hour=1.4,
        flexibility_pct=65,
        renewable_availability_pct=48,
        deadline_slack_hours=12,
        random_seed=seed,
    )
    workloads = build_workload_specs(base_request, sim_dcs, BENCHMARK_TEMPLATES)
    anchor = datetime(2025, 1, 1, tzinfo=timezone.utc)
    carbon_curves = {
        zone: [
            round(base + 54 * math.sin((hour - phase) * 2 * math.pi / 24), 2)
            for hour in range(96)
        ]
        for zone, base, phase in (("IN-WE", 560.0, 2), ("IN-SO", 445.0, 9))
    }

    scenarios = [
        ("Traditional scheduling", "traditional"),
        ("Carbon-aware scheduling", "carbon"),
        ("Multi-region intelligent scheduling", "multi_region"),
    ]
    saved = []
    for label, scheduler_mode in scenarios:
        req = base_request.model_copy(update={
            "name": f"GreenSched Hackathon Demo · {label}",
            "scheduler_mode": scheduler_mode,
        })
        result = run_comparative_simulation(
            datacenters=sim_dcs,
            workloads=workloads,
            carbon_curves=carbon_curves,
            duration_hours=req.duration_hours,
            start_time=anchor,
            scheduler_mode=scheduler_mode,
            renewable_availability_pct=req.renewable_availability_pct,
        )
        req_dump = req.model_dump()
        req_dump["demo_mode"] = True
        req_dump["sample_dataset"] = "greensched-india-grid-demo-v1"
        req_dump["assumptions"] = {
            "carbon_intensity_gco2_kwh": "illustrative diurnal profiles by grid zone",
            "renewable_availability_pct": req.renewable_availability_pct,
            "candidate_sites": "four virtual city nodes with configured assumed capacity",
            "random_seed": seed,
            "measured_data_used": False,
        }
        response = _persist_simulation_result(db, req, result, source_label)
        row = db.get(SimulationRun, response.id)
        row.config_json = req_dump
        db.commit()
        db.refresh(row)
        saved.append(SimulationRunRead.model_validate(row))
    return saved


def list_simulation_runs(db: Session, limit: int = 20) -> List[SimulationRunRead]:
    rows = list(
        db.scalars(select(SimulationRun).order_by(desc(SimulationRun.created_at)).limit(limit)).all()
    )
    return [SimulationRunRead.model_validate(r) for r in rows]
