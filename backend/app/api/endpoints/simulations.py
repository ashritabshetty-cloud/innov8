from typing import List

from fastapi import APIRouter, Depends, Query, status
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.simulation import SimulationCreateRequest, SimulationRunRead
from app.services.simulation_service import create_and_run_simulation, create_demo_comparison, list_simulation_runs

router = APIRouter(prefix="/simulations", tags=["SimPy Cluster Simulation"])


@router.post(
    "/demo",
    response_model=List[SimulationRunRead],
    status_code=status.HTTP_201_CREATED,
    summary="Run the reproducible three-scenario presentation demo",
)
def run_demo_comparison(db: Session = Depends(get_db)) -> List[SimulationRunRead]:
    return create_demo_comparison(db)


@router.get("", response_model=List[SimulationRunRead], summary="List saved SimPy simulation runs")
def read_simulations(
    limit: int = Query(default=20, ge=1, le=100),
    db: Session = Depends(get_db),
) -> List[SimulationRunRead]:
    return list_simulation_runs(db, limit=limit)


@router.post(
    "",
    response_model=SimulationRunRead,
    status_code=status.HTTP_201_CREATED,
    summary="Execute a comparative SimPy baseline vs GreenSched simulation",
)
def run_simulation(
    payload: SimulationCreateRequest,
    db: Session = Depends(get_db),
) -> SimulationRunRead:
    return create_and_run_simulation(db, payload)
