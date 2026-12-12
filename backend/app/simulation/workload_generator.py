"""Deterministic workload arrival and deadline generation for the twin."""
from __future__ import annotations

import random
from typing import List

from app.schemas.simulation import SimulationCreateRequest
from app.simulation.engine import SimWorkloadSpec


def build_workload_specs(req: SimulationCreateRequest, dcs: list, templates: list) -> List[SimWorkloadSpec]:
    rng = random.Random(req.random_seed)
    specs = []
    dc_ids = [dc.id for dc in dcs]
    horizon = max(1, req.duration_hours)
    arrival_clock = 0.0
    for i in range(req.workload_count):
        title, wtype, units, power, duration, _slack, max_lat, zones = templates[i % len(templates)]
        if req.scenario_type == "ai_training_surge":
            units, power, duration = min(144, int(units * 1.35)), round(power * 1.3, 1), min(10, duration + 2)
        # Arrival rate controls how tightly arrivals cluster in the configured horizon.
        mean_gap = max(0.25, 1.0 / req.arrival_rate_per_hour)
        arrival_clock += rng.expovariate(1.0 / mean_gap) if i else 0
        arrival = min(horizon - 1, int(arrival_clock))
        arrival = min(arrival, max(0, horizon - duration - 1))
        deadline = min(horizon + 24, arrival + duration + req.deadline_slack_hours)
        eligible = zones if req.grid_zone_filter == "ALL" else [req.grid_zone_filter]
        flexible = rng.random() < req.flexibility_pct / 100
        specs.append(SimWorkloadSpec(
            id=i + 1, name=f"{title} #{i + 1}", workload_type=wtype,
            required_compute_units=units, estimated_power_kw=power,
            duration_hours=duration, arrival_hour=arrival, deadline_hour=deadline,
            max_latency_ms=max_lat, eligible_zones=eligible,
            preferred_datacenter_id=dc_ids[i % len(dc_ids)] if dc_ids else None,
            flexible=flexible,
        ))
    return specs
