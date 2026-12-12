"""Constraint verification for data centre eligibility, deadlines, CPU, RAM, and power."""

from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Dict, List, Tuple

from app.models.datacenter import DataCenter
from app.schemas.intelligent_scheduler import SchedulerWorkloadInput


def normalize_utc(dt: datetime) -> datetime:
    if dt.tzinfo is None:
        return dt.replace(tzinfo=timezone.utc)
    return dt.astimezone(timezone.utc)


def floor_utc_hour(dt: datetime) -> datetime:
    return normalize_utc(dt).replace(minute=0, second=0, microsecond=0)


def check_deadline_window_sanity(workload: SchedulerWorkloadInput) -> Tuple[bool, str]:
    """Verify earliest execution time + execution duration fits before hard deadline."""
    earliest = floor_utc_hour(workload.earliest_execution_time)
    deadline = floor_utc_hour(workload.deadline)
    if deadline <= earliest:
        return (
            False,
            f"Hard deadline ({deadline.isoformat()}) is not after earliest execution time ({earliest.isoformat()}).",
        )
    available_hours = (deadline - earliest).total_seconds() / 3600.0
    if available_hours < workload.estimated_duration_hours:
        return (
            False,
            f"Available execution window ({available_hours:.1f}h) is shorter than estimated duration ({workload.estimated_duration_hours}h).",
        )
    return True, "Deadline window can accommodate execution duration."


def is_location_allowed(dc: DataCenter, allowed_locations: List[str]) -> bool:
    """Match allowed_locations against ALL, DC code, city, state, or grid_zone."""
    if not allowed_locations or any(loc.strip().upper() == "ALL" for loc in allowed_locations):
        return True
    normalized = {loc.strip().upper() for loc in allowed_locations if loc.strip()}
    return (
        dc.code.upper() in normalized
        or dc.grid_zone.upper() in normalized
        or dc.city.upper() in normalized
        or dc.state.upper() in normalized
    )


def filter_eligible_datacenters(
    datacenters: List[DataCenter],
    workload: SchedulerWorkloadInput,
) -> Tuple[List[DataCenter], List[str]]:
    """Filter data centres by operational availability, location eligibility, and peak hardware limits."""
    eligible: List[DataCenter] = []
    rejections: List[str] = []
    avg_power_kw = workload.estimated_energy_kwh / max(1, workload.estimated_duration_hours)

    for dc in datacenters:
        if not dc.is_active:
            rejections.append(f"{dc.code} ({dc.city}): operationally unavailable / maintenance mode.")
            continue
        if not is_location_allowed(dc, workload.allowed_locations):
            rejections.append(
                f"{dc.code} ({dc.city}, {dc.grid_zone}): excluded by allowed_locations {workload.allowed_locations}."
            )
            continue
        if dc.total_cpu_cores < workload.cpu_cores:
            rejections.append(
                f"{dc.code}: total CPU cores ({dc.total_cpu_cores}) < required ({workload.cpu_cores})."
            )
            continue
        if dc.total_ram_gb < workload.ram_gb:
            rejections.append(
                f"{dc.code}: total RAM ({dc.total_ram_gb} GB) < required ({workload.ram_gb} GB)."
            )
            continue
        if dc.max_power_kw < avg_power_kw:
            rejections.append(
                f"{dc.code}: power capacity ({dc.max_power_kw:.0f} kW) < workload power draw ({avg_power_kw:.1f} kW)."
            )
            continue
        eligible.append(dc)

    return eligible, rejections


def generate_candidate_start_hours(workload: SchedulerWorkloadInput) -> List[datetime]:
    """Enumerate valid hourly start timestamps respecting flexibility and deadline."""
    earliest = floor_utc_hour(workload.earliest_execution_time)
    if not workload.is_flexible:
        return [earliest]

    deadline = floor_utc_hour(workload.deadline)
    latest_start = deadline - timedelta(hours=workload.estimated_duration_hours)
    num_starts = int((latest_start - earliest).total_seconds() // 3600) + 1
    return [earliest + timedelta(hours=offset) for offset in range(max(0, num_starts))]


def check_window_resources(
    dc: DataCenter,
    start_hour: datetime,
    duration_hours: int,
    cpu_req: int,
    ram_req: int,
    power_kw_req: float,
    occupancy_by_hour: Dict[datetime, Dict[str, float]],
) -> Tuple[bool, Dict[str, float], str]:
    """Verify CPU, RAM, and Power capacity for every hour of [start_hour, start_hour + duration)."""
    max_cpu_util = 0.0
    max_ram_util = 0.0
    max_power_util = 0.0

    for h in range(duration_hours):
        slot = start_hour + timedelta(hours=h)
        used = occupancy_by_hour.get(slot, {"cpu": 0.0, "ram": 0.0, "power_kw": 0.0})
        avail_cpu = dc.total_cpu_cores - used["cpu"]
        avail_ram = dc.total_ram_gb - used["ram"]
        avail_power = dc.max_power_kw - used["power_kw"]

        if avail_cpu < cpu_req:
            return (
                False,
                {},
                f"{dc.code} at {slot.isoformat()}: insufficient CPU ({avail_cpu:.0f} avail < {cpu_req} req).",
            )
        if avail_ram < ram_req:
            return (
                False,
                {},
                f"{dc.code} at {slot.isoformat()}: insufficient RAM ({avail_ram:.0f} GB avail < {ram_req} GB req).",
            )
        if avail_power < power_kw_req:
            return (
                False,
                {},
                f"{dc.code} at {slot.isoformat()}: insufficient power ({avail_power:.1f} kW avail < {power_kw_req:.1f} kW req).",
            )

        max_cpu_util = max(max_cpu_util, 100.0 * (used["cpu"] + cpu_req) / max(1, dc.total_cpu_cores))
        max_ram_util = max(max_ram_util, 100.0 * (used["ram"] + ram_req) / max(1, dc.total_ram_gb))
        max_power_util = max(max_power_util, 100.0 * (used["power_kw"] + power_kw_req) / max(1.0, dc.max_power_kw))

    return (
        True,
        {
            "cpu_util_pct": round(max_cpu_util, 2),
            "ram_util_pct": round(max_ram_util, 2),
            "power_util_pct": round(max_power_util, 2),
        },
        "OK",
    )
