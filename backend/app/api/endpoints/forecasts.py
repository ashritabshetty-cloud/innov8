from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.forecast import ForecastResponse
from app.services.grid_service import get_zone_forecast

router = APIRouter(prefix="/forecasts", tags=["ML Carbon Forecasting"])


@router.get("", response_model=ForecastResponse, summary="Predict hourly carbon intensity for an Indian grid zone")
def read_zone_forecast(
    grid_zone: str = Query(default="IN-SO", description="India regional grid zone"),
    horizon_hours: int = Query(default=48, ge=12, le=96),
    window_hours: int = Query(default=4, ge=1, le=12),
    db: Session = Depends(get_db),
) -> ForecastResponse:
    return get_zone_forecast(
        db=db,
        grid_zone=grid_zone,
        horizon_hours=horizon_hours,
        window_hours=window_hours,
    )
