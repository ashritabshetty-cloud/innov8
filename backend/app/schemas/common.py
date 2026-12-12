from datetime import datetime
from typing import Any, Dict, Optional

from pydantic import BaseModel


class DataSourceMeta(BaseModel):
    is_fallback: bool
    source_name: str
    source_timestamp: datetime
    note: Optional[str] = None


class HealthResponse(BaseModel):
    status: str
    app_name: str
    version: str
    environment: str
    database_connected: bool
    ml_model_ready: bool
    grid_api_mode: str
    timestamp: datetime


class AuditLogRead(BaseModel):
    id: int
    event_type: str
    entity_type: str
    entity_id: Optional[str] = None
    message: str
    details_json: Dict[str, Any]
    created_at: datetime

    model_config = {"from_attributes": True}
