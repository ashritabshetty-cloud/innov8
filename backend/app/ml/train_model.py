"""Train baseline and XGBoost carbon intensity models strictly from PostgreSQL telemetry."""

from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.linear_model import Ridge
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import StandardScaler
from sqlalchemy.orm import Session
from xgboost import XGBRegressor

from app.core.config import get_settings
from app.core.logging import logger
from app.ml.evaluate_model import (
    compute_regression_metrics,
    evaluate_per_region,
    extract_feature_importance,
)
from app.ml.feature_engineering import (
    MODEL_FEATURE_COLUMNS,
    clean_and_preprocess_telemetry,
    engineer_prediction_features,
    load_real_historical_from_postgres,
)

MIN_REQUIRED_FEATURE_ROWS = 120
MODEL_VERSION_PREFIX = "greensched-xgb-v2"


def _build_pending_report(
    raw_meta: Dict[str, Any],
    cleaned_rows: int,
    feature_rows: int,
    reason: str,
) -> Dict[str, Any]:
    return {
        "training_status": "pending_insufficient_real_data",
        "forecast_status": "training_pending_baseline_fallback",
        "model_trained": False,
        "model_version": "baseline-diurnal-pending-v1",
        "active_model_name": "Pending (Baseline Diurnal Profile Active)",
        "trained_at": None,
        "min_required_rows": MIN_REQUIRED_FEATURE_ROWS,
        "available_real_rows": int(raw_meta.get("raw_rows", 0)),
        "cleaned_rows": int(cleaned_rows),
        "feature_rows": int(feature_rows),
        "train_rows": 0,
        "test_rows": 0,
        "data_source": ", ".join(raw_meta.get("sources") or [])
        or "No real historical telemetry ingested into PostgreSQL electricity_data",
        "regions_covered": raw_meta.get("regions_present") or [],
        "models": [],
        "region_metrics": [],
        "feature_importance": [],
        "note": reason,
    }


def _chronological_split_per_region(
    feat_df: pd.DataFrame,
    train_ratio: float = 0.8,
) -> tuple[pd.DataFrame, pd.DataFrame]:
    """Split each region chronologically so test rows are strictly newer than train rows."""
    train_parts: List[pd.DataFrame] = []
    test_parts: List[pd.DataFrame] = []

    for _, rdf in feat_df.groupby("region"):
        rdf_sorted = rdf.sort_values("timestamp")
        split_idx = max(1, int(len(rdf_sorted) * train_ratio))
        if split_idx >= len(rdf_sorted):
            split_idx = len(rdf_sorted) - 1
        train_parts.append(rdf_sorted.iloc[:split_idx])
        test_parts.append(rdf_sorted.iloc[split_idx:])

    train_df = pd.concat(train_parts, ignore_index=True).sort_values("timestamp").reset_index(drop=True)
    test_df = pd.concat(test_parts, ignore_index=True).sort_values("timestamp").reset_index(drop=True)
    return train_df, test_df


def train_carbon_prediction_models(
    db: Session,
    output_dir: Optional[Path] = None,
    min_feature_rows: int = MIN_REQUIRED_FEATURE_ROWS,
) -> Dict[str, Any]:
    """Load real PostgreSQL telemetry, train baseline + XGBoost models, evaluate, and save artifacts."""
    settings = get_settings()
    model_dir = output_dir or settings.model_dir
    model_dir.mkdir(parents=True, exist_ok=True)
    report_path = model_dir / "prediction_model_report.json"
    artifact_path = model_dir / "carbon_prediction_model.joblib"

    raw_df, raw_meta = load_real_historical_from_postgres(db)
    if raw_df.empty:
        report = _build_pending_report(
            raw_meta,
            cleaned_rows=0,
            feature_rows=0,
            reason=(
                "Model training is pending: 0 real historical records exist in PostgreSQL `electricity_data`. "
                "Ingest historical telemetry via /api/v1/ingestion/sync or CEA CSV ingestion to enable ML training."
            ),
        )
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        if artifact_path.exists():
            artifact_path.unlink()
        return report

    clean_df = clean_and_preprocess_telemetry(raw_df)
    feat_df = engineer_prediction_features(clean_df)

    if len(feat_df) < min_feature_rows:
        report = _build_pending_report(
            raw_meta,
            cleaned_rows=len(clean_df),
            feature_rows=len(feat_df),
            reason=(
                f"Model training is pending: found {len(feat_df)} usable hourly feature rows in PostgreSQL "
                f"(minimum {min_feature_rows} required after 24h lag window). Serving clearly labelled baseline forecast."
            ),
        )
        report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")
        if artifact_path.exists():
            artifact_path.unlink()
        return report

    train_df, test_df = _chronological_split_per_region(feat_df, train_ratio=0.8)
    X_train = train_df[MODEL_FEATURE_COLUMNS]
    y_train = train_df["carbon_intensity"].to_numpy()
    X_test = test_df[MODEL_FEATURE_COLUMNS]
    y_test = test_df["carbon_intensity"].to_numpy()

    # 1. Persistence Baseline (carbon_lag_1h)
    persistence_preds = test_df["carbon_lag_1h"].to_numpy()
    persistence_metrics = compute_regression_metrics(y_test, persistence_preds)

    # 2. Ridge Regression Baseline
    ridge_model = Pipeline(
        [
            ("scaler", StandardScaler()),
            ("ridge", Ridge(alpha=10.0, random_state=42)),
        ]
    )
    ridge_model.fit(X_train, y_train)
    ridge_preds = ridge_model.predict(X_test)
    ridge_metrics = compute_regression_metrics(y_test, ridge_preds)

    # 3. RandomForest Baseline
    rf_model = RandomForestRegressor(
        n_estimators=160,
        max_depth=12,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=4,
    )
    rf_model.fit(X_train, y_train)
    rf_preds = rf_model.predict(X_test)
    rf_metrics = compute_regression_metrics(y_test, rf_preds)

    # 4. XGBoost Regression Model
    xgb_model = XGBRegressor(
        n_estimators=260,
        max_depth=5,
        learning_rate=0.05,
        subsample=0.9,
        colsample_bytree=0.9,
        reg_lambda=1.5,
        random_state=42,
        tree_method="hist",
        device="cpu",
        n_jobs=4,
    )
    xgb_model.fit(X_train, y_train)
    xgb_preds = xgb_model.predict(X_test)
    xgb_metrics = compute_regression_metrics(y_test, xgb_preds)

    candidates = [
        ("XGBoostRegressor", xgb_model, xgb_preds, xgb_metrics, "primary_ml"),
        ("RandomForestRegressor", rf_model, rf_preds, rf_metrics, "baseline_tree"),
        ("RidgeRegression", ridge_model, ridge_preds, ridge_metrics, "baseline_linear"),
    ]
    # Pick lowest test RMSE among trained ML models
    selected_name, selected_model, selected_preds, selected_metrics, _ = min(
        candidates, key=lambda item: item[3]["rmse"]
    )

    models_summary = [
        {
            "model_name": "PersistenceBaseline (t-1h)",
            "category": "baseline_naive",
            "is_selected": False,
            **persistence_metrics,
        },
        {
            "model_name": "RidgeRegression",
            "category": "baseline_linear",
            "is_selected": selected_name == "RidgeRegression",
            **ridge_metrics,
        },
        {
            "model_name": "RandomForestRegressor",
            "category": "baseline_tree",
            "is_selected": selected_name == "RandomForestRegressor",
            **rf_metrics,
        },
        {
            "model_name": "XGBoostRegressor",
            "category": "primary_ml",
            "is_selected": selected_name == "XGBoostRegressor",
            **xgb_metrics,
        },
    ]

    # Regional hourly profiles (mean generation mix & demand by IST hour) for multi-step exogenous lookup
    clean_with_hr = clean_df.copy()
    clean_with_hr["ist_hour"] = (
        pd.to_datetime(clean_with_hr["timestamp"], utc=True)
        .dt.tz_convert("Asia/Kolkata")
        .dt.hour
    )
    regional_profiles: Dict[str, Dict[int, Dict[str, float]]] = {}
    for reg, rdf in clean_with_hr.groupby("region"):
        hr_map: Dict[int, Dict[str, float]] = {}
        for hr, hdf in rdf.groupby("ist_hour"):
            hr_map[int(hr)] = {
                "demand_mw": round(float(hdf["demand_mw"].mean()), 2),
                "generation_mw": round(float(hdf["generation_mw"].mean()), 2),
                "solar_mw": round(float(hdf["solar_mw"].mean()), 2),
                "wind_mw": round(float(hdf["wind_mw"].mean()), 2),
                "hydro_mw": round(float(hdf["hydro_mw"].mean()), 2),
                "coal_mw": round(float(hdf["coal_mw"].mean()), 2),
                "gas_mw": round(float(hdf["gas_mw"].mean()), 2),
                "nuclear_mw": round(float(hdf["nuclear_mw"].mean()), 2),
                "temperature_c": round(float(hdf["temperature_c"].mean()), 2),
                "carbon_intensity": round(float(hdf["carbon_intensity"].mean()), 2),
            }
        regional_profiles[str(reg)] = hr_map

    trained_at = datetime.now(timezone.utc)
    model_version = f"{MODEL_VERSION_PREFIX}-{trained_at.strftime('%Y%m%d%H%M')}"
    data_source_label = ", ".join(raw_meta.get("sources") or ["PostgreSQL electricity_data"])

    joblib.dump(
        {
            "model": selected_model,
            "model_name": selected_name,
            "model_version": model_version,
            "feature_columns": MODEL_FEATURE_COLUMNS,
            "residual_std": selected_metrics["residual_std"],
            "test_rows": int(len(test_df)),
            "regional_profiles": regional_profiles,
            "data_source": data_source_label,
            "trained_at": trained_at.isoformat(),
        },
        artifact_path,
    )

    region_metrics = evaluate_per_region(test_df, selected_preds)
    feat_importance = extract_feature_importance(xgb_model, MODEL_FEATURE_COLUMNS, top_k=12)

    report = {
        "training_status": "trained",
        "forecast_status": "ml_trained",
        "model_trained": True,
        "model_version": model_version,
        "active_model_name": selected_name,
        "trained_at": trained_at.isoformat(),
        "min_required_rows": min_feature_rows,
        "available_real_rows": int(raw_meta.get("raw_rows", len(raw_df))),
        "cleaned_rows": int(len(clean_df)),
        "feature_rows": int(len(feat_df)),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "data_source": data_source_label,
        "regions_covered": sorted(clean_df["region"].unique().tolist()),
        "models": models_summary,
        "region_metrics": region_metrics,
        "feature_importance": feat_importance,
        "note": (
            f"Evaluated chronologically on {len(test_df)} held-out real PostgreSQL observations "
            f"from {len(clean_df['region'].unique())} Indian regions."
        ),
    }
    report_path.write_text(json.dumps(report, indent=2), encoding="utf-8")

    logger.info(
        "Trained carbon prediction model %s (%s): MAE=%.3f RMSE=%.3f R2=%.4f",
        model_version,
        selected_name,
        selected_metrics["mae"],
        selected_metrics["rmse"],
        selected_metrics["r2"],
    )
    return report
