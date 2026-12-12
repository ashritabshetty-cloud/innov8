"""Model evaluation utilities: MAE, RMSE, R², per-region accuracy, and feature importance."""

from __future__ import annotations

import json
from pathlib import Path
from typing import Any, Dict, List

import numpy as np
import pandas as pd
from sklearn.metrics import mean_absolute_error, mean_squared_error, r2_score

from app.core.config import get_settings


def compute_regression_metrics(y_true: np.ndarray, y_pred: np.ndarray) -> Dict[str, float]:
    """Compute standard regression error metrics and residual standard deviation."""
    if len(y_true) == 0:
        return {"mae": 0.0, "rmse": 0.0, "r2": 0.0, "residual_std": 0.0}

    residuals = y_true - y_pred
    mae = float(mean_absolute_error(y_true, y_pred))
    rmse = float(np.sqrt(mean_squared_error(y_true, y_pred)))
    # Guard R^2 when test slice has zero variance (e.g., constant baseline)
    r2 = float(r2_score(y_true, y_pred)) if float(np.var(y_true)) > 1e-9 else 0.0
    residual_std = float(np.std(residuals, ddof=1)) if len(residuals) > 1 else float(np.std(residuals))

    return {
        "mae": round(mae, 3),
        "rmse": round(rmse, 3),
        "r2": round(r2, 4),
        "residual_std": round(residual_std, 3),
    }


def evaluate_per_region(
    test_df: pd.DataFrame,
    y_pred: np.ndarray,
) -> List[Dict[str, Any]]:
    """Break down MAE, RMSE, and R² per Indian regional grid on the chronological test set."""
    if test_df.empty:
        return []

    eval_df = test_df[["region", "carbon_intensity"]].copy()
    eval_df["predicted"] = y_pred

    results: List[Dict[str, Any]] = []
    for region, grp in eval_df.groupby("region"):
        m = compute_regression_metrics(
            grp["carbon_intensity"].to_numpy(),
            grp["predicted"].to_numpy(),
        )
        results.append(
            {
                "region": str(region),
                "sample_count": int(len(grp)),
                "mae": m["mae"],
                "rmse": m["rmse"],
                "r2": m["r2"],
                "mean_actual_carbon": round(float(grp["carbon_intensity"].mean()), 2),
                "mean_predicted_carbon": round(float(grp["predicted"].mean()), 2),
            }
        )
    return sorted(results, key=lambda item: item["region"])


def extract_feature_importance(model: Any, feature_columns: List[str], top_k: int = 12) -> List[Dict[str, Any]]:
    """Extract normalized feature importance scores for tree-based or linear models."""
    importances: np.ndarray | None = None
    if hasattr(model, "feature_importances_"):
        importances = np.asarray(model.feature_importances_, dtype=float)
    elif hasattr(model, "coef_"):
        importances = np.abs(np.asarray(model.coef_, dtype=float).ravel())

    if importances is None or len(importances) != len(feature_columns):
        return []

    total = float(np.sum(importances))
    if total <= 0:
        return []

    pairs = [
        {"feature": feat, "importance": round(float(val / total), 4)}
        for feat, val in zip(feature_columns, importances)
    ]
    pairs.sort(key=lambda x: x["importance"], reverse=True)
    return pairs[:top_k]


def load_evaluation_report(model_dir: Path | None = None) -> Dict[str, Any] | None:
    """Read the persisted evaluation & training report if available."""
    settings = get_settings()
    target_dir = model_dir or settings.model_dir
    report_path = target_dir / "prediction_model_report.json"
    if not report_path.exists():
        return None
    try:
        return json.loads(report_path.read_text(encoding="utf-8"))
    except Exception:
        return None
