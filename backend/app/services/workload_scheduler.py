"""Intelligent multi-objective workload scheduler orchestrating optimization, simulation, and persistence."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.ml.carbon_prediction import generate_region_forecast
from app.ml.feature_engineering import IST
from app.models.audit_log import AuditLog
from app.models.datacenter import DataCenter
from app.models.schedule_recommendation import ScheduleRecommendation
from app.models.scheduler_history import SchedulerHistory
from app.models.scheduling_result import SchedulingResult
from app.models.workload import Workload
from app.schemas.intelligent_scheduler import (
    BatchSimulateRequest,
    BatchSimulateResponse,
    BatchWorkloadResult,
    SchedulerHistoryRead,
    SchedulerOptimizeResponse,
    SchedulerRecommendationItem,
    SchedulerWorkloadInput,
)
from app.services.location_optimizer import optimize_single_workload
from app.services.resource_allocator import (
    ResourceAllocationState,
    load_persisted_allocation_state,
)
from app.services.scheduling_constraints import floor_utc_hour


def optimize_and_persist_workload(
    db: Session,
    payload: SchedulerWorkloadInput,
) -> SchedulerOptimizeResponse:
    """Optimize a single workload across Indian data centres and persist full history."""
    dcs = list(db.scalars(select(DataCenter).order_by(DataCenter.id)).all())
    alloc_state = load_persisted_allocation_state(db, dcs)

    result = optimize_single_workload(
        db=db,
        workload=payload,
        all_dcs=dcs,
        alloc_state=alloc_state,
        top_k=5,
    )

    saved_workload_id = None
    if result["feasible"] and payload.save_workload:
        selected_dc: DataCenter = result["selected_dc"]
        dur = payload.estimated_duration_hours
        power_kw = round(payload.estimated_energy_kwh / max(1, dur), 2)
        compute_units = max(4, payload.cpu_cores // 4)

        wl = Workload(
            name=payload.workload_name,
            workload_type="ai_training",
            priority=payload.priority,
            required_compute_units=compute_units,
            cpu_cores_required=payload.cpu_cores,
            ram_gb_required=payload.ram_gb,
            estimated_power_kw=power_kw,
            estimated_energy_kwh=payload.estimated_energy_kwh,
            duration_hours=dur,
            earliest_start=floor_utc_hour(payload.earliest_execution_time),
            deadline=floor_utc_hour(payload.deadline),
            max_latency_ms=60.0,
            eligible_zones=payload.allowed_locations,
            assigned_datacenter_id=selected_dc.id,
            scheduled_start=result["selected_start"],
            scheduled_end=result["selected_end"],
            status="scheduled",
            baseline_emissions_kg=result["baseline_emissions_kg"] or 0.0,
            optimized_emissions_kg=result["expected_emissions_kg"] or 0.0,
            carbon_savings_kg=result["carbon_savings_kg"],
            savings_pct=result["savings_pct"],
            is_interruptible=payload.is_flexible,
        )
        db.add(wl)
        db.flush()
        saved_workload_id = wl.id

        # Persist selected recommendation row
        opt_plan = result["optimized_plan"]
        db.add(
            ScheduleRecommendation(
                workload_id=wl.id,
                datacenter_id=selected_dc.id,
                recommended_start=result["selected_start"],
                recommended_end=result["selected_end"],
                predicted_avg_carbon_gco2_kwh=opt_plan.avg_carbon_intensity_gco2_kwh,
                expected_emissions_kg=opt_plan.estimated_emissions_kg,
                baseline_emissions_kg=result["baseline_emissions_kg"] or opt_plan.estimated_emissions_kg,
                carbon_savings_kg=result["carbon_savings_kg"],
                savings_pct=result["savings_pct"],
                capacity_headroom_units=max(0, selected_dc.total_compute_units - compute_units),
                latency_ms=selected_dc.base_latency_ms,
                score=opt_plan.estimated_emissions_kg,
                is_selected=True,
                rationale=result["reason"],
                forecast_source=result["data_source"],
                forecast_timestamp=datetime.now(timezone.utc),
            )
        )

    opt_plan = result["optimized_plan"]
    orig_plan = result["original_plan"]

    hist = SchedulerHistory(
        run_type="optimize",
        workload_name=payload.workload_name,
        feasible=result["feasible"],
        deadline_status=result["deadline_status"],
        selected_location=opt_plan.location_code if opt_plan else None,
        selected_grid_zone=opt_plan.grid_zone if opt_plan else None,
        selected_window_start=opt_plan.start_time if opt_plan else None,
        selected_window_end=opt_plan.end_time if opt_plan else None,
        expected_emissions_kg=opt_plan.estimated_emissions_kg if opt_plan else None,
        baseline_emissions_kg=result.get("baseline_emissions_kg"),
        carbon_savings_kg=result.get("carbon_savings_kg", 0.0),
        savings_pct=result.get("savings_pct", 0.0),
        baseline_valid=result.get("baseline_valid", False),
        recommendation_reason=result["reason"],
        original_plan_json=orig_plan.model_dump(mode="json") if orig_plan else None,
        optimized_plan_json=opt_plan.model_dump(mode="json") if opt_plan else None,
        alternatives_json=[a.model_dump(mode="json") for a in result["alternative_options"]],
        data_source=result["data_source"],
    )
    db.add(hist)
    db.flush()

    baseline_kg = max(0.0, result.get("baseline_emissions_kg") or 0.0)
    optimized_kg = max(0.0, opt_plan.estimated_emissions_kg) if opt_plan else baseline_kg
    db.add(SchedulingResult(
        workload_id=saved_workload_id,
        datacenter_id=result["selected_dc"].id if result["feasible"] and result.get("selected_dc") else None,
        status="scheduled" if result["feasible"] else "infeasible",
        baseline_emissions_kg=baseline_kg,
        optimized_emissions_kg=optimized_kg,
        carbon_savings_kg=baseline_kg - optimized_kg,
        savings_pct=round(100.0 * (baseline_kg - optimized_kg) / baseline_kg, 2) if baseline_kg else 0.0,
        energy_kwh=payload.estimated_energy_kwh,
        scheduled_start=opt_plan.start_time if opt_plan else None,
        scheduled_end=opt_plan.end_time if opt_plan else None,
        deadline_met=(opt_plan.end_time <= payload.deadline) if opt_plan else None,
        data_source=result["data_source"],
        rationale=result["reason"],
    ))

    db.add(
        AuditLog(
            event_type="SCHEDULER_OPTIMIZE" if result["feasible"] else "SCHEDULER_INFEASIBLE",
            entity_type="scheduler_history",
            entity_id=str(hist.id),
            message=f"{payload.workload_name}: {result['reason']}",
            details_json={
                "feasible": result["feasible"],
                "deadline_status": result["deadline_status"],
                "savings_kg": result.get("carbon_savings_kg", 0.0),
            },
        )
    )
    db.commit()
    db.refresh(hist)

    return SchedulerOptimizeResponse(
        history_id=hist.id,
        workload_id=saved_workload_id,
        workload_name=payload.workload_name,
        feasible=result["feasible"],
        deadline_status=result["deadline_status"],
        is_flexible=payload.is_flexible,
        priority=payload.priority,
        selected_location=opt_plan.location_code if opt_plan else None,
        selected_grid_zone=opt_plan.grid_zone if opt_plan else None,
        selected_time_window_start=opt_plan.start_time if opt_plan else None,
        selected_time_window_end=opt_plan.end_time if opt_plan else None,
        expected_carbon_emissions_kg=opt_plan.estimated_emissions_kg if opt_plan else None,
        baseline_carbon_emissions_kg=result.get("baseline_emissions_kg"),
        carbon_savings_kg=result.get("carbon_savings_kg", 0.0),
        savings_pct=result.get("savings_pct", 0.0),
        baseline_valid=result.get("baseline_valid", False),
        reason=result["reason"],
        infeasibility_reasons=result["infeasibility_reasons"],
        original_plan=orig_plan,
        optimized_plan=opt_plan,
        alternative_options=result["alternative_options"],
        data_source=result["data_source"],
        forecast_status=result["forecast_status"],
    )


def _default_batch_workloads(count: int, anchor: datetime, dcs: List[DataCenter]) -> List[SchedulerWorkloadInput]:
    templates = [
        ("IndicBERT Multi-Node Pretrain", 128, 512, 5, 650.0, "high", True, ["ALL"], "DEL-NO-06"),
        ("UPI Graph Fraud Batch ETL", 64, 256, 3, 210.0, "medium", True, ["IN-WE", "IN-SO"], "MUM-WE-01"),
        ("Monsoon WRF Ensemble", 96, 384, 4, 420.0, "medium", True, ["ALL"], "CCU-EA-07"),
        ("Genomics Variant Pipeline", 48, 192, 6, 310.0, "low", True, ["IN-SO", "IN-NE"], "HYD-SO-04"),
        ("4K OTT Regional Transcode", 40, 128, 3, 165.0, "low", True, ["ALL"], "PUN-WE-02"),
        ("Realtime Risk Scoring Core", 32, 128, 2, 110.0, "high", False, ["IN-WE", "IN-SO"], "MUM-WE-01"),
    ]
    items: List[SchedulerWorkloadInput] = []
    for i in range(count):
        tpl = templates[i % len(templates)]
        title, cpu, ram, dur, energy, prio, flex, zones, orig = tpl
        earliest = anchor + timedelta(hours=(i % 4))
        deadline = earliest + timedelta(hours=dur + (14 if flex else 1))
        items.append(
            SchedulerWorkloadInput(
                workload_name=f"{title} #{i + 1}",
                cpu_cores=cpu,
                ram_gb=ram,
                estimated_duration_hours=dur,
                estimated_energy_kwh=energy,
                deadline=deadline,
                priority=prio,
                is_flexible=flex,
                earliest_execution_time=earliest,
                allowed_locations=zones,
                original_location=orig,
                save_workload=False,
            )
        )
    return items


def simulate_batch_schedule(
    db: Session,
    req: BatchSimulateRequest,
) -> BatchSimulateResponse:
    """Multi-workload batch scheduling simulation with cumulative CPU/RAM/Power reservations."""
    dcs = list(db.scalars(select(DataCenter).order_by(DataCenter.id)).all())
    anchor = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

    if req.workloads:
        batch = req.workloads
    elif req.use_persisted_workloads:
        db_jobs = list(db.scalars(select(Workload).order_by(Workload.id)).all())
        dc_code_map = {dc.id: dc.code for dc in dcs}
        batch = [
            SchedulerWorkloadInput(
                workload_name=j.name,
                cpu_cores=j.cpu_cores_required,
                ram_gb=j.ram_gb_required,
                estimated_duration_hours=j.duration_hours,
                estimated_energy_kwh=j.estimated_energy_kwh,
                deadline=j.deadline,
                priority=j.priority,
                is_flexible=j.is_interruptible,
                earliest_execution_time=j.earliest_start,
                allowed_locations=j.eligible_zones or ["ALL"],
                original_location=dc_code_map.get(j.preferred_datacenter_id or -1),
                save_workload=False,
            )
            for j in db_jobs
        ]
        if not batch:
            batch = _default_batch_workloads(req.workload_count, anchor, dcs)
    else:
        batch = _default_batch_workloads(req.workload_count, anchor, dcs)

    # Order batch cleanly: non-flexible first, then high priority, then tightest slack
    priority_rank = {"high": 0, "medium": 1, "low": 2}
    ordered_batch = sorted(
        batch,
        key=lambda w: (
            0 if not w.is_flexible else 1,
            priority_rank.get(w.priority, 1),
            (floor_utc_hour(w.deadline) - floor_utc_hour(w.earliest_execution_time)).total_seconds(),
        ),
    )

    # Fresh simulation allocation state seeded only with running jobs
    sim_alloc = ResourceAllocationState(dcs)
    results: List[BatchWorkloadResult] = []
    total_base = 0.0
    total_opt = 0.0
    valid_baseline_count = 0
    feasible_count = 0
    data_source = "CEA/POSOCO India Telemetry"

    dc_assigned_counts: Dict[str, int] = {dc.code: 0 for dc in dcs}
    dc_energy_kwh: Dict[str, float] = {dc.code: 0.0 for dc in dcs}
    dc_emissions_kg: Dict[str, float] = {dc.code: 0.0 for dc in dcs}

    for wl in ordered_batch:
        res = optimize_single_workload(
            db=db,
            workload=wl,
            all_dcs=dcs,
            alloc_state=sim_alloc,
            top_k=3,
        )
        data_source = res["data_source"]
        orig = res["original_plan"]
        opt = res["optimized_plan"]

        if res["feasible"] and opt is not None:
            feasible_count += 1
            sel_dc: DataCenter = res["selected_dc"]
            power_kw = wl.estimated_energy_kwh / max(1, wl.estimated_duration_hours)
            sim_alloc.reserve(
                dc_id=sel_dc.id,
                start_hour=opt.start_time,
                duration_hours=wl.estimated_duration_hours,
                cpu_cores=wl.cpu_cores,
                ram_gb=wl.ram_gb,
                power_kw=power_kw,
            )
            dc_assigned_counts[sel_dc.code] += 1
            dc_energy_kwh[sel_dc.code] += wl.estimated_energy_kwh
            dc_emissions_kg[sel_dc.code] += opt.estimated_emissions_kg

            if res["baseline_valid"] and res["baseline_emissions_kg"] is not None:
                valid_baseline_count += 1
                total_base += res["baseline_emissions_kg"]
                total_opt += opt.estimated_emissions_kg

        results.append(
            BatchWorkloadResult(
                workload_name=wl.workload_name,
                feasible=res["feasible"],
                deadline_status=res["deadline_status"],
                original_location=orig.location_code if orig else None,
                original_start=orig.start_time if orig else None,
                baseline_emissions_kg=res.get("baseline_emissions_kg"),
                selected_location=opt.location_code if opt else None,
                selected_grid_zone=opt.grid_zone if opt else None,
                selected_start=opt.start_time if opt else None,
                selected_end=opt.end_time if opt else None,
                optimized_emissions_kg=opt.estimated_emissions_kg if opt else None,
                carbon_savings_kg=res.get("carbon_savings_kg", 0.0),
                savings_pct=res.get("savings_pct", 0.0),
                baseline_valid=res.get("baseline_valid", False),
                reason=res["reason"],
            )
        )

    baseline_valid_overall = valid_baseline_count > 0 and total_base > 0
    total_saved = round(max(0.0, total_base - total_opt), 3) if baseline_valid_overall else 0.0
    sav_pct = round((100.0 * total_saved / total_base), 2) if baseline_valid_overall else 0.0
    deadline_pct = round((100.0 * feasible_count / len(ordered_batch)), 2) if ordered_batch else 100.0

    dc_load_summary = [
        {
            "datacenter_code": dc.code,
            "city": dc.city,
            "grid_zone": dc.grid_zone,
            "assigned_workloads": dc_assigned_counts[dc.code],
            "energy_kwh": round(dc_energy_kwh[dc.code], 2),
            "emissions_kg": round(dc_emissions_kg[dc.code], 2),
        }
        for dc in dcs
    ]

    hist = SchedulerHistory(
        run_type="simulate",
        workload_name=req.name,
        feasible=feasible_count > 0,
        deadline_status=f"{feasible_count}/{len(ordered_batch)} met",
        selected_location="MULTI-DC",
        selected_grid_zone="ALL",
        selected_window_start=anchor,
        selected_window_end=anchor + timedelta(hours=24),
        expected_emissions_kg=round(total_opt, 3),
        baseline_emissions_kg=round(total_base, 3) if baseline_valid_overall else None,
        carbon_savings_kg=total_saved,
        savings_pct=sav_pct,
        baseline_valid=baseline_valid_overall,
        recommendation_reason=(
            f"Simulated {len(ordered_batch)} workloads: {feasible_count} met deadlines, "
            f"saving {total_saved:.2f} kg CO2e ({sav_pct:.1f}%)."
        ),
        original_plan_json={"total_baseline_emissions_kg": round(total_base, 3)},
        optimized_plan_json={"total_optimized_emissions_kg": round(total_opt, 3), "dc_summary": dc_load_summary},
        alternatives_json=[],
        data_source=data_source,
    )
    db.add(hist)
    db.add(
        AuditLog(
            event_type="SCHEDULER_BATCH_SIMULATE",
            entity_type="scheduler_history",
            entity_id=req.name,
            message=f"Simulated {len(ordered_batch)} workloads saving {total_saved:.2f} kg CO2e ({sav_pct:.1f}%).",
            details_json={"feasible": feasible_count, "total": len(ordered_batch), "savings_pct": sav_pct},
        )
    )
    db.commit()
    db.refresh(hist)

    return BatchSimulateResponse(
        history_id=hist.id,
        name=req.name,
        total_workloads=len(ordered_batch),
        feasible_workloads=feasible_count,
        infeasible_workloads=len(ordered_batch) - feasible_count,
        deadline_compliance_pct=deadline_pct,
        total_baseline_emissions_kg=round(total_base, 3),
        total_optimized_emissions_kg=round(total_opt, 3),
        total_carbon_savings_kg=total_saved,
        savings_pct=sav_pct,
        baseline_valid=baseline_valid_overall,
        data_source=data_source,
        results=results,
        datacenter_load_summary=dc_load_summary,
    )


def get_scheduler_recommendations(db: Session) -> List[SchedulerRecommendationItem]:
    """Return ranked cleanest upcoming 4h execution windows and available CPU/RAM/Power per active Indian DC."""
    dcs = list(db.scalars(select(DataCenter).where(DataCenter.is_active.is_(True)).order_by(DataCenter.id)).all())
    alloc_state = load_persisted_allocation_state(db, dcs)
    now_hr = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

    zone_cache: Dict[str, Dict[str, Any]] = {}
    items: List[SchedulerRecommendationItem] = []

    for dc in dcs:
        if dc.grid_zone not in zone_cache:
            zone_cache[dc.grid_zone] = generate_region_forecast(
                db=db, region=dc.grid_zone, horizon_hours=24, window_hours=4
            )
        fc = zone_cache[dc.grid_zone]
        cleanest = fc["cleanest_windows"][0] if fc["cleanest_windows"] else None
        if cleanest is None:
            continue

        snap = alloc_state.snapshot_utilization(dc.id, now_hr)
        items.append(
            SchedulerRecommendationItem(
                datacenter_code=dc.code,
                datacenter_name=dc.name,
                city=dc.city,
                grid_zone=dc.grid_zone,
                available_cpu_cores=snap["available_cpu_cores"],
                available_ram_gb=snap["available_ram_gb"],
                available_power_kw=snap["available_power_kw"],
                current_utilization_pct=snap["current_utilization_pct"],
                predicted_carbon_intensity=cleanest["avg_carbon_intensity"],
                renewable_share_pct=cleanest["avg_renewable_pct"],
                recommended_window_start=cleanest["start_at"],
                recommended_window_end=cleanest["end_at"],
                ist_window_label=cleanest["ist_range"],
                forecast_status=fc["forecast_status"],
                data_source=fc["data_source"],
            )
        )

    items.sort(key=lambda item: item.predicted_carbon_intensity)
    return items


def get_scheduler_history(db: Session, limit: int = 30) -> List[SchedulerHistoryRead]:
    rows = list(
        db.scalars(select(SchedulerHistory).order_by(desc(SchedulerHistory.created_at)).limit(limit)).all()
    )
    return [SchedulerHistoryRead.model_validate(r) for r in rows]
