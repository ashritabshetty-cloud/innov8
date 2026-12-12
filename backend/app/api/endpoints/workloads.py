from typing import Optional

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.workload import (
    WorkloadCreate,
    WorkloadListResponse,
    WorkloadOptimizeRequest,
    WorkloadRead,
)
from app.services.workload_service import (
    apply_workload_recommendation,
    create_and_schedule_workload,
    delete_workload,
    list_workloads,
    replace_workload,
    update_workload_status,
)

router = APIRouter(prefix="/workloads", tags=["Workload Scheduling"])


@router.get("", response_model=WorkloadListResponse, summary="List persisted workloads and recommendations")
def read_workloads(
    status_filter: Optional[str] = Query(default=None, alias="status"),
    zone_filter: Optional[str] = Query(default=None, alias="grid_zone"),
    db: Session = Depends(get_db),
) -> WorkloadListResponse:
    return list_workloads(db, status_filter=status_filter, zone_filter=zone_filter)


@router.post(
    "",
    response_model=WorkloadRead,
    status_code=status.HTTP_201_CREATED,
    summary="Submit workload and compute carbon-aware schedule",
)
def submit_workload(
    payload: WorkloadCreate,
    db: Session = Depends(get_db),
) -> WorkloadRead:
    return create_and_schedule_workload(db, payload)


@router.put("/{workload_id}", response_model=WorkloadRead, summary="Edit workload and replace its schedule")
def put_workload(
    workload_id: int,
    payload: WorkloadCreate,
    db: Session = Depends(get_db),
) -> WorkloadRead:
    return replace_workload(db, workload_id, payload)


@router.post(
    "/{workload_id}/optimize",
    response_model=WorkloadRead,
    summary="Apply or switch to a recommended carbon-aware slot",
)
def optimize_workload(
    workload_id: int,
    payload: WorkloadOptimizeRequest,
    db: Session = Depends(get_db),
) -> WorkloadRead:
    return apply_workload_recommendation(
        db=db,
        workload_id=workload_id,
        recommendation_id=payload.recommendation_id,
        datacenter_id=payload.datacenter_id,
    )


@router.patch(
    "/{workload_id}/status",
    response_model=WorkloadRead,
    summary="Transition workload execution status",
)
def patch_workload_status(
    workload_id: int,
    new_status: str = Query(..., description="pending | scheduled | running | completed | cancelled"),
    db: Session = Depends(get_db),
) -> WorkloadRead:
    return update_workload_status(db, workload_id=workload_id, new_status=new_status)


@router.delete(
    "/{workload_id}",
    status_code=status.HTTP_204_NO_CONTENT,
    summary="Delete a workload from PostgreSQL",
)
def remove_workload(
    workload_id: int,
    db: Session = Depends(get_db),
) -> None:
    delete_workload(db, workload_id=workload_id)
