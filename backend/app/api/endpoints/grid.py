from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.grid import GridHistoryResponse, GridStatusResponse
from app.services.grid_service import get_current_grid_status, get_grid_history

router = APIRouter(prefix="/grid", tags=["India Grid Telemetry"])


@router.get("/status", response_model=GridStatusResponse, summary="Current regional carbon intensity across India")
def read_grid_status(db: Session = Depends(get_db)) -> GridStatusResponse:
    return get_current_grid_status(db)


@router.get("/history", response_model=GridHistoryResponse, summary="Historical grid telemetry for a region")
def read_grid_history(
    grid_zone: str = Query(default="IN-SO", description="India regional grid zone (IN-WE, IN-SO, IN-NO, IN-EA, IN-NE)"),
    hours: int = Query(default=48, ge=6, le=168),
    db: Session = Depends(get_db),
) -> GridHistoryResponse:
    return get_grid_history(db, grid_zone=grid_zone, hours=hours)
