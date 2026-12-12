from datetime import datetime
from typing import Any, Dict, List

from pydantic import BaseModel, Field


class SimulationCreateRequest(BaseModel):
    name: str = Field(default="India Carbon-Aware Cluster Simulation", min_length=3, max_length=160)
    scenario_type: str = Field(
        default="mixed_batch",
        pattern="^(mixed_batch|ai_training_surge|solar_shift_stress|persisted_queue)$",
    )
    duration_hours: int = Field(default=48, ge=12, le=72)
    workload_count: int = Field(default=24, ge=4, le=100)
    grid_zone_filter: str = Field(default="ALL")
    scheduler_mode: str = Field(default="carbon", pattern="^(traditional|carbon|multi_region)$")
    arrival_rate_per_hour: float = Field(default=1.0, ge=0.1, le=20)
    flexibility_pct: int = Field(default=60, ge=0, le=100)
    renewable_availability_pct: int = Field(default=55, ge=0, le=100)
    deadline_slack_hours: int = Field(default=12, ge=1, le=72)
    random_seed: int = Field(default=42, ge=0, le=1000000)


class SimulationRunRead(BaseModel):
    id: int
    name: str
    scenario_type: str
    duration_hours: int
    workload_count: int
    grid_zone_filter: str
    baseline_emissions_kg: float
    optimized_emissions_kg: float
    carbon_savings_kg: float
    savings_pct: float
    baseline_sla_met_pct: float
    optimized_sla_met_pct: float
    avg_wait_hours: float
    peak_power_kw: float
    summary_json: Dict[str, Any]
    config_json: Dict[str, Any]
    timeline_json: List[Dict[str, Any]]
    datacenter_utilization_json: List[Dict[str, Any]]
    data_source: str
    created_at: datetime

    model_config = {"from_attributes": True}
