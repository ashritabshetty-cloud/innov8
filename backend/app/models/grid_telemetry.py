from datetime import datetime, timezone

from sqlalchemy import Boolean, DateTime, Float, Index, Integer, String
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class GridTelemetry(Base):
    __tablename__ = "grid_telemetry"
    __table_args__ = (
        Index("ix_grid_zone_recorded_at", "grid_zone", "recorded_at"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    grid_zone: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    recorded_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    carbon_intensity_gco2_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    renewable_pct: Mapped[float] = mapped_column(Float, nullable=False)
    solar_mw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    wind_mw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    hydro_mw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    thermal_mw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    nuclear_mw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    demand_mw: Mapped[float] = mapped_column(Float, nullable=False, default=0.0)
    temperature_c: Mapped[float] = mapped_column(Float, nullable=False, default=28.0)
    is_fallback: Mapped[bool] = mapped_column(Boolean, nullable=False, default=True)
    source_name: Mapped[str] = mapped_column(String(256), nullable=False)
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc)
    )
