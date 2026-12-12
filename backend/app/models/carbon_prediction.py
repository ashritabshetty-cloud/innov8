from datetime import datetime, timezone

from sqlalchemy import CheckConstraint, DateTime, Float, Integer, String, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.database.base import Base


class CarbonPrediction(Base):
    __tablename__ = "carbon_predictions"
    __table_args__ = (
        UniqueConstraint("grid_zone", "predicted_at", "model_name", "source_timestamp", name="uq_carbon_prediction_run_point"),
        CheckConstraint("predicted_carbon_gco2_kwh >= 0", name="ck_carbon_prediction_nonnegative"),
        CheckConstraint("confidence_low >= 0 AND confidence_high >= confidence_low", name="ck_carbon_prediction_confidence"),
        CheckConstraint("renewable_pct IS NULL OR (renewable_pct >= 0 AND renewable_pct <= 100)", name="ck_carbon_prediction_renewable_pct"),
    )

    id: Mapped[int] = mapped_column(Integer, primary_key=True)
    grid_zone: Mapped[str] = mapped_column(String(16), nullable=False, index=True)
    predicted_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, index=True)
    predicted_carbon_gco2_kwh: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_low: Mapped[float] = mapped_column(Float, nullable=False)
    confidence_high: Mapped[float] = mapped_column(Float, nullable=False)
    renewable_pct: Mapped[float | None] = mapped_column(Float, nullable=True)
    model_name: Mapped[str] = mapped_column(String(128), nullable=False)
    source_name: Mapped[str] = mapped_column(String(256), nullable=False)
    source_timestamp: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False)
    created_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), nullable=False, default=lambda: datetime.now(timezone.utc))
