from typing import List

from pydantic import BaseModel

from app.schemas.common import DataSourceMeta


class ZoneDistributionItem(BaseModel):
    grid_zone: str
    workload_count: int
    optimized_emissions_kg: float
    carbon_savings_kg: float
    avg_carbon_intensity: float


class AnalyticsOverview(BaseModel):
    total_datacenters: int
    active_datacenters: int
    total_compute_units: int
    allocated_compute_units: int
    fleet_utilization_pct: float
    total_workloads: int
    scheduled_workloads: int
    completed_workloads: int
    total_baseline_emissions_kg: float
    total_optimized_emissions_kg: float
    total_carbon_savings_kg: float
    average_savings_pct: float
    cleanest_zone_now: str
    cleanest_zone_carbon: float
    highest_carbon_zone_now: str
    highest_carbon_zone_carbon: float
    zone_breakdown: List[ZoneDistributionItem]
    source_meta: DataSourceMeta
