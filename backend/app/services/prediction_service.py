"""Service layer orchestrating PostgreSQL training, carbon prediction, and model diagnostics."""

from __future__ import annotations

from typing import Optional

from sqlalchemy.orm import Session

from app.core.exceptions import ResourceNotFoundError, SchedulingConstraintError
from app.ml.carbon_prediction import (
    SUPPORTED_HORIZONS,
    generate_region_forecast,
)
from app.ml.evaluate_model import load_evaluation_report
from app.ml.feature_engineering import (
    SUPPORTED_REGIONS,
    clean_and_preprocess_telemetry,
    engineer_prediction_features,
    load_real_historical_from_postgres,
)
from app.ml.train_model import (
    MIN_REQUIRED_FEATURE_ROWS,
    train_carbon_prediction_models,
)
from app.models.audit_log import AuditLog
from app.schemas.prediction import (
    ModelPerformanceResponse,
    RegionForecastDetail,
    RegionPredictionSummary,
)


def _validate_region_and_horizon(region: str, horizon: int) -> None:
    if region not in SUPPORTED_REGIONS:
        raise ResourceNotFoundError("IndianGridRegion", region)
    if horizon not in SUPPORTED_HORIZONS:
        raise SchedulingConstraintError(
            f"Unsupported forecast horizon {horizon}h. Choose 6, 12, or 24 hours.",
            details={"supported_horizons": list(SUPPORTED_HORIZONS)},
        )


def get_region_prediction_summary(
    db: Session,
    region: str,
    horizon: int = 24,
) -> RegionPredictionSummary:
    """Return immediate next-hour carbon intensity prediction and cleanest upcoming window."""
    _validate_region_and_horizon(region, horizon)
    payload = generate_region_forecast(
        db=db,
        region=region,
        horizon_hours=horizon,
        window_hours=min(4, horizon),
    )

    first = payload["predictions"][0]
    cleanest = payload["cleanest_windows"][0] if payload["cleanest_windows"] else None

    return RegionPredictionSummary(
        region=region,
        prediction_timestamp=first["prediction_timestamp"],
        predicted_carbon_intensity=first["predicted_carbon_intensity"],
        confidence_interval=first["confidence_interval"],
        forecast_horizon=horizon,
        model_version=payload["model_version"],
        data_source=payload["data_source"],
        forecast_status=payload["forecast_status"],
        training_status=payload["training_status"],
        model_trained=payload["model_trained"],
        cleanest_window=cleanest,
        upcoming_predictions=payload["predictions"],
    )


def get_region_forecast_detail(
    db: Session,
    region: str,
    horizon: int = 24,
    window_hours: int = 4,
) -> RegionForecastDetail:
    """Return actual recent PostgreSQL observations plus hourly predictions for 6h/12h/24h."""
    _validate_region_and_horizon(region, horizon)
    payload = generate_region_forecast(
        db=db,
        region=region,
        horizon_hours=horizon,
        window_hours=window_hours,
    )
    return RegionForecastDetail(**payload)


def get_model_performance(db: Session, refresh_if_missing: bool = True) -> ModelPerformanceResponse:
    """Return persisted ML model evaluation metrics, or evaluate current PostgreSQL readiness."""
    report = load_evaluation_report()

    # Check live PostgreSQL counts so dashboard always reflects current real DB state
    raw_df, raw_meta = load_real_historical_from_postgres(db)
    available_real_rows = int(raw_meta.get("raw_rows", 0))

    if report is None and refresh_if_missing:
        report = train_carbon_prediction_models(db)
    elif report is not None and not report.get("model_trained") and available_real_rows >= MIN_REQUIRED_FEATURE_ROWS:
        # Real data arrived in PostgreSQL since last pending check -> train automatically
        report = train_carbon_prediction_models(db)
    elif report is not None and not report.get("model_trained"):
        # Refresh live counts honestly without writing fake accuracy
        clean_df = clean_and_preprocess_telemetry(raw_df) if not raw_df.empty else raw_df
        feat_df = engineer_prediction_features(clean_df) if not clean_df.empty else clean_df
        report["available_real_rows"] = available_real_rows
        report["cleaned_rows"] = int(len(clean_df))
        report["feature_rows"] = int(len(feat_df))
        report["regions_covered"] = raw_meta.get("regions_present") or []
        if available_real_rows > 0:
            report["data_source"] = ", ".join(raw_meta.get("sources") or [])

    return ModelPerformanceResponse(**report)


def trigger_model_training(db: Session, min_feature_rows: Optional[int] = None) -> ModelPerformanceResponse:
    """Explicitly run the PostgreSQL ML training & evaluation pipeline and record an audit event."""
    report = train_carbon_prediction_models(
        db=db,
        min_feature_rows=min_feature_rows or MIN_REQUIRED_FEATURE_ROWS,
    )
    db.add(
        AuditLog(
            event_type="ML_MODEL_TRAINING",
            entity_type="prediction_model",
            entity_id=str(report.get("model_version")),
            message=(
                f"Prediction model training status: {report.get('training_status')} "
                f"(real rows={report.get('available_real_rows')}, feature rows={report.get('feature_rows')})."
            ),
            details_json={
                "training_status": report.get("training_status"),
                "model_trained": report.get("model_trained"),
                "active_model_name": report.get("active_model_name"),
            },
        )
    )
    db.commit()
    return ModelPerformanceResponse(**report)
