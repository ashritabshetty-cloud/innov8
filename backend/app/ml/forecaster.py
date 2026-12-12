from __future__ import annotations

import json
import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd

from app.core.config import get_settings
from app.core.exceptions import ModelArtifactError
from app.core.logging import logger
from app.ml.features import IST, ZONE_TO_INDEX

FALLBACK_SOURCE_LABEL = "CEA CO2 Baseline v19.0 & POSOCO India Regional Fallback Dataset"


class CarbonForecaster:
    """Loads persisted XGBoost/Scikit-learn carbon forecaster and runs recursive horizon inference."""

    def __init__(self) -> None:
        self._bundle: Optional[Dict[str, Any]] = None
        self._metadata: Optional[Dict[str, Any]] = None

    def _ensure_loaded(self) -> Dict[str, Any]:
        if self._bundle is not None:
            return self._bundle

        settings = get_settings()
        artifact_path = settings.model_dir / "carbon_forecaster.joblib"
        metadata_path = settings.model_dir / "model_metadata.json"

        if not artifact_path.exists():
            # Attempt deterministic auto-bootstrap from raw dataset if available
            raw_csv = settings.raw_data_dir / "india_grid_telemetry.csv"
            if raw_csv.exists():
                logger.warning("ML artifact missing; training baseline model from %s", raw_csv)
                from app.ml.trainer import train_and_evaluate_models

                train_and_evaluate_models(raw_csv_path=raw_csv, output_dir=settings.model_dir)
            else:
                raise ModelArtifactError(
                    f"Trained model artifact not found at {artifact_path}. Run scripts/train_models.py."
                )

        self._bundle = joblib.load(artifact_path)
        if metadata_path.exists():
            self._metadata = json.loads(metadata_path.read_text(encoding="utf-8"))
        return self._bundle

    def get_metadata(self) -> Dict[str, Any]:
        self._ensure_loaded()
        return self._metadata or {}

    def forecast_zone(
        self,
        grid_zone: str,
        history_records: List[Dict[str, Any]],
        horizon_hours: int = 48,
        start_time: Optional[datetime] = None,
    ) -> List[Dict[str, Any]]:
        """Generate multi-step hourly carbon intensity forecast for one Indian grid zone."""
        bundle = self._ensure_loaded()
        model = bundle["model"]
        feature_cols: List[str] = bundle["feature_columns"]
        residual_std: float = float(bundle.get("residual_std", 22.0))
        zone_baselines: Dict[str, Any] = bundle.get("zone_baselines", {})

        if grid_zone not in ZONE_TO_INDEX:
            raise ValueError(f"Unsupported India grid zone '{grid_zone}'")

        # Sort historical seed window (last >=24 hours)
        sorted_hist = sorted(history_records, key=lambda r: r["recorded_at"])
        if not sorted_hist:
            base_val = float(zone_baselines.get(grid_zone, {}).get("mean_carbon_gco2_kwh", 580.0))
            seed_series = [base_val] * 24
            base_demand = float(zone_baselines.get(grid_zone, {}).get("mean_demand_mw", 40000.0))
            base_temp = float(zone_baselines.get(grid_zone, {}).get("mean_temp_c", 28.0))
            source_name = FALLBACK_SOURCE_LABEL
            source_ts = datetime.now(timezone.utc)
        else:
            seed_series = [float(r["carbon_intensity_gco2_kwh"]) for r in sorted_hist[-48:]]
            while len(seed_series) < 24:
                seed_series.insert(0, seed_series[0])
            base_demand = float(
                zone_baselines.get(grid_zone, {}).get("mean_demand_mw", sorted_hist[-1].get("demand_mw", 40000.0))
            )
            base_temp = float(
                zone_baselines.get(grid_zone, {}).get("mean_temp_c", sorted_hist[-1].get("temperature_c", 28.0))
            )
            source_name = str(sorted_hist[-1].get("source_name", FALLBACK_SOURCE_LABEL))
            raw_ts = sorted_hist[-1].get("source_timestamp", sorted_hist[-1]["recorded_at"])
            source_ts = (
                raw_ts
                if isinstance(raw_ts, datetime)
                else datetime.fromisoformat(str(raw_ts).replace("Z", "+00:00"))
            )

        anchor = start_time or datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        if anchor.tzinfo is None:
            anchor = anchor.replace(tzinfo=timezone.utc)
        anchor = anchor.replace(minute=0, second=0, microsecond=0)

        history_buf = list(seed_series)
        zone_idx = ZONE_TO_INDEX[grid_zone]
        forecasts: List[Dict[str, Any]] = []

        for step in range(horizon_hours):
            ts_utc = anchor + timedelta(hours=step)
            ts_ist = ts_utc.astimezone(IST)
            ist_hour = ts_ist.hour + ts_ist.minute / 60.0
            dow = ts_ist.weekday()
            is_weekend = 1 if dow >= 5 else 0

            solar_proxy = (
                math.sin(math.pi * (ist_hour - 6.0) / 12.0) ** 1.35
                if 6.0 <= ist_hour <= 18.0
                else 0.0
            )
            morning_ramp = 0.14 * math.exp(-((ist_hour - 10.5) ** 2) / 9.0)
            evening_ramp = 0.22 * math.exp(-((ist_hour - 19.5) ** 2) / 10.0)
            night_trough = -0.15 * math.exp(-((ist_hour - 3.5) ** 2) / 8.0)
            est_demand = base_demand * (0.94 + morning_ramp + evening_ramp + night_trough) * (0.91 if is_weekend else 1.0)
            est_temp = base_temp + 4.8 * math.sin(math.pi * max(0.0, min(14.0, ist_hour - 5.0)) / 14.0)

            lag_1h = history_buf[-1]
            lag_2h = history_buf[-2]
            lag_24h = history_buf[-24]
            last_6 = history_buf[-6:]
            last_24 = history_buf[-24:]

            row = {
                "zone_idx": zone_idx,
                "ist_hour_sin": math.sin(2.0 * np.pi * ist_hour / 24.0),
                "ist_hour_cos": math.cos(2.0 * np.pi * ist_hour / 24.0),
                "dow_sin": math.sin(2.0 * np.pi * dow / 7.0),
                "dow_cos": math.cos(2.0 * np.pi * dow / 7.0),
                "is_weekend": is_weekend,
                "solar_window_proxy": solar_proxy,
                "temperature_c": est_temp,
                "demand_mw": est_demand,
                "lag_1h": lag_1h,
                "lag_2h": lag_2h,
                "lag_24h": lag_24h,
                "rolling_mean_6h": float(np.mean(last_6)),
                "rolling_std_6h": float(np.std(last_6)),
                "rolling_mean_24h": float(np.mean(last_24)),
            }

            X = pd.DataFrame([row], columns=feature_cols)
            pred = float(model.predict(X)[0])
            pred = max(90.0, min(980.0, pred))
            history_buf.append(pred)

            # Prediction interval widens modestly with forecast horizon
            half_width = residual_std * (1.25 + 0.015 * step)
            est_renewable_pct = max(
                4.0,
                min(92.0, round(100.0 * (1.0 - pred / 940.0), 1)),
            )

            forecasts.append(
                {
                    "grid_zone": grid_zone,
                    "forecast_at": ts_utc.isoformat(),
                    "ist_label": ts_ist.strftime("%d %b %H:%M IST"),
                    "predicted_carbon_gco2_kwh": round(pred, 2),
                    "confidence_low": round(max(60.0, pred - half_width), 2),
                    "confidence_high": round(min(1020.0, pred + half_width), 2),
                    "estimated_renewable_pct": est_renewable_pct,
                    "solar_window_proxy": round(solar_proxy, 3),
                    "model_name": bundle["model_name"],
                    "source_name": source_name,
                    "source_timestamp": source_ts.isoformat(),
                }
            )

        return forecasts


forecaster = CarbonForecaster()
