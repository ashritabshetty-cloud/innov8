from datetime import datetime, timezone
from typing import Optional

from sqlalchemy import (
    Boolean,
    DateTime,
    Float,
    Index,
    Integer,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class ElectricityData(Base):
    """Normalized electricity demand, generation, and carbon intensity telemetry."""

    __tablename__ = "electricity_data"
    __table_args__ = (
        UniqueConstraint(
            "region",
            "timestamp",
            "source",
            "data_type",
            name="uq_electricity_region_ts_source_type",
        ),
        Index("ix_electricity_region_timestamp", "region", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    region: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    demand_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    generation_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    renewable_generation_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    carbon_intensity: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(128), nullable=False, index=True)
    is_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    data_type: Mapped[str] = mapped_column(
        String(32), nullable=False, default="actual"
    )  # actual | estimated | forecast
    granularity: Mapped[str] = mapped_column(
        String(32), nullable=False, default="hourly"
    )  # hourly | daily | monthly
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class EnergyMix(Base):
    """Fuel-wise electricity generation mix in MW per region and timestamp."""

    __tablename__ = "energy_mix"
    __table_args__ = (
        UniqueConstraint(
            "region",
            "timestamp",
            "source",
            name="uq_energy_mix_region_ts_source",
        ),
        Index("ix_energy_mix_region_timestamp", "region", "timestamp"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    region: Mapped[str] = mapped_column(String(64), nullable=False, index=True)
    timestamp: Mapped[datetime] = mapped_column(
        DateTime(timezone=True), nullable=False, index=True
    )
    coal_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    gas_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    hydro_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    solar_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    wind_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    nuclear_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    other_mw: Mapped[Optional[float]] = mapped_column(Float, nullable=True)
    source: Mapped[str] = mapped_column(String(128), nullable=False, default="unknown")
    is_estimated: Mapped[bool] = mapped_column(Boolean, nullable=False, default=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )


class DataSource(Base):
    """Registry tracking status, attribution, and sync health of external electricity APIs."""

    __tablename__ = "data_sources"

    id: Mapped[int] = mapped_column(Integer, primary_key=True, index=True)
    name: Mapped[str] = mapped_column(String(128), nullable=False, unique=True, index=True)
    endpoint: Mapped[str] = mapped_column(String(512), nullable=False)
    status: Mapped[str] = mapped_column(
        String(32), nullable=False, default="unconfigured"
    )  # active | degraded | unconfigured | error
    last_successful_sync: Mapped[Optional[datetime]] = mapped_column(
        DateTime(timezone=True), nullable=True
    )
    last_error: Mapped[Optional[str]] = mapped_column(Text, nullable=True)
    attribution: Mapped[str] = mapped_column(String(256), nullable=False)
    update_frequency: Mapped[str] = mapped_column(String(64), nullable=False)
    created_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
    )
    updated_at: Mapped[datetime] = mapped_column(
        DateTime(timezone=True),
        nullable=False,
        default=lambda: datetime.now(timezone.utc),
        onupdate=lambda: datetime.now(timezone.utc),
    )
