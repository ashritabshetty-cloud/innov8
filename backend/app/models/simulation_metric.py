from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Float, ForeignKey, Integer, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class SimulationMetric(Base):
    __tablename__ = "simulation_metrics"
    __table_args__ = (
        UniqueConstraint("simulation_run_id", "hour_offset", name="uq_simulation_metric_run_hour"),
        CheckConstraint("hour_offset >= 0", name="ck_sim_metric_hour_nonnegative"),
        CheckConstraint("baseline_energy_kwh >= 0 AND optimized_energy_kwh >= 0", name="ck_sim_metric_energy_nonnegative"),
        CheckConstraint("baseline_emissions_kg >= 0 AND optimized_emissions_kg >= 0", name="ck_sim_metric_emissions_nonnegative"),
        CheckConstraint("active_workloads >= 0", name="ck_sim_metric_workloads_nonnegative"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    simulation_run_id: Mapped[int] = mapped_column(ForeignKey("simulation_runs.id", ondelete="CASCADE"), nullable=False, index=True)
    data_center_id: Mapped[int | None] = mapped_column(ForeignKey("data_centres.id", ondelete="SET NULL"), nullable=True, index=True)
    hour_offset: Mapped[int] = mapped_column(Integer, nullable=False)
    frame_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    baseline_energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    optimized_energy_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    baseline_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    optimized_emissions_kg: Mapped[float] = mapped_column(Float, nullable=False)
    active_workloads: Mapped[int] = mapped_column(Integer, nullable=False)
    average_carbon_intensity_gco2_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))

    simulation_run = relationship("SimulationRun", back_populates="metrics")
    datacenter = relationship("DataCenter", back_populates="simulation_metrics")
