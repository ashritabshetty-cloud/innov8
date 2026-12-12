from __future__ import annotations

import json
from datetime import datetime, timezone
from pathlib import Path
from typing import Any, Dict

import joblib
import numpy as np
import pandas as pd
from sklearn.ensemble import RandomForestRegressor
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score
from xgboost import XGBRegressor

from app.core.config import get_settings
from app.core.logging import logger
from app.ml.features import FEATURE_COLUMNS, engineer_grid_features


def train_and_evaluate_models(
    raw_csv_path: Path | None = None,
    output_dir: Path | None = None,
) -> Dict[str, Any]:
    """Train XGBoost and RandomForest carbon intensity models, benchmark chronologically, and persist."""
    settings = get_settings()
    csv_path = raw_csv_path or (settings.raw_data_dir / "india_grid_telemetry.csv")
    model_dir = output_dir or settings.model_dir
    model_dir.mkdir(parents=True, exist_ok=True)

    if not csv_path.exists():
        raise FileNotFoundError(
            f"Raw telemetry dataset not found at {csv_path}. Run scripts/generate_baseline_data.py first."
        )

    raw_df = pd.read_csv(csv_path)
    feat_df = engineer_grid_features(raw_df)

    # Chronological 80/20 split per zone (no future leakage)
    feat_df = feat_df.sort_values("recorded_at").reset_index(drop=True)
    split_idx = int(len(feat_df) * 0.8)
    train_df = feat_df.iloc[:split_idx]
    test_df = feat_df.iloc[split_idx:]

    X_train = train_df[FEATURE_COLUMNS]
    y_train = train_df["carbon_intensity_gco2_kwh"]
    X_test = test_df[FEATURE_COLUMNS]
    y_test = test_df["carbon_intensity_gco2_kwh"]

    xgb_model = XGBRegressor(
        n_estimators=220,
        max_depth=5,
        learning_rate=0.06,
        subsample=0.9,
        colsample_bytree=0.9,
        random_state=42,
        tree_method="hist",
        device="cpu",
        n_jobs=4,
    )
    xgb_model.fit(X_train, y_train)
    xgb_preds = xgb_model.predict(X_test)

    rf_model = RandomForestRegressor(
        n_estimators=160,
        max_depth=12,
        min_samples_leaf=3,
        random_state=42,
        n_jobs=4,
    )
    rf_model.fit(X_train, y_train)
    rf_preds = rf_model.predict(X_test)

    def _metrics(y_true: pd.Series, y_pred: np.ndarray) -> Dict[str, float]:
        residuals = y_true.to_numpy() - y_pred
        return {
            "mae": round(float(mean_absolute_error(y_true, y_pred)), 3),
            "rmse": round(float(np.sqrt(mean_squared_error(y_true, y_pred))), 3),
            "r2": round(float(r2_score(y_true, y_pred)), 4),
            "residual_std": round(float(np.std(residuals)), 3),
        }

    xgb_metrics = _metrics(y_test, xgb_preds)
    rf_metrics = _metrics(y_test, rf_preds)

    if xgb_metrics["rmse"] <= rf_metrics["rmse"]:
        best_name = "XGBoostRegressor"
        best_model = xgb_model
        best_metrics = xgb_metrics
    else:
        best_name = "RandomForestRegressor"
        best_model = rf_model
        best_metrics = rf_metrics

    # Compute regional baseline statistics for recursive multi-step forecasting
    zone_baselines = {}
    for zone, zdf in raw_df.groupby("grid_zone"):
        zdf_sorted = zdf.sort_values("recorded_at")
        zone_baselines[str(zone)] = {
            "mean_demand_mw": round(float(zdf_sorted["demand_mw"].mean()), 2),
            "mean_temp_c": round(float(zdf_sorted["temperature_c"].mean()), 2),
            "mean_carbon_gco2_kwh": round(float(zdf_sorted["carbon_intensity_gco2_kwh"].mean()), 2),
            "mean_renewable_pct": round(float(zdf_sorted["renewable_pct"].mean()), 2),
        }

    artifact_path = model_dir / "carbon_forecaster.joblib"
    metadata_path = model_dir / "model_metadata.json"

    joblib.dump(
        {
            "model": best_model,
            "model_name": best_name,
            "feature_columns": FEATURE_COLUMNS,
            "residual_std": best_metrics["residual_std"],
            "zone_baselines": zone_baselines,
        },
        artifact_path,
    )

    metadata = {
        "selected_model": best_name,
        "trained_at": datetime.now(timezone.utc).isoformat(),
        "dataset_rows": int(len(raw_df)),
        "feature_rows": int(len(feat_df)),
        "train_rows": int(len(train_df)),
        "test_rows": int(len(test_df)),
        "feature_columns": FEATURE_COLUMNS,
        "benchmarks": {
            "xgboost": xgb_metrics,
            "random_forest": rf_metrics,
        },
        "zone_baselines": zone_baselines,
    }
    metadata_path.write_text(json.dumps(metadata, indent=2), encoding="utf-8")

    logger.info(
        "Trained carbon intensity models: selected=%s RMSE=%.3f MAE=%.3f R2=%.4f",
        best_name,
        best_metrics["rmse"],
        best_metrics["mae"],
        best_metrics["r2"],
    )
    return metadata


if __name__ == "__main__":
    result = train_and_evaluate_models()
    print(json.dumps(result, indent=2))
