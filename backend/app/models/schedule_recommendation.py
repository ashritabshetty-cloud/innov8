from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, ForeignKey, Integer, String, Text
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class ScheduleRecommendation(Base):
    __tablename__ = "schedule_recommendations"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    workload_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("workloads.id", ondelete="CASCADE"), nullable=False, index=True
    )
    datacenter_id: Mapped[int] = mapped_column(
        Integer, ForeignKey("data_centres.id", ondelete="CASCADE"), nullable=False, index=True
    )
    recommended_start: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    recommended_end: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    predicted_avg_carbon_gco2_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    expected_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    carbon_savings_kg: Mapped[float] = mapped_column(Float, nullable=False)
    savings_pct: Mapped[float] = mapped_column(Float, nullable=False)
    capacity_headroom_units: Mapped[int] = mapped_column(Integer, nullable=False)
    latency_ms: Mapped[float] = mapped_column(Float, nullable=False)
    score: Mapped[float] = mapped_column(Float, nullable=False)
    is_selected: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    rationale: Mapped[str] = mapped_column(Text, nullable=False)
    forecast_source: Mapped[str] = mapped_column(String(256), nullable=False)
    forecast_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    workload = relationship("Workload", back_populates="recommendations")
    datacenter = relationship("DataCenter", back_populates="recommendations")
