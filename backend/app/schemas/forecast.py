from datetime import datetime
from typing import Any, Dict, List

from pydantic import BaseModel

from app.schemas.common import DataSourceMeta


class ForecastPoint(BaseModel):
    grid_zone: str
    forecast_at: datetime
    ist_label: str
    predicted_carbon_gco2_kwh: float
    confidence_low: float
    confidence_high: float
    estimated_renewable_pct: float
    solar_window_proxy: float
    model_name: str
    source_name: str
    source_timestamp: datetime


class CleanWindowSlot(BaseModel):
    grid_zone: str
    start_at: datetime
    end_at: datetime
    ist_range: str
    avg_carbon_gco2_kwh: float
    min_carbon_gco2_kwh: float
    avg_renewable_pct: float


class ForecastResponse(BaseModel):
    grid_zone: str
    horizon_hours: int
    points: List[ForecastPoint]
    cleanest_windows: List[CleanWindowSlot]
    model_metadata: Dict[str, Any]
    source_meta: DataSourceMeta
