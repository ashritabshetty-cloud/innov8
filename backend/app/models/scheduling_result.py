from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class SchedulingResult(Base):
    __tablename__ = "scheduling_results"
    __table_args__ = (
        CheckConstraint("baseline_emissions_kg >= 0 AND optimized_emissions_kg >= 0", name="ck_scheduling_result_emissions_nonnegative"),
        CheckConstraint("status IN ('scheduled','infeasible','reoptimized')", name="ck_scheduling_result_status"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    workload_id: Mapped[int | None] = mapped_column(ForeignKey("workloads.id", ondelete="SET NULL"), nullable=True, index=True)
    datacenter_id: Mapped[int | None] = mapped_column(ForeignKey("data_centres.id", ondelete="SET NULL"), nullable=True, index=True)
    user_id: Mapped[int | None] = mapped_column(ForeignKey("users.id", ondelete="SET NULL"), nullable=True, index=True)
    status: Mapped[str] = mapped_column(String(32), nullable=False)
    baseline_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    optimized_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    carbon_savings_kg: Mapped[float] = mapped_column(Float, nullable=False)
    savings_pct: Mapped[float] = mapped_column(Float, nullable=False)
    carbon_intensity_gco2_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    energy_kwh: Mapped[float | None] = mapped_column(Float, nullable=True)
    scheduled_start: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    scheduled_end: Mapped[datetime | None] = mapped_column(DateTime(timezone=True), nullable=True)
    deadline_met: Mapped[bool | None] = mapped_column(nullable=True)
    data_source: Mapped[str] = mapped_column(String(256), nullable=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False, default="")
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc), index=True)

    workload = relationship("Workload", back_populates="scheduling_results")
    datacenter = relationship("DataCenter", back_populates="scheduling_results")
