from datetime import datetime
from typing import List

from pydantic import BaseModel

from app.schemas.common import DataSourceMeta


class GridTelemetryPoint(BaseModel):
    id: int
    grid_zone: str
    recorded_at: datetime
    carbon_intensity_gco2_kwh: float
    renewable_pct: float
    solar_mw: float
    wind_mw: float
    hydro_mw: float
    thermal_mw: float
    nuclear_mw: float
    demand_mw: float
    temperature_c: float
    is_fallback: bool
    source_name: str
    source_timestamp: datetime

    model_config = {"from_attributes": True}


class RegionSnapshot(BaseModel):
    grid_zone: str
    region_name: str
    carbon_intensity_gco2_kwh: float
    renewable_pct: float
    solar_mw: float
    wind_mw: float
    hydro_mw: float
    thermal_mw: float
    nuclear_mw: float
    demand_mw: float
    temperature_c: float
    recorded_at: datetime
    status_band: str
    is_fallback: bool
    source_name: str
    source_timestamp: datetime


class GridStatusResponse(BaseModel):
    regions: List[RegionSnapshot]
    source_meta: DataSourceMeta


class GridHistoryResponse(BaseModel):
    grid_zone: str
    points: List[GridTelemetryPoint]
    source_meta: DataSourceMeta
