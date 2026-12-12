from fastapi import APIRouter, Depends, Query
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.schemas.prediction import (
    ModelPerformanceResponse,
    RegionForecastDetail,
    RegionPredictionSummary,
)
from app.services.prediction_service import (
    get_model_performance,
    get_region_forecast_detail,
    get_region_prediction_summary,
    trigger_model_training,
)

router = APIRouter(prefix="/predictions", tags=["AI Carbon Intensity Predictions"])


# Declared before /{region} so "model-performance" is never captured as a region code
@router.get(
    "/model-performance",
    response_model=ModelPerformanceResponse,
    summary="Evaluate trained ML carbon prediction models vs baselines",
)
def read_model_performance(db: Session = Depends(get_db)) -> ModelPerformanceResponse:
    return get_model_performance(db)


@router.post(
    "/train",
    response_model=ModelPerformanceResponse,
    summary="Train XGBoost & baseline models on real PostgreSQL historical data",
)
def run_model_training(db: Session = Depends(get_db)) -> ModelPerformanceResponse:
    return trigger_model_training(db)


@router.get(
    "/{region}/forecast",
    response_model=RegionForecastDetail,
    summary="Hourly carbon intensity forecast (6h, 12h, or 24h) with actual vs predicted series",
)
def read_region_forecast_detail(
    region: str,
    horizon: int = Query(default=24, description="Forecast horizon in hours: 6, 12, or 24"),
    window_hours: int = Query(default=4, ge=1, le=12, description="Clean execution window duration (hours)"),
    db: Session = Depends(get_db),
) -> RegionForecastDetail:
    return get_region_forecast_detail(db=db, region=region, horizon=horizon, window_hours=window_hours)


@router.get(
    "/{region}",
    response_model=RegionPredictionSummary,
    summary="Next-hour carbon intensity prediction and cleanest window summary for a region",
)
def read_region_prediction(
    region: str,
    horizon: int = Query(default=24, description="Forecast horizon in hours: 6, 12, or 24"),
    db: Session = Depends(get_db),
) -> RegionPredictionSummary:
    return get_region_prediction_summary(db=db, region=region, horizon=horizon)
