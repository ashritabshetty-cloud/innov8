from __future__ import annotations

from datetime import datetime
from typing import Any, Dict, List, Optional

from pydantic import BaseModel, Field


class SchedulerWorkloadInput(BaseModel):
    workload_name: str = Field(min_length=2, max_length=160)
    cpu_cores: int = Field(ge=1, le=4096)
    ram_gb: int = Field(ge=1, le=32768)
    estimated_duration_hours: int = Field(ge=1, le=24)
    estimated_energy_kwh: float = Field(gt=0.1, le=50000.0)
    deadline: datetime
    priority: str = Field(default="medium", pattern="^(low|medium|high)$")
    is_flexible: bool = True
    earliest_execution_time: datetime
    allowed_locations: List[str] = Field(default_factory=lambda: ["ALL"])
    original_location: Optional[str] = Field(
        default=None,
        description="Optional baseline DC code (e.g. DEL-NO-06) or grid zone for original execution plan",
    )
    save_workload: bool = Field(
        default=True,
        description="When true and feasible, persist scheduled workload into PostgreSQL workloads table",
    )


class ExecutionPlanSummary(BaseModel):
    location_code: str
    location_name: str
    city: str
    grid_zone: str
    start_time: datetime
    end_time: datetime
    avg_carbon_intensity_gco2_kwh: float
    energy_kwh: float
    estimated_emissions_kg: float
    cpu_utilization_after_pct: float
    ram_utilization_after_pct: float
    power_utilization_after_pct: float
    renewable_share_pct: float
    meets_deadline: bool
    is_feasible: bool
    notes: Optional[str] = None


class AlternativeScheduleOption(BaseModel):
    rank: int
    location_code: str
    location_name: str
    city: str
    grid_zone: str
    start_time: datetime
    end_time: datetime
    avg_carbon_intensity_gco2_kwh: float
    estimated_emissions_kg: float
    carbon_savings_kg: float
    savings_pct: float
    cpu_utilization_after_pct: float
    ram_utilization_after_pct: float
    power_utilization_after_pct: float
    objective_score: float
    reason: str


class SchedulerOptimizeResponse(BaseModel):
    history_id: Optional[int] = None
    workload_id: Optional[int] = None
    workload_name: str
    feasible: bool
    deadline_status: str  # met | infeasible | deadline_window_too_short
    is_flexible: bool
    priority: str
    selected_location: Optional[str] = None
    selected_grid_zone: Optional[str] = None
    selected_time_window_start: Optional[datetime] = None
    selected_time_window_end: Optional[datetime] = None
    expected_carbon_emissions_kg: Optional[float] = None
    baseline_carbon_emissions_kg: Optional[float] = None
    carbon_savings_kg: float = 0.0
    savings_pct: float = 0.0
    baseline_valid: bool = False
    reason: str
    infeasibility_reasons: List[str] = []
    original_plan: Optional[ExecutionPlanSummary] = None
    optimized_plan: Optional[ExecutionPlanSummary] = None
    alternative_options: List[AlternativeScheduleOption] = []
    data_source: str
    forecast_status: str


class BatchSimulateRequest(BaseModel):
    name: str = Field(default="Multi-Objective Batch Schedule Simulation", min_length=3, max_length=160)
    workloads: Optional[List[SchedulerWorkloadInput]] = None
    use_persisted_workloads: bool = False
    workload_count: int = Field(default=8, ge=2, le=30)


class BatchWorkloadResult(BaseModel):
    workload_name: str
    feasible: bool
    deadline_status: str
    original_location: Optional[str] = None
    original_start: Optional[datetime] = None
    baseline_emissions_kg: Optional[float] = None
    selected_location: Optional[str] = None
    selected_grid_zone: Optional[str] = None
    selected_start: Optional[datetime] = None
    selected_end: Optional[datetime] = None
    optimized_emissions_kg: Optional[float] = None
    carbon_savings_kg: float = 0.0
    savings_pct: float = 0.0
    baseline_valid: bool = False
    reason: str


class BatchSimulateResponse(BaseModel):
    history_id: Optional[int] = None
    name: str
    total_workloads: int
    feasible_workloads: int
    infeasible_workloads: int
    deadline_compliance_pct: float
    total_baseline_emissions_kg: float
    total_optimized_emissions_kg: float
    total_carbon_savings_kg: float
    savings_pct: float
    baseline_valid: bool
    data_source: str
    results: List[BatchWorkloadResult]
    datacenter_load_summary: List[Dict[str, Any]]


class SchedulerRecommendationItem(BaseModel):
    datacenter_code: str
    datacenter_name: str
    city: str
    grid_zone: str
    available_cpu_cores: int
    available_ram_gb: int
    available_power_kw: float
    current_utilization_pct: float
    predicted_carbon_intensity: float
    renewable_share_pct: float
    recommended_window_start: datetime
    recommended_window_end: datetime
    ist_window_label: str
    forecast_status: str
    data_source: str


class SchedulerHistoryRead(BaseModel):
    id: int
    run_type: str
    workload_name: str
    feasible: bool
    deadline_status: str
    selected_location: Optional[str] = None
    selected_grid_zone: Optional[str] = None
    selected_window_start: Optional[datetime] = None
    selected_window_end: Optional[datetime] = None
    expected_emissions_kg: Optional[float] = None
    baseline_emissions_kg: Optional[float] = None
    carbon_savings_kg: float
    savings_pct: float
    baseline_valid: bool
    recommendation_reason: str
    original_plan_json: Optional[Dict[str, Any]] = None
    optimized_plan_json: Optional[Dict[str, Any]] = None
    alternatives_json: List[Dict[str, Any]] = []
    data_source: str
    created_at: datetime

    model_config = {"from_attributes": True}
