"""Resource allocation matrix tracking CPU, RAM, and Power reservations per DC and hour."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Dict, List

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.datacenter import DataCenter
from app.models.workload import Workload
from app.services.scheduling_constraints import floor_utc_hour


class ResourceAllocationState:
    """Mutable hourly resource occupancy table across all Indian data centres."""

    def __init__(self, datacenters: List[DataCenter]) -> None:
        self.datacenters = {dc.id: dc for dc in datacenters}
        self.occupancy: Dict[int, Dict[datetime, Dict[str, float]]] = {
            dc.id: {} for dc in datacenters
        }

    def reserve(
        self,
        dc_id: int,
        start_hour: datetime,
        duration_hours: int,
        cpu_cores: int,
        ram_gb: int,
        power_kw: float,
    ) -> None:
        dc_occ = self.occupancy.setdefault(dc_id, {})
        base = floor_utc_hour(start_hour)
        for h in range(duration_hours):
            slot = base + timedelta(hours=h)
            entry = dc_occ.setdefault(slot, {"cpu": 0.0, "ram": 0.0, "power_kw": 0.0})
            entry["cpu"] += float(cpu_cores)
            entry["ram"] += float(ram_gb)
            entry["power_kw"] += float(power_kw)

    def get_dc_occupancy(self, dc_id: int) -> Dict[datetime, Dict[str, float]]:
        return self.occupancy.get(dc_id, {})

    def snapshot_utilization(self, dc_id: int, at_hour: datetime) -> Dict[str, float]:
        dc = self.datacenters[dc_id]
        used = self.occupancy.get(dc_id, {}).get(
            floor_utc_hour(at_hour), {"cpu": 0.0, "ram": 0.0, "power_kw": 0.0}
        )
        avail_cpu = max(0, int(dc.total_cpu_cores - used["cpu"]))
        avail_ram = max(0, int(dc.total_ram_gb - used["ram"]))
        avail_power = max(0.0, round(dc.max_power_kw - used["power_kw"], 1))
        util_pct = round(
            max(
                100.0 * used["cpu"] / max(1, dc.total_cpu_cores),
                100.0 * used["ram"] / max(1, dc.total_ram_gb),
            ),
            1,
        )
        return {
            "available_cpu_cores": avail_cpu,
            "available_ram_gb": avail_ram,
            "available_power_kw": avail_power,
            "current_utilization_pct": util_pct,
        }


def load_persisted_allocation_state(
    db: Session,
    datacenters: List[DataCenter],
    exclude_workload_id: int | None = None,
) -> ResourceAllocationState:
    """Hydrate hourly CPU, RAM, and Power reservations from active/scheduled PostgreSQL workloads."""
    state = ResourceAllocationState(datacenters)

    stmt = select(Workload).where(
        Workload.status.in_(["scheduled", "running"]),
        Workload.assigned_datacenter_id.is_not(None),
        Workload.scheduled_start.is_not(None),
        Workload.scheduled_end.is_not(None),
    )
    if exclude_workload_id is not None:
        stmt = stmt.where(Workload.id != exclude_workload_id)

    for job in db.scalars(stmt).all():
        if job.assigned_datacenter_id is None or job.scheduled_start is None:
            continue
        state.reserve(
            dc_id=job.assigned_datacenter_id,
            start_hour=job.scheduled_start,
            duration_hours=max(1, job.duration_hours),
            cpu_cores=job.cpu_cores_required,
            ram_gb=job.ram_gb_required,
            power_kw=job.estimated_power_kw,
        )

    return state
