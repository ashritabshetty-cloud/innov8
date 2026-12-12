from typing import List

from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.intelligent_scheduler import (
    BatchSimulateRequest,
    BatchSimulateResponse,
    SchedulerHistoryRead,
    SchedulerOptimizeResponse,
    SchedulerRecommendationItem,
    SchedulerWorkloadInput,
)
from app.services.workload_scheduler import (
    get_scheduler_history,
    get_scheduler_recommendations,
    optimize_and_persist_workload,
    simulate_batch_schedule,
)

router = APIRouter(prefix="/scheduler", tags=["Intelligent Carbon-Aware Scheduler"])


@router.post(
    "/optimize",
    response_model=SchedulerOptimizeResponse,
    summary="Optimize a workload's execution time and Indian data centre location",
)
def optimize_workload(
    payload: SchedulerWorkloadInput,
    db: Session = Depends(get_db),
) -> SchedulerOptimizeResponse:
    return optimize_and_persist_workload(db, payload)


@router.post(
    "/simulate",
    response_model=BatchSimulateResponse,
    summary="Simulate multi-objective scheduling across a batch of workloads",
)
def simulate_schedule(
    payload: BatchSimulateRequest,
    db: Session = Depends(get_db),
) -> BatchSimulateResponse:
    return simulate_batch_schedule(db, payload)


@router.get(
    "/recommendations",
    response_model=List[SchedulerRecommendationItem],
    summary="Get cleanest upcoming execution windows & available capacity per Indian DC",
)
def list_recommendations(
    db: Session = Depends(get_db),
) -> List[SchedulerRecommendationItem]:
    return get_scheduler_recommendations(db)


@router.get(
    "/history",
    response_model=List[SchedulerHistoryRead],
    summary="Fetch persisted workload optimization & batch simulation history",
)
def list_history(
    limit: int = Query(default=30, ge=1, le=200),
    db: Session = Depends(get_db),
) -> List[SchedulerHistoryRead]:
    return get_scheduler_history(db, limit=limit)
