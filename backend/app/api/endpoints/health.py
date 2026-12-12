from datetime import datetime, timezone

from fastapi import APIRouter, Depends
from sqlalchemy import text
from sqlalchemy.orm import Session

from app.api.deps import get_db
from app.core.config import get_settings
from app.ml.forecaster import forecaster
from app.schemas.common import HealthResponse

router = APIRouter(tags=["Health"])


@router.get("/health", response_model=HealthResponse, summary="Platform health check")
def health_check(db: Session = Depends(get_db)) -> HealthResponse:
    settings = get_settings()
    db_ok = False
    try:
        db.execute(text("SELECT 1"))
        db_ok = True
    except Exception:
        db_ok = False
    ml_ok = False
    try:
        forecaster.get_metadata()
        ml_ok = True
    except Exception:
        ml_ok = False

    grid_mode = (
        "live_electricity_maps"
        if settings.ELECTRICITY_MAPS_API_KEY
        else "fallback_cea_posoco_dataset"
    )
    return HealthResponse(
        status="ok" if db_ok and ml_ok else "degraded",
        app_name=settings.APP_NAME,
        version=settings.APP_VERSION,
        environment=settings.APP_ENV,
        database_connected=db_ok,
        ml_model_ready=ml_ok,
        grid_api_mode=grid_mode,
        timestamp=datetime.now(timezone.utc),
    )
