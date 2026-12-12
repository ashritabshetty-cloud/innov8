from datetime import datetime, timezone
from typing import List, Optional

from sqlalchemy import JSON, Boolean, CheckConstraint, DateTime, Float, ForeignKey, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class Workload(Base):
    __tablename__ = "workloads"
    __table_args__ = (
        CheckConstraint("required_compute_units > 0", name="ck_workloads_compute_positive"),
        CheckConstraint("estimated_power_kw > 0", name="ck_workloads_power_positive"),
        CheckConstraint("duration_hours > 0", name="ck_workloads_duration_positive"),
        CheckConstraint("deadline > earliest_start", name="ck_workloads_deadline_after_start"),
        CheckConstraint("status IN ('pending','scheduled','running','completed','cancelled')", name="ck_workloads_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    user_id: Mapped[Optional[int]] = mapped_column(Integer, ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    name: Mapped[str] = mapped_column(String(160), nullable=False)
    workload_type: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    priority: Mapped[str] = mapped_column(String(32), nullable=False, default="medium")
    required_compute_units: Mapped[int] = mapped_column(Integer, nullable=False)
    cpu_cores_required: Mapped[int] = mapped_column(Integer, nullable=False, default=32)
    ram_gb_required: Mapped[int] = mapped_column(Integer, nullable=False, default=128)
    estimated_power_kw: Mapped[float] = mapped_column(Float, nullable=False)
    estimated_energy_kwh: Mapped[float] = mapped_column(Float, nullable=False, default=100.0)
    duration_hours: Mapped[int] = mapped_column(Integer, nullable=False)
    earliest_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    deadline: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    max_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=60.0)
    eligible_zones: Mapped[List[str]] = mapped_column(JSON, nullable=False, default=lambda: ["ALL"])
    preferred_datacenter_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("data_centres.id", ondelete="SET NULL"), nullable=True
    )
    assigned_datacenter_id: Mapped[Optional[int]] = mapped_column(
        Integer, ForeignKey("data_centres.id", ondelete="SET NULL"), nullable=True, index=True
    )
    scheduled_start: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_end: Mapped[Optional[datetime]] = mapped_column(DateTime(timezone=True), nullable=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False, default="pending", index=True)
    baseline_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    optimized_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    carbon_savings_kg: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    savings_pct: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    is_interruptible: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )

    preferred_datacenter = relationship("DataCenter", foreign_keys=[preferred_datacenter_id])
    assigned_datacenter = relationship("DataCenter", foreign_keys=[assigned_datacenter_id])
    recommendations = relationship(
        "ScheduleRecommendation", back_populates="workload", cascade="all, delete-orphan"
    )
    scheduling_results = relationship("SchedulingResult", back_populates="workload", cascade="all, delete-orphan")
    user = relationship("User", back_populates="workloads")
