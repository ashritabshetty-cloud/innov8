from __future__ import annotations

from datetime import datetime, timezone
from typing import Dict, List

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.models.audit_log import AuditLog
from app.models.datacenter import DataCenter
from app.models.workload import Workload
from app.schemas.analytics import AnalyticsOverview, ZoneDistributionItem
from app.schemas.common import AuditLogRead
from app.services.grid_service import get_current_grid_status


def get_analytics_overview(db: Session) -> AnalyticsOverview:
    dcs = list(db.scalars(select(DataCenter).order_by(DataCenter.id)).all())
    workloads = list(db.scalars(select(Workload)).all())
    grid_status = get_current_grid_status(db)

    zone_carbon_map: Dict[str, float] = {
        r.grid_zone: r.carbon_intensity_gco2_kwh for r in grid_status.regions
    }

    total_units = sum(dc.total_compute_units for dc in dcs)
    active_dcs = [dc for dc in dcs if dc.is_active]

    allocated_units = sum(
        w.required_compute_units
        for w in workloads
        if w.status in ("scheduled", "running")
    )
    util_pct = round((100.0 * allocated_units / total_units) if total_units > 0 else 0.0, 2)

    scheduled_count = sum(1 for w in workloads if w.status in ("scheduled", "running"))
    completed_count = sum(1 for w in workloads if w.status == "completed")

    non_cancelled = [w for w in workloads if w.status != "cancelled"]
    total_base_kg = round(sum(w.baseline_emissions_kg for w in non_cancelled), 3)
    total_opt_kg = round(sum(w.optimized_emissions_kg for w in non_cancelled), 3)
    total_saved_kg = round(sum(w.carbon_savings_kg for w in non_cancelled), 3)
    avg_savings_pct = round(
        (100.0 * total_saved_kg / total_base_kg) if total_base_kg > 0 else 0.0, 2
    )

    cleanest = min(grid_status.regions, key=lambda r: r.carbon_intensity_gco2_kwh)
    heaviest = max(grid_status.regions, key=lambda r: r.carbon_intensity_gco2_kwh)

    dc_zone_map = {dc.id: dc.grid_zone for dc in dcs}
    zone_counts: Dict[str, int] = {r.grid_zone: 0 for r in grid_status.regions}
    zone_opt_kg: Dict[str, float] = {r.grid_zone: 0.0 for r in grid_status.regions}
    zone_saved_kg: Dict[str, float] = {r.grid_zone: 0.0 for r in grid_status.regions}

    for w in non_cancelled:
        z = dc_zone_map.get(w.assigned_datacenter_id or -1)
        if z and z in zone_counts:
            zone_counts[z] += 1
            zone_opt_kg[z] += w.optimized_emissions_kg
            zone_saved_kg[z] += w.carbon_savings_kg

    breakdown: List[ZoneDistributionItem] = [
        ZoneDistributionItem(
            grid_zone=z,
            workload_count=zone_counts[z],
            optimized_emissions_kg=round(zone_opt_kg[z], 2),
            carbon_savings_kg=round(zone_saved_kg[z], 2),
            avg_carbon_intensity=zone_carbon_map.get(z, 0.0),
        )
        for z in zone_counts
    ]

    return AnalyticsOverview(
        total_datacenters=len(dcs),
        active_datacenters=len(active_dcs),
        total_compute_units=total_units,
        allocated_compute_units=allocated_units,
        fleet_utilization_pct=min(100.0, util_pct),
        total_workloads=len(workloads),
        scheduled_workloads=scheduled_count,
        completed_workloads=completed_count,
        total_baseline_emissions_kg=total_base_kg,
        total_optimized_emissions_kg=total_opt_kg,
        total_carbon_savings_kg=total_saved_kg,
        average_savings_pct=avg_savings_pct,
        cleanest_zone_now=cleanest.grid_zone,
        cleanest_zone_carbon=cleanest.carbon_intensity_gco2_kwh,
        highest_carbon_zone_now=heaviest.grid_zone,
        highest_carbon_zone_carbon=heaviest.carbon_intensity_gco2_kwh,
        zone_breakdown=breakdown,
        source_meta=grid_status.source_meta,
    )


def list_audit_logs(db: Session, limit: int = 50) -> List[AuditLogRead]:
    rows = list(
        db.scalars(select(AuditLog).order_by(desc(AuditLog.created_at)).limit(limit)).all()
    )
    return [AuditLogRead.model_validate(r) for r in rows]
