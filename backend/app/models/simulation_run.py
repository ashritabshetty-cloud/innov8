from datetime import datetime, timezone
from typing import Any, Dict, List

from sqlalchemy import JSON, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class SimulationRun(Base):
    __tablename__ = "simulation_runs"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    scenario_type: Mapped[str] = mapped_column(String(64), nullable=False, default="mixed_batch")
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False, default=48)
    workload_count: Mapped[int] = mapped_column(Integer, nullable=False)
    grid_zone_filter: Mapped[str] = mapped_column(String(32), nullable=False, default="ALL")
    baseline_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    optimized_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    carbon_savings_kg: Mapped[float] = mapped_column(Float, nullable=False)
    savings_pct: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_sla_met_pct: Mapped[float] = mapped_column(Float, nullable=False)
    optimized_sla_met_pct: Mapped[float] = mapped_column(Float, nullable=False)
    avg_wait_hours: Mapped[float] = mapped_column(Float, nullable=False)
    peak_power_kw: Mapped[float] = mapped_column(Float, nullable=False)
    summary_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    config_json: Mapped[Dict[str, Any]] = mapped_column(JSON, nullable=False, default=dict)
    timeline_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    datacenter_utilization_json: Mapped[List[Dict[str, Any]]] = mapped_column(
        JSON, nullable=False, default=list
    )
    data_source: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    metrics = relationship("SimulationMetric", back_populates="simulation_run", cascade="all, delete-orphan")
