from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel


class DataSourceRead(BaseModel):
    id: int
    name: str
    endpoint: str
    status: str
    last_successful_sync: Optional[datetime] = None
    last_error: Optional[str] = None
    attribution: str
    update_frequency: str

    model_config = {"from_attributes": True}


class ElectricityDataRead(BaseModel):
    id: int
    region: str
    timestamp: datetime
    demand_mw: Optional[float] = None
    generation_mw: Optional[float] = None
    renewable_generation_mw: Optional[float] = None
    carbon_intensity: Optional[float] = None
    source: str
    is_estimated: bool
    data_type: str
    granularity: str

    model_config = {"from_attributes": True}


class EnergyMixRead(BaseModel):
    id: int
    region: str
    timestamp: datetime
    coal_mw: Optional[float] = None
    gas_mw: Optional[float] = None
    hydro_mw: Optional[float] = None
    solar_mw: Optional[float] = None
    wind_mw: Optional[float] = None
    nuclear_mw: Optional[float] = None
    other_mw: Optional[float] = None
    source: str
    is_estimated: bool

    model_config = {"from_attributes": True}


class ElectricityIngestionResponse(BaseModel):
    mode: str  # live | stale_cache | demo
    is_stale: bool
    stale_reason: Optional[str] = None
    last_updated: Optional[datetime] = None
    last_updated_ist: Optional[str] = None
    records: List[ElectricityDataRead]
    energy_mix: List[EnergyMixRead]
    sources: List[DataSourceRead]


class IngestionSyncResponse(BaseModel):
    synced_at: str
    synced_at_ist: Optional[str] = None
    sources: Dict[str, Any]
    total_electricity_records: int
    total_energy_mix_records: int
