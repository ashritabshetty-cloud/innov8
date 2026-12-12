from datetime import datetime, timezone

from sqlalchemy import Boolean, CheckConstraint, DateTime, Float, Integer, String
from sqlalchemy.orm import Mapped, mapped_column, relationship

from app.database.base import Base


class DataCenter(Base):
    __tablename__ = "data_centres"
    __table_args__ = (
        CheckConstraint("total_compute_units > 0", name="ck_datacentres_compute_positive"),
        CheckConstraint("max_power_kw > 0", name="ck_datacentres_power_positive"),
        CheckConstraint("pue >= 1", name="ck_datacentres_pue_min"),
        CheckConstraint("renewable_ppa_pct >= 0 AND renewable_ppa_pct <= 100", name="ck_datacentres_renewable_pct"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    code: Mapped[str] = mapped_column(String(32), unique=True, nullable=False, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False)
    city: Mapped[str] = mapped_column(String(64), nullable=False)
    state: Mapped[str] = mapped_column(String(64), nullable=False)
    grid_zone: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    latitude: Mapped[float] = mapped_column(Float, nullable=False)
    longitude: Mapped[float] = mapped_column(Float, nullable=False)
    total_compute_units: Mapped[int] = mapped_column(Integer, nullable=False)
    total_cpu_cores: Mapped[int] = mapped_column(Integer, nullable=False, default=1024)
    total_ram_gb: Mapped[int] = mapped_column(Integer, nullable=False, default=4096)
    max_power_kw: Mapped[float] = mapped_column(Float, nullable=False)
    pue: Mapped[float] = mapped_column(Float, nullable=False, default=1.35)
    base_latency_ms: Mapped[float] = mapped_column(Float, nullable=False, default=18.0)
    renewable_ppa_pct: Mapped[float] = mapped_column(Float, nullable=False, default=20.0)
    tier: Mapped[str] = mapped_column(String(32), nullable=False, default="Tier-III")
    data_residency_zone: Mapped[str] = mapped_column(String(32), nullable=False, default="IN-MAIN")
    is_active: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )

    recommendations = relationship(
        "ScheduleRecommendation", back_populates="datacenter", cascade="all, delete-orphan"
    )
    scheduling_results = relationship("SchedulingResult", back_populates="datacenter")
    simulation_metrics = relationship("SimulationMetric", back_populates="datacenter")
