from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.core.exceptions import SchedulingConstraintError
from app.ml.forecaster import FALLBACK_SOURCE_LABEL, forecaster
from app.models.datacenter import DataCenter
from app.models.schedule_recommendation import ScheduleRecommendation
from app.models.workload import Workload
from app.services.grid_service import get_zone_history_dicts


def _floor_hour(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc).replace(minute=0, second=0, microsecond=0)


def _compute_dc_hourly_occupancy(
    db: Session,
    dc_id: int,
    window_start: datetime,
    window_end: datetime,
    exclude_workload_id: int | None = None,
) -> Dict[datetime, int]:
    """Sum compute units already committed to active/scheduled workloads per hour."""
    stmt = select(Workload).where(
        Workload.assigned_datacenter_id == dc_id,
        Workload.status.in_(["scheduled", "running"]),
        Workload.scheduled_start.is_not(None),
        Workload.scheduled_end.is_not(None),
    )
    if exclude_workload_id is not None:
        stmt = stmt.where(Workload.id != exclude_workload_id)

    active_jobs = list(db.scalars(stmt).all())
    occupancy: Dict[datetime, int] = {}

    cur = _floor_hour(window_start)
    end_h = _floor_hour(window_end)
    while cur <= end_h:
        occupancy[cur] = 0
        cur += timedelta(hours=1)

    for job in active_jobs:
        if job.scheduled_start is None or job.scheduled_end is None:
            continue
        j_cur = _floor_hour(job.scheduled_start)
        j_end = _floor_hour(job.scheduled_end)
        while j_cur < j_end:
            if j_cur in occupancy:
                occupancy[j_cur] += job.required_compute_units
            j_cur += timedelta(hours=1)

    return occupancy


def generate_recommendations_for_workload(
    db: Session,
    workload: Workload,
    top_k: int = 5,
) -> Tuple[List[ScheduleRecommendation], float]:
    """Evaluate all eligible Indian data centres & time windows, returning ranked recommendations and baseline kg."""
    dcs = list(db.scalars(select(DataCenter).where(DataCenter.is_active.is_(True))).all())
    if not dcs:
        raise SchedulingConstraintError("No active Indian data centres are available.")

    allow_all = not workload.eligible_zones or "ALL" in workload.eligible_zones
    eligible_dcs: List[DataCenter] = []
    rejection_reasons: List[str] = []

    for dc in dcs:
        if not allow_all and dc.grid_zone not in workload.eligible_zones:
            rejection_reasons.append(f"{dc.code}: zone {dc.grid_zone} excluded")
            continue
        if dc.base_latency_ms > workload.max_latency_ms:
            rejection_reasons.append(
                f"{dc.code}: latency {dc.base_latency_ms}ms > max {workload.max_latency_ms}ms"
            )
            continue
        if dc.total_compute_units < workload.required_compute_units:
            rejection_reasons.append(
                f"{dc.code}: capacity {dc.total_compute_units} < required {workload.required_compute_units}"
            )
            continue
        if dc.max_power_kw < workload.estimated_power_kw * dc.pue:
            rejection_reasons.append(
                f"{dc.code}: power cap {dc.max_power_kw}kW < PUE-adjusted draw"
            )
            continue
        eligible_dcs.append(dc)

    if not eligible_dcs:
        raise SchedulingConstraintError(
            "No Indian data centre satisfies all latency, zone, compute, and power constraints.",
            details={"rejections": rejection_reasons},
        )

    start_anchor = _floor_hour(workload.earliest_start)
    deadline_anchor = _floor_hour(workload.deadline)
    latest_start = deadline_anchor - timedelta(hours=workload.duration_hours)
    if latest_start < start_anchor:
        raise SchedulingConstraintError("Workload deadline cannot accommodate duration_hours.")

    horizon_needed = int((deadline_anchor - start_anchor).total_seconds() // 3600) + 2
    horizon_hours = max(24, min(96, horizon_needed))

    # Build ML carbon intensity forecast once per needed grid zone
    zones_needed = sorted({dc.grid_zone for dc in eligible_dcs})
    zone_forecasts: Dict[str, Dict[datetime, float]] = {}
    zone_meta: Dict[str, Tuple[str, datetime]] = {}

    for zone in zones_needed:
        hist, _, src_name, src_ts = get_zone_history_dicts(db, zone, limit=48)
        pts = forecaster.forecast_zone(
            grid_zone=zone,
            history_records=hist,
            horizon_hours=horizon_hours,
            start_time=start_anchor,
        )
        zone_forecasts[zone] = {
            _floor_hour(datetime.fromisoformat(p["forecast_at"])): float(p["predicted_carbon_gco2_kwh"])
            for p in pts
        }
        zone_meta[zone] = (src_name, src_ts)

    # Determine baseline emissions: run immediately at earliest_start on preferred DC (or lowest-latency eligible DC)
    baseline_dc = next(
        (dc for dc in eligible_dcs if dc.id == workload.preferred_datacenter_id),
        min(eligible_dcs, key=lambda d: d.base_latency_ms),
    )
    base_curve = zone_forecasts[baseline_dc.grid_zone]
    base_ci_vals = [
        base_curve.get(start_anchor + timedelta(hours=h), 600.0)
        for h in range(workload.duration_hours)
    ]
    base_avg_ci = sum(base_ci_vals) / len(base_ci_vals)
    baseline_emissions_kg = round(
        (workload.estimated_power_kw * baseline_dc.pue * workload.duration_hours * base_avg_ci) / 1000.0,
        3,
    )

    candidate_rows: List[ScheduleRecommendation] = []
    num_candidate_starts = int((latest_start - start_anchor).total_seconds() // 3600) + 1

    for dc in eligible_dcs:
        occupancy = _compute_dc_hourly_occupancy(
            db, dc.id, start_anchor, deadline_anchor, exclude_workload_id=workload.id
        )
        curve = zone_forecasts[dc.grid_zone]
        src_name, src_ts = zone_meta[dc.grid_zone]

        best_for_dc: ScheduleRecommendation | None = None

        for offset in range(num_candidate_starts):
            cand_start = start_anchor + timedelta(hours=offset)
            cand_end = cand_start + timedelta(hours=workload.duration_hours)

            # Verify capacity headroom across every hour in [cand_start, cand_end)
            min_headroom = dc.total_compute_units
            capacity_ok = True
            ci_list: List[float] = []

            for h in range(workload.duration_hours):
                slot_hr = cand_start + timedelta(hours=h)
                used = occupancy.get(slot_hr, 0)
                headroom = dc.total_compute_units - used
                if headroom < workload.required_compute_units:
                    capacity_ok = False
                    break
                min_headroom = min(min_headroom, headroom)
                ci_list.append(curve.get(slot_hr, 580.0))

            if not capacity_ok or not ci_list:
                continue

            avg_ci = sum(ci_list) / len(ci_list)
            # Effective carbon accounting for onsite/contracted green PPA + PUE
            exp_kg = round(
                (workload.estimated_power_kw * dc.pue * workload.duration_hours * avg_ci) / 1000.0,
                3,
            )
            savings_kg = round(max(0.0, baseline_emissions_kg - exp_kg), 3)
            savings_pct = round(
                (100.0 * savings_kg / baseline_emissions_kg) if baseline_emissions_kg > 0 else 0.0,
                2,
            )

            # Multi-objective score (lower is better): emissions + small latency & delay tie-breaker
            delay_hours = offset
            priority_delay_weight = 0.25 if workload.priority == "high" else 0.08
            composite_score = round(
                exp_kg + priority_delay_weight * delay_hours + 0.04 * dc.base_latency_ms,
                3,
            )

            rationale = (
                f"Predicted {avg_ci:.1f} gCO2eq/kWh in {dc.grid_zone} ({dc.city}, PUE {dc.pue}); "
                f"saves {savings_kg:.2f} kg CO2 ({savings_pct:.1f}%) vs immediate execution on {baseline_dc.code} "
                f"with {min_headroom} compute units headroom."
            )

            rec = ScheduleRecommendation(
                workload_id=workload.id,
                datacenter_id=dc.id,
                recommended_start=cand_start,
                recommended_end=cand_end,
                predicted_avg_carbon_gco2_kwh=round(avg_ci, 2),
                expected_emissions_kg=exp_kg,
                baseline_emissions_kg=baseline_emissions_kg,
                carbon_savings_kg=savings_kg,
                savings_pct=savings_pct,
                capacity_headroom_units=min_headroom,
                latency_ms=dc.base_latency_ms,
                score=composite_score,
                is_selected=False,
                rationale=rationale,
                forecast_source=src_name or FALLBACK_SOURCE_LABEL,
                forecast_timestamp=src_ts,
            )
            if best_for_dc is None or rec.score < best_for_dc.score:
                best_for_dc = rec

        if best_for_dc is not None:
            candidate_rows.append(best_for_dc)

    if not candidate_rows:
        raise SchedulingConstraintError(
            "All eligible Indian data centres lack sufficient free compute capacity inside the requested deadline."
        )

    candidate_rows.sort(key=lambda r: r.score)
    return candidate_rows[:top_k], baseline_emissions_kg
