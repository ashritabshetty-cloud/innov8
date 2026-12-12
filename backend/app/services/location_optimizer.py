"""Multi-objective location & time-window optimizer using AI carbon forecasts."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy.orm import Session

from app.ml.carbon_prediction import generate_region_forecast
from app.models.datacenter import DataCenter
from app.schemas.intelligent_scheduler import (
    AlternativeScheduleOption,
    ExecutionPlanSummary,
    SchedulerWorkloadInput,
)
from app.services.carbon_calculator import calculate_carbon_savings, calculate_emissions_kg
from app.services.resource_allocator import ResourceAllocationState
from app.services.scheduling_constraints import (
    check_deadline_window_sanity,
    check_window_resources,
    filter_eligible_datacenters,
    floor_utc_hour,
    generate_candidate_start_hours,
)


def _fetch_zone_carbon_curves(
    db: Session,
    zones: List[str],
    anchor: datetime,
    hours_needed: int,
) -> Tuple[Dict[str, Dict[datetime, Tuple[float, float]]], str, str]:
    """Fetch 24h (or extended) hourly carbon intensity & renewable % curves for each zone."""
    curves: Dict[str, Dict[datetime, Tuple[float, float]]] = {}
    data_sources = set()
    forecast_status = "training_pending_baseline_fallback"

    # Use AI prediction engine (supports 24h directly; extends cyclically if deadline > 24h)
    horizon = 24
    for zone in zones:
        fc = generate_region_forecast(
            db=db,
            region=zone,
            horizon_hours=horizon,
            window_hours=4,
            anchor_time=anchor - timedelta(hours=1),
        )
        forecast_status = fc["forecast_status"]
        data_sources.add(fc["data_source"])

        zone_map: Dict[datetime, Tuple[float, float]] = {}
        preds = fc["predictions"]
        for p in preds:
            ts = floor_utc_hour(datetime.fromisoformat(p["prediction_timestamp"]))
            zone_map[ts] = (
                float(p["predicted_carbon_intensity"]),
                float(p["estimated_renewable_pct"]),
            )

        # If workload deadline spans beyond 24h, wrap diurnal curve cleanly so all hours have forecasts
        if hours_needed > horizon and preds:
            for extra_h in range(horizon, hours_needed + 4):
                src_p = preds[extra_h % len(preds)]
                ts = anchor + timedelta(hours=extra_h)
                zone_map[ts] = (
                    float(src_p["predicted_carbon_intensity"]),
                    float(src_p["estimated_renewable_pct"]),
                )

        curves[zone] = zone_map

    return curves, ", ".join(sorted(data_sources)), forecast_status


def _evaluate_baseline_plan(
    workload: SchedulerWorkloadInput,
    all_dcs: List[DataCenter],
    eligible_dcs: List[DataCenter],
    curves: Dict[str, Dict[datetime, Tuple[float, float]]],
    alloc_state: ResourceAllocationState,
) -> Tuple[Optional[ExecutionPlanSummary], bool]:
    """Identify the original (baseline) execution plan at earliest_execution_time."""
    start_hr = floor_utc_hour(workload.earliest_execution_time)
    dur = workload.estimated_duration_hours
    power_kw = workload.estimated_energy_kwh / max(1, dur)

    baseline_dc: Optional[DataCenter] = None
    if workload.original_location:
        target = workload.original_location.strip().upper()
        baseline_dc = next(
            (dc for dc in all_dcs if dc.code.upper() == target or dc.grid_zone.upper() == target),
            None,
        )
    if baseline_dc is None and eligible_dcs:
        baseline_dc = min(eligible_dcs, key=lambda d: d.base_latency_ms)

    if baseline_dc is None:
        return None, False

    curve = curves.get(baseline_dc.grid_zone, {})
    ci_vals = []
    re_vals = []
    for h in range(dur):
        slot = start_hr + timedelta(hours=h)
        if slot not in curve:
            return None, False
        ci, re = curve[slot]
        ci_vals.append(ci)
        re_vals.append(re)

    avg_ci = sum(ci_vals) / len(ci_vals)
    avg_re = sum(re_vals) / len(re_vals)
    emissions_kg = calculate_emissions_kg(workload.estimated_energy_kwh, avg_ci)

    res_ok, util_info, res_note = check_window_resources(
        dc=baseline_dc,
        start_hour=start_hr,
        duration_hours=dur,
        cpu_req=workload.cpu_cores,
        ram_req=workload.ram_gb,
        power_kw_req=power_kw,
        occupancy_by_hour=alloc_state.get_dc_occupancy(baseline_dc.id),
    )

    deadline_hr = floor_utc_hour(workload.deadline)
    meets_deadline = (start_hr + timedelta(hours=dur)) <= deadline_hr

    # If baseline_dc is inactive or fails basic resource limits, baseline may still represent "intended unoptimized plan"
    # only if the DC is active and has forecast data; otherwise baseline is invalid.
    baseline_valid = baseline_dc.is_active and len(ci_vals) == dur

    summary = ExecutionPlanSummary(
        location_code=baseline_dc.code,
        location_name=baseline_dc.name,
        city=baseline_dc.city,
        grid_zone=baseline_dc.grid_zone,
        start_time=start_hr,
        end_time=start_hr + timedelta(hours=dur),
        avg_carbon_intensity_gco2_kwh=round(avg_ci, 2),
        energy_kwh=round(workload.estimated_energy_kwh, 2),
        estimated_emissions_kg=emissions_kg,
        cpu_utilization_after_pct=util_info.get("cpu_util_pct", 0.0),
        ram_utilization_after_pct=util_info.get("ram_util_pct", 0.0),
        power_utilization_after_pct=util_info.get("power_util_pct", 0.0),
        renewable_share_pct=round(avg_re, 1),
        meets_deadline=meets_deadline,
        is_feasible=res_ok and baseline_dc.is_active and meets_deadline,
        notes=None if res_ok else f"Original slot overloaded: {res_note}",
    )
    return summary, baseline_valid


def optimize_single_workload(
    db: Session,
    workload: SchedulerWorkloadInput,
    all_dcs: List[DataCenter],
    alloc_state: ResourceAllocationState,
    top_k: int = 5,
) -> Dict[str, Any]:
    """Run multi-objective carbon + deadline + overload + migration optimization for one workload."""
    earliest = floor_utc_hour(workload.earliest_execution_time)
    deadline = floor_utc_hour(workload.deadline)
    dur = workload.estimated_duration_hours
    power_kw = workload.estimated_energy_kwh / max(1, dur)

    # Step 1: Deadline window sanity check
    window_ok, window_msg = check_deadline_window_sanity(workload)
    if not window_ok:
        return {
            "feasible": False,
            "deadline_status": "deadline_window_too_short",
            "reason": window_msg,
            "infeasibility_reasons": [window_msg],
            "original_plan": None,
            "optimized_plan": None,
            "baseline_valid": False,
            "alternative_options": [],
            "data_source": "PostgreSQL DataCentre & Grid Telemetry",
            "forecast_status": "not_evaluated",
        }

    # Step 2: Filter eligible DCs
    eligible_dcs, dc_rejections = filter_eligible_datacenters(all_dcs, workload)

    # Fetch carbon curves for all relevant zones (eligible + baseline)
    zones_needed = sorted({dc.grid_zone for dc in all_dcs})
    span_hours = max(24, int((deadline - earliest).total_seconds() // 3600) + 2)
    curves, data_source, forecast_status = _fetch_zone_carbon_curves(
        db=db, zones=zones_needed, anchor=earliest, hours_needed=span_hours
    )

    # Evaluate valid baseline plan before checking if any eligible DC exists
    original_plan, baseline_valid = _evaluate_baseline_plan(
        workload=workload,
        all_dcs=all_dcs,
        eligible_dcs=eligible_dcs,
        curves=curves,
        alloc_state=alloc_state,
    )

    if not eligible_dcs:
        return {
            "feasible": False,
            "deadline_status": "infeasible",
            "reason": "No eligible Indian data centre meets hardware, power, or location constraints.",
            "infeasibility_reasons": dc_rejections,
            "original_plan": original_plan,
            "optimized_plan": None,
            "baseline_valid": baseline_valid,
            "alternative_options": [],
            "data_source": data_source,
            "forecast_status": forecast_status,
        }

    candidate_starts = generate_candidate_start_hours(workload)
    priority_deadline_weight = {"high": 0.45, "medium": 0.18, "low": 0.05}[workload.priority]

    feasible_candidates: List[Dict[str, Any]] = []
    window_failures: List[str] = list(dc_rejections)

    for dc in eligible_dcs:
        curve = curves.get(dc.grid_zone, {})
        occ = alloc_state.get_dc_occupancy(dc.id)
        dc_had_feasible = False

        for start_hr in candidate_starts:
            end_hr = start_hr + timedelta(hours=dur)
            if end_hr > deadline:
                continue

            res_ok, util_info, fail_reason = check_window_resources(
                dc=dc,
                start_hour=start_hr,
                duration_hours=dur,
                cpu_req=workload.cpu_cores,
                ram_req=workload.ram_gb,
                power_kw_req=power_kw,
                occupancy_by_hour=occ,
            )
            if not res_ok:
                if not dc_had_feasible and len(window_failures) < 12:
                    window_failures.append(fail_reason)
                continue

            ci_vals = []
            re_vals = []
            for h in range(dur):
                slot = start_hr + timedelta(hours=h)
                ci, re = curve.get(slot, (580.0, 28.0))
                ci_vals.append(ci)
                re_vals.append(re)

            avg_ci = sum(ci_vals) / len(ci_vals)
            avg_re = sum(re_vals) / len(re_vals)
            est_emissions = calculate_emissions_kg(workload.estimated_energy_kwh, avg_ci)

            # Multi-objective cost function:
            # 1. Carbon emissions (primary weight 1.0)
            # 2. Deadline risk (consuming slack toward deadline)
            # 3. Resource overload pressure (penalize pushing CPU/RAM/Power > 75%)
            # 4. Unnecessary movement penalty (small cost if moving away from original_plan location)
            delay_hours = max(0.0, (start_hr - earliest).total_seconds() / 3600.0)
            slack_hours = max(0.0, (deadline - end_hr).total_seconds() / 3600.0)
            deadline_risk = priority_deadline_weight * delay_hours + (0.6 if slack_hours < 1 else 0.0)

            peak_util = max(
                util_info["cpu_util_pct"],
                util_info["ram_util_pct"],
                util_info["power_util_pct"],
            )
            overload_penalty = max(0.0, (peak_util - 70.0) * 0.08)

            moved = bool(original_plan and dc.code != original_plan.location_code)
            movement_penalty = 0.35 if moved else 0.0

            objective_score = round(
                est_emissions + deadline_risk + overload_penalty + movement_penalty, 4
            )

            dc_had_feasible = True
            feasible_candidates.append(
                {
                    "dc": dc,
                    "start_time": start_hr,
                    "end_time": end_hr,
                    "avg_ci": round(avg_ci, 2),
                    "avg_re": round(avg_re, 1),
                    "emissions_kg": est_emissions,
                    "util_info": util_info,
                    "objective_score": objective_score,
                    "moved": moved,
                }
            )

    if not feasible_candidates:
        return {
            "feasible": False,
            "deadline_status": "infeasible",
            "reason": (
                "No feasible execution slot satisfies CPU, RAM, Power, and Deadline constraints simultaneously."
            ),
            "infeasibility_reasons": window_failures or ["All candidate windows lacked sufficient free capacity."],
            "original_plan": original_plan,
            "optimized_plan": None,
            "baseline_valid": baseline_valid,
            "alternative_options": [],
            "data_source": data_source,
            "forecast_status": forecast_status,
        }

    feasible_candidates.sort(key=lambda c: c["objective_score"])

    # Keep best slot per distinct datacentre (plus top overall slots) for clear alternatives
    seen_dc_ids = set()
    ranked: List[Dict[str, Any]] = []
    for cand in feasible_candidates:
        if cand["dc"].id not in seen_dc_ids:
            seen_dc_ids.add(cand["dc"].id)
            ranked.append(cand)
        if len(ranked) >= top_k:
            break

    best = ranked[0]
    best_dc: DataCenter = best["dc"]
    baseline_kg = original_plan.estimated_emissions_kg if (baseline_valid and original_plan) else None
    savings_kg, savings_pct, savings_msg = calculate_carbon_savings(
        baseline_emissions_kg=baseline_kg,
        optimized_emissions_kg=best["emissions_kg"],
        baseline_valid=baseline_valid,
    )

    if not workload.is_flexible:
        flex_note = "Workload is marked non-flexible (start time locked to earliest execution time)."
    elif best["moved"] and original_plan:
        flex_note = (
            f"Shifted from {original_plan.location_code} ({original_plan.grid_zone}) to cleaner "
            f"{best_dc.code} ({best_dc.grid_zone}) during {best['avg_ci']:.1f} gCO2e/kWh window."
        )
    else:
        flex_note = (
            f"Scheduled in {best_dc.code} ({best_dc.grid_zone}) at lowest-carbon window "
            f"({best['avg_ci']:.1f} gCO2e/kWh, ~{best['avg_re']:.1f}% renewable)."
        )

    reason = f"{flex_note} {savings_msg}".strip()

    optimized_plan = ExecutionPlanSummary(
        location_code=best_dc.code,
        location_name=best_dc.name,
        city=best_dc.city,
        grid_zone=best_dc.grid_zone,
        start_time=best["start_time"],
        end_time=best["end_time"],
        avg_carbon_intensity_gco2_kwh=best["avg_ci"],
        energy_kwh=round(workload.estimated_energy_kwh, 2),
        estimated_emissions_kg=best["emissions_kg"],
        cpu_utilization_after_pct=best["util_info"]["cpu_util_pct"],
        ram_utilization_after_pct=best["util_info"]["ram_util_pct"],
        power_utilization_after_pct=best["util_info"]["power_util_pct"],
        renewable_share_pct=best["avg_re"],
        meets_deadline=True,
        is_feasible=True,
        notes=reason,
    )

    alternatives: List[AlternativeScheduleOption] = []
    for idx, cand in enumerate(ranked[1:], start=2):
        c_dc: DataCenter = cand["dc"]
        alt_sav_kg, alt_sav_pct, _ = calculate_carbon_savings(
            baseline_emissions_kg=baseline_kg,
            optimized_emissions_kg=cand["emissions_kg"],
            baseline_valid=baseline_valid,
        )
        alternatives.append(
            AlternativeScheduleOption(
                rank=idx,
                location_code=c_dc.code,
                location_name=c_dc.name,
                city=c_dc.city,
                grid_zone=c_dc.grid_zone,
                start_time=cand["start_time"],
                end_time=cand["end_time"],
                avg_carbon_intensity_gco2_kwh=cand["avg_ci"],
                estimated_emissions_kg=cand["emissions_kg"],
                carbon_savings_kg=alt_sav_kg,
                savings_pct=alt_sav_pct,
                cpu_utilization_after_pct=cand["util_info"]["cpu_util_pct"],
                ram_utilization_after_pct=cand["util_info"]["ram_util_pct"],
                power_utilization_after_pct=cand["util_info"]["power_util_pct"],
                objective_score=cand["objective_score"],
                reason=(
                    f"{c_dc.city} ({c_dc.grid_zone}) @ {cand['avg_ci']:.1f} gCO2e/kWh; "
                    f"{cand['util_info']['cpu_util_pct']:.1f}% CPU util."
                ),
            )
        )

    return {
        "feasible": True,
        "deadline_status": "met",
        "selected_dc": best_dc,
        "selected_start": best["start_time"],
        "selected_end": best["end_time"],
        "expected_emissions_kg": best["emissions_kg"],
        "baseline_emissions_kg": baseline_kg,
        "carbon_savings_kg": savings_kg,
        "savings_pct": savings_pct,
        "baseline_valid": baseline_valid,
        "reason": reason,
        "infeasibility_reasons": [],
        "original_plan": original_plan,
        "optimized_plan": optimized_plan,
        "alternative_options": alternatives,
        "data_source": data_source,
        "forecast_status": forecast_status,
    }
