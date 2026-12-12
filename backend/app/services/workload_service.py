from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List, Optional

from sqlalchemy import desc, select
from sqlalchemy.orm import Session, selectinload

from app.core.exceptions import ResourceNotFoundError, SchedulingConstraintError
from app.core.logging import logger
from app.ml.forecaster import FALLBACK_SOURCE_LABEL
from app.models.audit_log import AuditLog
from app.models.datacenter import DataCenter
from app.models.schedule_recommendation import ScheduleRecommendation
from app.models.scheduling_result import SchedulingResult
from app.models.workload import Workload
from app.schemas.common import DataSourceMeta
from app.schemas.workload import (
    ScheduleRecommendationRead,
    WorkloadCreate,
    WorkloadListResponse,
    WorkloadRead,
)
from app.services.scheduler import generate_recommendations_for_workload


def _enrich_workload(workload: Workload, dc_map: Dict[int, DataCenter]) -> WorkloadRead:
    assigned_dc = dc_map.get(workload.assigned_datacenter_id) if workload.assigned_datacenter_id else None
    recs_out: List[ScheduleRecommendationRead] = []
    for rec in sorted(workload.recommendations, key=lambda r: r.score):
        rec_dc = dc_map.get(rec.datacenter_id)
        recs_out.append(
            ScheduleRecommendationRead(
                id=rec.id,
                workload_id=rec.workload_id,
                datacenter_id=rec.datacenter_id,
                datacenter_code=rec_dc.code if rec_dc else None,
                datacenter_name=rec_dc.name if rec_dc else None,
                datacenter_city=rec_dc.city if rec_dc else None,
                grid_zone=rec_dc.grid_zone if rec_dc else None,
                recommended_start=rec.recommended_start,
                recommended_end=rec.recommended_end,
                predicted_avg_carbon_gco2_kwh=rec.predicted_avg_carbon_gco2_kwh,
                expected_emissions_kg=rec.expected_emissions_kg,
                baseline_emissions_kg=rec.baseline_emissions_kg,
                carbon_savings_kg=rec.carbon_savings_kg,
                savings_pct=rec.savings_pct,
                capacity_headroom_units=rec.capacity_headroom_units,
                latency_ms=rec.latency_ms,
                score=rec.score,
                is_selected=rec.is_selected,
                rationale=rec.rationale,
                forecast_source=rec.forecast_source,
                forecast_timestamp=rec.forecast_timestamp,
            )
        )

    return WorkloadRead(
        id=workload.id,
        name=workload.name,
        workload_type=workload.workload_type,
        priority=workload.priority,
        required_compute_units=workload.required_compute_units,
        ram_gb_required=workload.ram_gb_required,
        estimated_power_kw=workload.estimated_power_kw,
        duration_hours=workload.duration_hours,
        earliest_start=workload.earliest_start,
        deadline=workload.deadline,
        max_latency_ms=workload.max_latency_ms,
        eligible_zones=workload.eligible_zones,
        preferred_datacenter_id=workload.preferred_datacenter_id,
        assigned_datacenter_id=workload.assigned_datacenter_id,
        assigned_datacenter_code=assigned_dc.code if assigned_dc else None,
        assigned_datacenter_city=assigned_dc.city if assigned_dc else None,
        assigned_grid_zone=assigned_dc.grid_zone if assigned_dc else None,
        scheduled_start=workload.scheduled_start,
        scheduled_end=workload.scheduled_end,
        status=workload.status,
        baseline_emissions_kg=workload.baseline_emissions_kg,
        optimized_emissions_kg=workload.optimized_emissions_kg,
        carbon_savings_kg=workload.carbon_savings_kg,
        savings_pct=workload.savings_pct,
        is_interruptible=workload.is_interruptible,
        created_at=workload.created_at,
        updated_at=workload.updated_at,
        recommendations=recs_out,
    )


def _save_scheduling_result(db: Session, workload: Workload, recommendation: Optional[ScheduleRecommendation], status: str) -> None:
    baseline = max(0.0, workload.baseline_emissions_kg or 0.0)
    optimized = max(0.0, workload.optimized_emissions_kg or 0.0)
    dc = db.get(DataCenter, recommendation.datacenter_id) if recommendation else None
    db.add(SchedulingResult(
        workload_id=workload.id,
        datacenter_id=dc.id if dc else None,
        user_id=workload.user_id,
        status=status,
        baseline_emissions_kg=baseline,
        optimized_emissions_kg=optimized,
        carbon_savings_kg=baseline - optimized,
        savings_pct=round(100.0 * (baseline - optimized) / baseline, 2) if baseline else 0.0,
        carbon_intensity_gco2_kwh=recommendation.predicted_avg_carbon_gco2_kwh if recommendation else None,
        energy_kwh=workload.estimated_energy_kwh,
        scheduled_start=workload.scheduled_start,
        scheduled_end=workload.scheduled_end,
        deadline_met=(workload.scheduled_end <= workload.deadline) if workload.scheduled_end else None,
        data_source=recommendation.forecast_source if recommendation else FALLBACK_SOURCE_LABEL,
        rationale=recommendation.rationale if recommendation else "No feasible recommendation was available.",
    ))


def list_workloads(
    db: Session,
    status_filter: Optional[str] = None,
    zone_filter: Optional[str] = None,
) -> WorkloadListResponse:
    stmt = (
        select(Workload)
        .options(selectinload(Workload.recommendations))
        .order_by(desc(Workload.created_at))
    )
    if status_filter and status_filter != "ALL":
        stmt = stmt.where(Workload.status == status_filter)

    rows = list(db.scalars(stmt).all())
    dc_map = {dc.id: dc for dc in db.scalars(select(DataCenter)).all()}

    enriched = [_enrich_workload(w, dc_map) for w in rows]
    if zone_filter and zone_filter != "ALL":
        enriched = [w for w in enriched if w.assigned_grid_zone == zone_filter]

    return WorkloadListResponse(
        items=enriched,
        total=len(enriched),
        source_meta=DataSourceMeta(
            is_fallback=False,
            source_name="PostgreSQL Persistent Workload & Schedule Registry",
            source_timestamp=datetime.now(timezone.utc),
        ),
    )


def create_and_schedule_workload(db: Session, payload: WorkloadCreate) -> WorkloadRead:
    workload = Workload(
        name=payload.name,
        workload_type=payload.workload_type,
        priority=payload.priority,
        required_compute_units=payload.required_compute_units,
        cpu_cores_required=payload.required_compute_units * 2,
        ram_gb_required=payload.ram_gb_required,
        estimated_power_kw=payload.estimated_power_kw,
        estimated_energy_kwh=round(payload.estimated_power_kw * payload.duration_hours, 2),
        duration_hours=payload.duration_hours,
        earliest_start=payload.earliest_start,
        deadline=payload.deadline,
        max_latency_ms=payload.max_latency_ms,
        eligible_zones=payload.eligible_zones,
        preferred_datacenter_id=payload.preferred_datacenter_id,
        status="pending",
        is_interruptible=payload.is_interruptible,
    )
    db.add(workload)
    db.flush()

    recs, baseline_kg = generate_recommendations_for_workload(db, workload, top_k=5)
    for rec in recs:
        db.add(rec)
    db.flush()

    workload.baseline_emissions_kg = baseline_kg

    if payload.auto_schedule and recs:
        best = recs[0]
        best.is_selected = True
        workload.assigned_datacenter_id = best.datacenter_id
        workload.scheduled_start = best.recommended_start
        workload.scheduled_end = best.recommended_end
        workload.optimized_emissions_kg = best.expected_emissions_kg
        workload.carbon_savings_kg = best.carbon_savings_kg
        workload.savings_pct = best.savings_pct
        workload.status = "scheduled"
        _save_scheduling_result(db, workload, best, "scheduled")

        db.add(
            AuditLog(
                event_type="WORKLOAD_SCHEDULED",
                entity_type="workload",
                entity_id=str(workload.id),
                message=f"Scheduled '{workload.name}' on DC #{best.datacenter_id} saving {best.carbon_savings_kg:.2f} kg CO2.",
                details_json={
                    "datacenter_id": best.datacenter_id,
                    "predicted_carbon": best.predicted_avg_carbon_gco2_kwh,
                    "savings_pct": best.savings_pct,
                },
            )
        )
    else:
        if not recs:
            _save_scheduling_result(db, workload, None, "infeasible")
        db.add(
            AuditLog(
                event_type="WORKLOAD_CREATED",
                entity_type="workload",
                entity_id=str(workload.id),
                message=f"Created workload '{workload.name}' with {len(recs)} carbon-aware recommendations.",
                details_json={"recommendations": len(recs)},
            )
        )

    db.commit()
    db.refresh(workload)

    dc_map = {dc.id: dc for dc in db.scalars(select(DataCenter)).all()}
    loaded = db.scalar(
        select(Workload)
        .options(selectinload(Workload.recommendations))
        .where(Workload.id == workload.id)
    )
    logger.info("Created workload id=%s status=%s", workload.id, workload.status)
    return _enrich_workload(loaded or workload, dc_map)


def apply_workload_recommendation(
    db: Session,
    workload_id: int,
    recommendation_id: Optional[int] = None,
    datacenter_id: Optional[int] = None,
) -> WorkloadRead:
    workload = db.scalar(
        select(Workload)
        .options(selectinload(Workload.recommendations))
        .where(Workload.id == workload_id)
    )
    if workload is None:
        raise ResourceNotFoundError("Workload", workload_id)

    # Recompute recommendations if none exist yet or if user asked to re-optimize cleanly
    if not workload.recommendations:
        recs, baseline_kg = generate_recommendations_for_workload(db, workload, top_k=5)
        for r in recs:
            db.add(r)
        db.flush()
        workload.baseline_emissions_kg = baseline_kg
        db.refresh(workload)

    target: Optional[ScheduleRecommendation] = None
    if recommendation_id is not None:
        target = next((r for r in workload.recommendations if r.id == recommendation_id), None)
    elif datacenter_id is not None:
        target = next((r for r in workload.recommendations if r.datacenter_id == datacenter_id), None)
    else:
        target = min(workload.recommendations, key=lambda r: r.score, default=None)

    if target is None:
        raise SchedulingConstraintError("Matching schedule recommendation was not found for this workload.")

    for r in workload.recommendations:
        r.is_selected = r.id == target.id

    workload.assigned_datacenter_id = target.datacenter_id
    workload.scheduled_start = target.recommended_start
    workload.scheduled_end = target.recommended_end
    workload.baseline_emissions_kg = target.baseline_emissions_kg
    workload.optimized_emissions_kg = target.expected_emissions_kg
    workload.carbon_savings_kg = target.carbon_savings_kg
    workload.savings_pct = target.savings_pct
    workload.status = "scheduled"
    _save_scheduling_result(db, workload, target, "reoptimized")

    db.add(
        AuditLog(
            event_type="WORKLOAD_REOPTIMIZED",
            entity_type="workload",
            entity_id=str(workload.id),
            message=f"Assigned '{workload.name}' to recommendation #{target.id} (DC #{target.datacenter_id}).",
            details_json={"recommendation_id": target.id, "savings_kg": target.carbon_savings_kg},
        )
    )
    db.commit()

    dc_map = {dc.id: dc for dc in db.scalars(select(DataCenter)).all()}
    reloaded = db.scalar(
        select(Workload)
        .options(selectinload(Workload.recommendations))
        .where(Workload.id == workload.id)
    )
    return _enrich_workload(reloaded or workload, dc_map)


def replace_workload(db: Session, workload_id: int, payload: WorkloadCreate) -> WorkloadRead:
    """Edit a persisted workload in place, replacing old recommendations atomically."""
    workload = db.scalar(
        select(Workload).options(selectinload(Workload.recommendations)).where(Workload.id == workload_id)
    )
    if workload is None:
        raise ResourceNotFoundError("Workload", workload_id)
    if workload.status == "running":
        raise SchedulingConstraintError("A running workload cannot be edited.")

    workload.name = payload.name
    workload.workload_type = payload.workload_type
    workload.priority = payload.priority
    workload.required_compute_units = payload.required_compute_units
    workload.cpu_cores_required = payload.required_compute_units * 2
    workload.ram_gb_required = payload.ram_gb_required
    workload.estimated_power_kw = payload.estimated_power_kw
    workload.estimated_energy_kwh = round(payload.estimated_power_kw * payload.duration_hours, 2)
    workload.duration_hours = payload.duration_hours
    workload.earliest_start = payload.earliest_start
    workload.deadline = payload.deadline
    workload.max_latency_ms = payload.max_latency_ms
    workload.eligible_zones = payload.eligible_zones
    workload.preferred_datacenter_id = payload.preferred_datacenter_id
    workload.is_interruptible = payload.is_interruptible
    workload.status = "pending"
    workload.assigned_datacenter_id = None
    workload.scheduled_start = None
    workload.scheduled_end = None
    workload.baseline_emissions_kg = 0.0
    workload.optimized_emissions_kg = 0.0
    workload.carbon_savings_kg = 0.0
    workload.savings_pct = 0.0
    workload.recommendations.clear()
    db.flush()

    recommendations, baseline = generate_recommendations_for_workload(db, workload, top_k=5)
    for recommendation in recommendations:
        db.add(recommendation)
    db.flush()
    workload.baseline_emissions_kg = baseline
    selected: Optional[ScheduleRecommendation] = None
    if payload.auto_schedule and recommendations:
        selected = recommendations[0]
        selected.is_selected = True
        workload.assigned_datacenter_id = selected.datacenter_id
        workload.scheduled_start = selected.recommended_start
        workload.scheduled_end = selected.recommended_end
        workload.optimized_emissions_kg = selected.expected_emissions_kg
        workload.carbon_savings_kg = baseline - selected.expected_emissions_kg
        workload.savings_pct = 100 * workload.carbon_savings_kg / baseline if baseline else 0.0
        workload.status = "scheduled"
        _save_scheduling_result(db, workload, selected, "reoptimized")
    elif not recommendations:
        _save_scheduling_result(db, workload, None, "infeasible")
    db.add(AuditLog(
        event_type="WORKLOAD_UPDATED", entity_type="workload", entity_id=str(workload.id),
        message=f"Updated workload '{workload.name}' and recalculated its schedule.",
        details_json={"recommendations": len(recommendations), "scheduled": selected is not None},
    ))
    db.commit()
    dc_map = {dc.id: dc for dc in db.scalars(select(DataCenter)).all()}
    reloaded = db.scalar(select(Workload).options(selectinload(Workload.recommendations)).where(Workload.id == workload.id))
    return _enrich_workload(reloaded or workload, dc_map)


def update_workload_status(db: Session, workload_id: int, new_status: str) -> WorkloadRead:
    allowed = {"pending", "scheduled", "running", "completed", "cancelled"}
    if new_status not in allowed:
        raise SchedulingConstraintError(f"Invalid workload status '{new_status}'.")

    workload = db.scalar(
        select(Workload)
        .options(selectinload(Workload.recommendations))
        .where(Workload.id == workload_id)
    )
    if workload is None:
        raise ResourceNotFoundError("Workload", workload_id)

    workload.status = new_status
    db.add(
        AuditLog(
            event_type="WORKLOAD_STATUS_CHANGED",
            entity_type="workload",
            entity_id=str(workload.id),
            message=f"Workload '{workload.name}' transitioned to '{new_status}'.",
            details_json={"status": new_status},
        )
    )
    db.commit()

    dc_map = {dc.id: dc for dc in db.scalars(select(DataCenter)).all()}
    reloaded = db.scalar(
        select(Workload)
        .options(selectinload(Workload.recommendations))
        .where(Workload.id == workload.id)
    )
    return _enrich_workload(reloaded or workload, dc_map)


def delete_workload(db: Session, workload_id: int) -> None:
    workload = db.scalar(select(Workload).where(Workload.id == workload_id))
    if workload is None:
        raise ResourceNotFoundError("Workload", workload_id)

    name = workload.name
    db.delete(workload)
    db.add(
        AuditLog(
            event_type="WORKLOAD_DELETED",
            entity_type="workload",
            entity_id=str(workload_id),
            message=f"Deleted workload '{name}'.",
            details_json={"source": FALLBACK_SOURCE_LABEL},
        )
    )
    db.commit()
