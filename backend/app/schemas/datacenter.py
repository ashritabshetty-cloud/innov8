from datetime import datetime
from typing import Optional

from pydantic import BaseModel, Field


class DataCenterRead(BaseModel):
    id: int
    code: str
    name: str
    city: str
    state: str
    grid_zone: str
    latitude: float
    longitude: float
    total_compute_units: int
    total_cpu_cores: int = 1024
    total_ram_gb: int = 4096
    max_power_kw: float
    pue: float
    base_latency_ms: float
    renewable_ppa_pct: float
    tier: str
    data_residency_zone: str
    is_active: bool
    created_at: datetime
    # Enriched live/fallback operational telemetry
    allocated_compute_units: int = 0
    available_compute_units: int = 0
    available_cpu_cores: int = 1024
    available_ram_gb: int = 4096
    utilization_pct: float = 0.0
    current_carbon_intensity_gco2_kwh: Optional[float] = None
    current_renewable_pct: Optional[float] = None

    model_config = {"from_attributes": True}


class DataCenterUpdate(BaseModel):
    is_active: Optional[bool] = None
    total_compute_units: Optional[int] = Field(default=None, ge=16, le=10000)
    renewable_ppa_pct: Optional[float] = Field(default=None, ge=0.0, le=100.0)
