from datetime import datetime, timezone
from typing import Any, Dict, List, Optional

from sqlalchemy import JSON, Boolean, DateTime, Float, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class SchedulerHistory(Base):
    """Persisted record of every intelligent workload optimization or batch simulation."""

    __tablename__ = "scheduler_history"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    run_type: Mapped[str] = mapped_column(String(32), nullable=False, default="optimize", index=True)
    workload_name: Mapped[str] = mapped_column(String(160), nullable=False)
    feasible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    deadline_status: Mapped[str] = mapped_column(String(48), nullable=False, default="met")
    selected_location: Mapped[Optional[str]] = mapped_column(String(64), nullable=True)
    selected_grid_zone: Mapped[Optional[str]] = mapped_column(String(16), nullable=True)
    selected_window_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    selected_window_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    expected_emissions_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    baseline_emissions_kg: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    carbon_savings_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    savings_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    baseline_valid: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    recommendation_reason: Mapped[str] = mapped_column(Text, nullable=False)
    original_plan_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    optimized_plan_json: Mapped[Optional[Dict[str, Any]]] = mapped_column(JSON, nullable=True)
    alternatives_json: Mapped[List[Dict[str, Any]]] = mapped_column(JSON, nullable=False, default=list)
    data_source: Mapped[str] = mapped_column(String(256), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        index=True,
    )
