from typing import List, Optional

from fastapi import APIRouter, Depends, Query
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.exceptions import ResourceNotFoundError
from app.models.audit_log import AuditLog
from app.models.datacenter import DataCenter
from app.models.workload import Workload
from app.schemas.datacenter import DataCenterRead, DataCenterUpdate
from app.services.grid_service import get_current_grid_status

router = APIRouter(prefix="/datacenters", tags=["DataCentres"])


@router.get("", response_model=List[DataCenterRead], summary="List Indian data centres")
def list_datacenters(
    grid_zone: Optional[str] = Query(default=None),
    active_only: bool = Query(default=False),
    db: Session = Depends(get_db),
) -> List[DataCenterRead]:
    stmt = select(DataCenter).order_by(DataCenter.id)
    if grid_zone and grid_zone != "ALL":
        stmt = stmt.where(DataCenter.grid_zone == grid_zone)
    if active_only:
        stmt = stmt.where(DataCenter.is_active.is_(True))

    dcs = list(db.scalars(stmt).all())
    active_jobs = list(
        db.scalars(select(Workload).where(Workload.status.in_(["scheduled", "running"]))).all()
    )

    allocated_by_dc: dict[int, int] = {}
    cpu_used_by_dc: dict[int, int] = {}
    ram_used_by_dc: dict[int, int] = {}
    for job in active_jobs:
        if job.assigned_datacenter_id is not None:
            allocated_by_dc[job.assigned_datacenter_id] = (
                allocated_by_dc.get(job.assigned_datacenter_id, 0) + job.required_compute_units
            )
            cpu_used_by_dc[job.assigned_datacenter_id] = (
                cpu_used_by_dc.get(job.assigned_datacenter_id, 0) + job.cpu_cores_required
            )
            ram_used_by_dc[job.assigned_datacenter_id] = (
                ram_used_by_dc.get(job.assigned_datacenter_id, 0) + job.ram_gb_required
            )

    grid_status = get_current_grid_status(db)
    zone_map = {r.grid_zone: r for r in grid_status.regions}

    result: List[DataCenterRead] = []
    for dc in dcs:
        used = min(dc.total_compute_units, allocated_by_dc.get(dc.id, 0))
        avail = max(0, dc.total_compute_units - used)
        avail_cpu = max(0, dc.total_cpu_cores - cpu_used_by_dc.get(dc.id, 0))
        avail_ram = max(0, dc.total_ram_gb - ram_used_by_dc.get(dc.id, 0))
        util_pct = round((100.0 * used / dc.total_compute_units) if dc.total_compute_units > 0 else 0.0, 1)
        z_snap = zone_map.get(dc.grid_zone)

        item = DataCenterRead.model_validate(dc)
        item.allocated_compute_units = used
        item.available_compute_units = avail
        item.available_cpu_cores = avail_cpu
        item.available_ram_gb = avail_ram
        item.utilization_pct = util_pct
        item.current_carbon_intensity_gco2_kwh = z_snap.carbon_intensity_gco2_kwh if z_snap else None
        item.current_renewable_pct = z_snap.renewable_pct if z_snap else None
        result.append(item)

    return result


@router.patch("/{datacenter_id}", response_model=DataCenterRead, summary="Update data centre status or capacity")
def update_datacenter(
    datacenter_id: int,
    payload: DataCenterUpdate,
    db: Session = Depends(get_db),
) -> DataCenterRead:
    dc = db.scalar(select(DataCenter).where(DataCenter.id == datacenter_id))
    if dc is None:
        raise ResourceNotFoundError("DataCenter", datacenter_id)

    changes = {}
    if payload.is_active is not None:
        dc.is_active = payload.is_active
        changes["is_active"] = payload.is_active
    if payload.total_compute_units is not None:
        dc.total_compute_units = payload.total_compute_units
        changes["total_compute_units"] = payload.total_compute_units
    if payload.renewable_ppa_pct is not None:
        dc.renewable_ppa_pct = payload.renewable_ppa_pct
        changes["renewable_ppa_pct"] = payload.renewable_ppa_pct

    db.add(
        AuditLog(
            event_type="DATACENTER_UPDATED",
            entity_type="datacenter",
            entity_id=str(dc.id),
            message=f"Updated data centre {dc.code}: {changes}",
            details_json=changes,
        )
    )
    db.commit()
    db.refresh(dc)

    item = DataCenterRead.model_validate(dc)
    item.available_compute_units = dc.total_compute_units
    return item
