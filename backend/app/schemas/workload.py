from datetime import datetime
from typing import List, Optional

from pydantic import BaseModel, Field, field_validator, model_validator

from app.schemas.common import DataSourceMeta


class WorkloadCreate(BaseModel):
    name: str = Field(min_length=2, max_length=160)
    workload_type: str = Field(
        default="ai_training",
        pattern="^(ai_training|batch_etl|ci_cd_build|genomics_pipeline|video_transcode|risk_simulation)$",
    )
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    required_compute_units: int = Field(ge=4, le=512)
    ram_gb_required: int = Field(default=128, ge=1, le=65536)
    estimated_power_kw: float = Field(gt=1.0, le=2000.0)
    duration_hours: int = Field(ge=1, le=24)
    earliest_start: datetime
    deadline: datetime
    max_latency_ms: float = Field(default=60.0, ge=5.0, le=200.0)
    eligible_zones: List[str] = Field(default_factory=lambda: ["ALL"], min_length=1, max_length=5)
    preferred_datacenter_id: Optional[int] = None
    is_interruptible: bool = True
    auto_schedule: bool = True

    @field_validator("eligible_zones")
    @classmethod
    def validate_eligible_zones(cls, zones: List[str]) -> List[str]:
        allowed = {"ALL", "IN-SO", "IN-WE", "IN-NO", "IN-EA", "IN-NE"}
        normalized = list(dict.fromkeys(zone.strip().upper() for zone in zones))
        if not normalized or any(zone not in allowed for zone in normalized):
            raise ValueError("eligible_zones must contain ALL or valid India grid zones.")
        if "ALL" in normalized and len(normalized) > 1:
            raise ValueError("ALL cannot be combined with individual grid zones.")
        return normalized

    @model_validator(mode="after")
    def validate_time_window(self) -> "WorkloadCreate":
        if self.earliest_start.tzinfo is None or self.deadline.tzinfo is None:
            raise ValueError("earliest_start and deadline must include a timezone.")
        if self.deadline <= self.earliest_start:
            raise ValueError("deadline must be strictly after earliest_start.")
        span_hours = (self.deadline - self.earliest_start).total_seconds() / 3600.0
        if span_hours < self.duration_hours:
            raise ValueError(
                f"Execution window ({span_hours:.1f}h) is shorter than duration_hours ({self.duration_hours}h)."
            )
        return self


class ScheduleRecommendationRead(BaseModel):
    id: int
    workload_id: int
    datacenter_id: int
    datacenter_code: Optional[str] = None
    datacenter_name: Optional[str] = None
    datacenter_city: Optional[str] = None
    grid_zone: Optional[str] = None
    recommended_start: datetime
    recommended_end: datetime
    predicted_avg_carbon_gco2_kwh: float
    expected_emissions_kg: float
    baseline_emissions_kg: float
    carbon_savings_kg: float
    savings_pct: float
    capacity_headroom_units: int
    latency_ms: float
    score: float
    is_selected: bool
    rationale: str
    forecast_source: str
    forecast_timestamp: datetime

    model_config = {"from_attributes": True}


class WorkloadRead(BaseModel):
    id: int
    name: str
    workload_type: str
    priority: str
    required_compute_units: int
    ram_gb_required: int
    estimated_power_kw: float
    duration_hours: int
    earliest_start: datetime
    deadline: datetime
    max_latency_ms: float
    eligible_zones: List[str]
    preferred_datacenter_id: Optional[int]
    assigned_datacenter_id: Optional[int]
    assigned_datacenter_code: Optional[str] = None
    assigned_datacenter_city: Optional[str] = None
    assigned_grid_zone: Optional[str] = None
    scheduled_start: Optional[datetime]
    scheduled_end: Optional[datetime]
    status: str
    baseline_emissions_kg: float
    optimized_emissions_kg: float
    carbon_savings_kg: float
    savings_pct: float
    is_interruptible: bool
    created_at: datetime
    updated_at: datetime
    recommendations: List[ScheduleRecommendationRead] = []

    model_config = {"from_attributes": True}


class WorkloadOptimizeRequest(BaseModel):
    datacenter_id: Optional[int] = None
    recommendation_id: Optional[int] = None


class WorkloadListResponse(BaseModel):
    items: List[WorkloadRead]
    total: int
    source_meta: DataSourceMeta
