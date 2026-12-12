from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import numpy as np
import simpy

from app.ml.features import IST


@dataclass
class SimWorkloadSpec:
    id: int
    name: str
    workload_type: str
    required_compute_units: int
    estimated_power_kw: float
    duration_hours: int
    arrival_hour: int
    deadline_hour: int
    max_latency_ms: float
    eligible_zones: List[str]
    preferred_datacenter_id: Optional[int]
    flexible: bool = True


@dataclass
class SimDataCenterSpec:
    id: int
    code: str
    name: str
    city: str
    grid_zone: str
    total_compute_units: int
    max_power_kw: float
    pue: float
    base_latency_ms: float


def _run_single_strategy(
    strategy: str,
    duration_hours: int,
    datacenters: List[SimDataCenterSpec],
    workloads: List[SimWorkloadSpec],
    carbon_curves: Dict[str, List[float]],
    renewable_availability_pct: int = 55,
    region_aware: bool = False,
) -> Dict[str, Any]:
    """Run a discrete-event SimPy simulation for one scheduling strategy."""
    env = simpy.Environment()

    # Track finite compute unit pools using simpy.Container per datacentre
    dc_containers: Dict[int, simpy.Container] = {
        dc.id: simpy.Container(env, capacity=dc.total_compute_units, init=dc.total_compute_units)
        for dc in datacenters
    }
    dc_map = {dc.id: dc for dc in datacenters}

    # Pre-booked virtual occupancy matrix for smart temporal placement
    booked_units: Dict[int, List[int]] = {dc.id: [0] * (duration_hours + 72) for dc in datacenters}

    hourly_emissions = [0.0] * duration_hours
    hourly_power_kw = [0.0] * duration_hours
    hourly_active_jobs = [0] * duration_hours
    dc_compute_hours: Dict[int, float] = {dc.id: 0.0 for dc in datacenters}
    dc_emissions_kg: Dict[int, float] = {dc.id: 0.0 for dc in datacenters}
    dc_jobs_count: Dict[int, int] = {dc.id: 0 for dc in datacenters}

    job_outcomes: List[Dict[str, Any]] = []

    def _eligible_dcs(w: SimWorkloadSpec) -> List[SimDataCenterSpec]:
        candidates = []
        allow_all = not w.eligible_zones or "ALL" in w.eligible_zones
        for dc in datacenters:
            if not allow_all and dc.grid_zone not in w.eligible_zones:
                continue
            if dc.base_latency_ms > w.max_latency_ms:
                continue
            if dc.total_compute_units < w.required_compute_units:
                continue
            candidates.append(dc)
        if not candidates:
            # Fallback to any datacentre that fits compute units
            candidates = [dc for dc in datacenters if dc.total_compute_units >= w.required_compute_units]
        return candidates or datacenters

    def _choose_assignment(w: SimWorkloadSpec) -> tuple[SimDataCenterSpec, int]:
        candidates = _eligible_dcs(w)
        if strategy == "baseline":
            # Carbon-unaware: pick preferred DC or lowest-latency eligible DC immediately at arrival
            chosen = None
            if w.preferred_datacenter_id and w.preferred_datacenter_id in dc_map:
                pref = dc_map[w.preferred_datacenter_id]
                if pref in candidates:
                    chosen = pref
            if chosen is None:
                chosen = min(candidates, key=lambda d: d.base_latency_ms)
            return chosen, w.arrival_hour

        # Inflexible workloads execute immediately; flexible jobs can shift.
        if not w.flexible:
            return min(candidates, key=lambda d: d.base_latency_ms), w.arrival_hour
        if not region_aware:
            preferred = dc_map.get(w.preferred_datacenter_id) if w.preferred_datacenter_id else None
            candidates = [preferred] if preferred in candidates else [min(candidates, key=lambda d: d.base_latency_ms)]
        # GreenSched carbon-aware temporal choice, optionally across eligible regions.
        latest_start = max(w.arrival_hour, w.deadline_hour - w.duration_hours)
        best_score = float("inf")
        best_dc = candidates[0]
        best_start = w.arrival_hour

        for dc in candidates:
            curve = carbon_curves.get(dc.grid_zone, [580.0] * (duration_hours + 72))
            for start_h in range(w.arrival_hour, min(latest_start + 1, duration_hours)):
                end_h = start_h + w.duration_hours
                fits_capacity = all(
                    booked_units[dc.id][h] + w.required_compute_units <= dc.total_compute_units
                    for h in range(start_h, min(end_h, len(booked_units[dc.id])))
                )
                if not fits_capacity:
                    continue

                window_ci = curve[start_h:end_h]
                avg_ci = float(np.mean(window_ci)) if window_ci else 580.0
                # PUE-adjusted energy emissions (kg CO2)
                # Renewable availability is a clearly modeled adjustment to grid mix.
                effective_ci = avg_ci * (1.0 - min(100, max(0, renewable_availability_pct)) / 100.0)
                est_kg = (w.estimated_power_kw * dc.pue * w.duration_hours * effective_ci) / 1000.0
                # Tiny tie-breaker preferring earlier completion & lower latency
                tie_breaker = 0.015 * (start_h - w.arrival_hour) + 0.005 * dc.base_latency_ms
                score = est_kg + tie_breaker
                if score < best_score:
                    best_score = score
                    best_dc = dc
                    best_start = start_h

        return best_dc, best_start

    def workload_process(w: SimWorkloadSpec):
        if w.arrival_hour > 0:
            yield env.timeout(w.arrival_hour)

        target_dc, planned_start = _choose_assignment(w)
        if strategy == "optimized":
            for h in range(planned_start, min(planned_start + w.duration_hours, len(booked_units[target_dc.id]))):
                booked_units[target_dc.id][h] += w.required_compute_units
            delay = max(0, planned_start - int(env.now))
            if delay > 0:
                yield env.timeout(delay)

        enqueue_time = float(env.now)
        units_needed = min(w.required_compute_units, target_dc.total_compute_units)
        yield dc_containers[target_dc.id].get(units_needed)

        start_time = float(env.now)
        wait_hours = start_time - w.arrival_hour
        curve = carbon_curves.get(target_dc.grid_zone, [580.0] * (duration_hours + 72))

        job_emissions = 0.0
        effective_power = w.estimated_power_kw * target_dc.pue
        for offset in range(w.duration_hours):
            sim_hour = int(start_time) + offset
            ci = curve[min(sim_hour, len(curve) - 1)]
            modeled_ci = ci * (1.0 - min(100, max(0, renewable_availability_pct)) / 100.0)
            hour_kg = (effective_power * modeled_ci) / 1000.0
            job_emissions += hour_kg
            if 0 <= sim_hour < duration_hours:
                hourly_emissions[sim_hour] += hour_kg
                hourly_power_kw[sim_hour] += effective_power
                hourly_active_jobs[sim_hour] += 1
                dc_compute_hours[target_dc.id] += units_needed
                dc_emissions_kg[target_dc.id] += hour_kg
            yield env.timeout(1)

        yield dc_containers[target_dc.id].put(units_needed)
        finish_time = float(env.now)
        dc_jobs_count[target_dc.id] += 1

        job_outcomes.append(
            {
                "workload_id": w.id,
                "name": w.name,
                "datacenter_code": target_dc.code,
                "grid_zone": target_dc.grid_zone,
                "arrival_hour": w.arrival_hour,
                "start_hour": round(start_time, 2),
                "finish_hour": round(finish_time, 2),
                "wait_hours": round(wait_hours, 2),
                "sla_met": finish_time <= w.deadline_hour,
                "emissions_kg": round(job_emissions, 3),
                "enqueue_time": enqueue_time,
            }
        )

    for wl in workloads:
        env.process(workload_process(wl))

    env.run(until=duration_hours + 48)

    total_emissions = round(sum(o["emissions_kg"] for o in job_outcomes), 3)
    sla_met_pct = (
        round(100.0 * sum(1 for o in job_outcomes if o["sla_met"]) / len(job_outcomes), 2)
        if job_outcomes
        else 100.0
    )
    avg_wait = (
        round(float(np.mean([o["wait_hours"] for o in job_outcomes])), 2)
        if job_outcomes
        else 0.0
    )
    peak_power = round(max(hourly_power_kw) if hourly_power_kw else 0.0, 2)

    utilization = []
    for dc in datacenters:
        cap_hours = max(1, dc.total_compute_units * duration_hours)
        util_pct = round(100.0 * dc_compute_hours[dc.id] / cap_hours, 2)
        utilization.append(
            {
                "datacenter_id": dc.id,
                "code": dc.code,
                "name": dc.name,
                "city": dc.city,
                "grid_zone": dc.grid_zone,
                "utilization_pct": min(100.0, util_pct),
                "emissions_kg": round(dc_emissions_kg[dc.id], 2),
                "jobs_executed": dc_jobs_count[dc.id],
            }
        )

    return {
        "total_emissions_kg": total_emissions,
        "sla_met_pct": sla_met_pct,
        "avg_wait_hours": avg_wait,
        "peak_power_kw": peak_power,
        "hourly_emissions": [round(v, 3) for v in hourly_emissions],
        "hourly_power_kw": [round(v, 2) for v in hourly_power_kw],
        "hourly_active_jobs": hourly_active_jobs,
        "utilization": utilization,
        "job_outcomes": job_outcomes,
    }


def run_comparative_simulation(
    datacenters: List[SimDataCenterSpec],
    workloads: List[SimWorkloadSpec],
    carbon_curves: Dict[str, List[float]],
    duration_hours: int = 48,
    start_time: Optional[datetime] = None,
    scheduler_mode: str = "carbon",
    renewable_availability_pct: int = 55,
) -> Dict[str, Any]:
    """Execute side-by-side SimPy baseline vs GreenSched carbon-aware cluster simulation."""
    anchor = start_time or datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    if anchor.tzinfo is None:
        anchor = anchor.replace(tzinfo=timezone.utc)

    baseline = _run_single_strategy(
        "baseline", duration_hours, datacenters, workloads, carbon_curves,
        renewable_availability_pct=renewable_availability_pct,
    )
    optimized = _run_single_strategy(
        "optimized", duration_hours, datacenters, workloads, carbon_curves,
        renewable_availability_pct=renewable_availability_pct,
        region_aware=scheduler_mode == "multi_region",
    )
    if scheduler_mode == "traditional":
        optimized = baseline

    base_kg = baseline["total_emissions_kg"]
    opt_kg = optimized["total_emissions_kg"]
    # Preserve negative savings when an optimized run performs worse than baseline.
    savings_kg = round(base_kg - opt_kg, 3)
    savings_pct = round((100.0 * savings_kg / base_kg) if base_kg > 0 else 0.0, 2)

    timeline = []
    for h in range(duration_hours):
        ts_utc = anchor + timedelta(hours=h)
        ts_ist = ts_utc.astimezone(IST)
        # Average grid carbon across active zones at hour h for context overlay
        zone_vals = [curve[min(h, len(curve) - 1)] for curve in carbon_curves.values() if curve]
        avg_grid_ci = round(float(np.mean(zone_vals)), 2) if zone_vals else 580.0
        timeline.append(
            {
                "hour_offset": h,
                "timestamp": ts_utc.isoformat(),
                "ist_label": ts_ist.strftime("%d %b %H:%M"),
                "baseline_emissions_kg": baseline["hourly_emissions"][h],
                "optimized_emissions_kg": optimized["hourly_emissions"][h],
                "baseline_power_kw": baseline["hourly_power_kw"][h],
                "optimized_power_kw": optimized["hourly_power_kw"][h],
                "baseline_active_jobs": baseline["hourly_active_jobs"][h],
                "optimized_active_jobs": optimized["hourly_active_jobs"][h],
                "avg_grid_carbon_gco2_kwh": avg_grid_ci,
            }
        )

    # Merge per-DC utilization comparing baseline vs optimized
    base_util_map = {u["datacenter_id"]: u for u in baseline["utilization"]}
    dc_comparison = []
    for opt_u in optimized["utilization"]:
        bu = base_util_map.get(opt_u["datacenter_id"], {})
        dc_comparison.append(
            {
                "datacenter_id": opt_u["datacenter_id"],
                "code": opt_u["code"],
                "name": opt_u["name"],
                "city": opt_u["city"],
                "grid_zone": opt_u["grid_zone"],
                "baseline_utilization_pct": bu.get("utilization_pct", 0.0),
                "optimized_utilization_pct": opt_u["utilization_pct"],
                "baseline_emissions_kg": bu.get("emissions_kg", 0.0),
                "optimized_emissions_kg": opt_u["emissions_kg"],
                "baseline_jobs": bu.get("jobs_executed", 0),
                "optimized_jobs": opt_u["jobs_executed"],
            }
        )

    return {
        "baseline_emissions_kg": base_kg,
        "optimized_emissions_kg": opt_kg,
        "carbon_savings_kg": savings_kg,
        "savings_pct": savings_pct,
        "baseline_sla_met_pct": baseline["sla_met_pct"],
        "optimized_sla_met_pct": optimized["sla_met_pct"],
        "avg_wait_hours": optimized["avg_wait_hours"],
        "peak_power_kw": optimized["peak_power_kw"],
        "summary": {
            "baseline_avg_wait_hours": baseline["avg_wait_hours"],
            "optimized_avg_wait_hours": optimized["avg_wait_hours"],
            "baseline_peak_power_kw": baseline["peak_power_kw"],
            "optimized_peak_power_kw": optimized["peak_power_kw"],
            "workloads_simulated": len(workloads),
            "baseline_energy_kwh": round(sum(baseline["hourly_power_kw"]), 2),
            "optimized_energy_kwh": round(sum(optimized["hourly_power_kw"]), 2),
            "baseline_completed": len(baseline["job_outcomes"]),
            "optimized_completed": len(optimized["job_outcomes"]),
            "optimized_avg_completion_hours": round(
                float(np.mean([o["finish_hour"] - o["arrival_hour"] for o in optimized["job_outcomes"]])), 2
            ) if optimized["job_outcomes"] else 0.0,
            "optimized_deadline_violations": sum(1 for o in optimized["job_outcomes"] if not o["sla_met"]),
            "optimized_workload_outcomes": optimized["job_outcomes"],
        },
        "timeline": timeline,
        "datacenter_utilization": dc_comparison,
    }
