"""Hourly carbon intensity prediction engine (6h / 12h / 24h) with honest fallback."""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional

import joblib
import numpy as np
import pandas as pd
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.ml.evaluate_model import load_evaluation_report
from app.ml.feature_engineering import (
    INDIA_HOLIDAYS,
    IST,
    REGION_TO_INDEX,
    SUPPORTED_REGIONS,
    clean_and_preprocess_telemetry,
    load_real_historical_from_postgres,
)
from app.models.grid_telemetry import GridTelemetry

SUPPORTED_HORIZONS = (6, 12, 24)
FALLBACK_BASELINE_SOURCE = "CEA CO2 Baseline v19.0 & POSOCO India Regional Fallback Dataset"


def _load_trained_bundle() -> Optional[Dict[str, Any]]:
    settings = get_settings()
    artifact_path = settings.model_dir / "carbon_prediction_model.joblib"
    report = load_evaluation_report(settings.model_dir)
    if not artifact_path.exists() or not report or not report.get("model_trained"):
        return None
    try:
        bundle = joblib.load(artifact_path)
        return bundle
    except Exception:
        return None


def _load_fallback_history(db: Session, region: str, hours: int = 48) -> pd.DataFrame:
    rows = list(
        db.scalars(
            select(GridTelemetry)
            .where(GridTelemetry.grid_zone == region)
            .order_by(desc(GridTelemetry.recorded_at))
            .limit(hours)
        ).all()
    )
    rows.reverse()
    if not rows:
        return pd.DataFrame()

    return pd.DataFrame(
        [
            {
                "region": r.grid_zone,
                "timestamp": pd.Timestamp(r.recorded_at).tz_convert("UTC")
                if pd.Timestamp(r.recorded_at).tzinfo
                else pd.Timestamp(r.recorded_at, tz="UTC"),
                "carbon_intensity": float(r.carbon_intensity_gco2_kwh),
                "demand_mw": float(r.demand_mw),
                "generation_mw": float(
                    r.solar_mw + r.wind_mw + r.hydro_mw + r.thermal_mw + r.nuclear_mw
                ),
                "renewable_generation_mw": float(r.solar_mw + r.wind_mw + r.hydro_mw),
                "solar_mw": float(r.solar_mw),
                "wind_mw": float(r.wind_mw),
                "hydro_mw": float(r.hydro_mw),
                "coal_mw": float(r.thermal_mw),
                "gas_mw": 0.0,
                "nuclear_mw": float(r.nuclear_mw),
                "temperature_c": float(r.temperature_c),
                "weather_reliable": 1,
                "source": r.source_name,
                "is_estimated": bool(r.is_fallback),
            }
            for r in rows
        ]
    )


def _baseline_diurnal_forecast(
    region: str,
    history_df: pd.DataFrame,
    horizon_hours: int,
    anchor: datetime,
    data_source: str,
) -> List[Dict[str, Any]]:
    """Transparent diurnal profile baseline used when real ML training data is insufficient."""
    if history_df.empty:
        hourly_means: Dict[int, float] = {}
        overall_mean = 560.0
    else:
        work = history_df.copy()
        work["ist_hour"] = work["timestamp"].dt.tz_convert(IST).dt.hour
        hourly_means = {
            int(hr): float(grp["carbon_intensity"].mean())
            for hr, grp in work.groupby("ist_hour")
        }
        overall_mean = float(work["carbon_intensity"].mean())

    points: List[Dict[str, Any]] = []
    for step in range(1, horizon_hours + 1):
        ts_utc = anchor + timedelta(hours=step)
        ts_ist = ts_utc.astimezone(IST)
        pred_val = hourly_means.get(ts_ist.hour, overall_mean)
        est_re_pct = round(max(5.0, min(92.0, 100.0 * (1.0 - pred_val / 940.0))), 1)

        points.append(
            {
                "region": region,
                "prediction_timestamp": ts_utc.isoformat(),
                "ist_label": ts_ist.strftime("%d %b %H:%M IST"),
                "predicted_carbon_intensity": round(pred_val, 2),
                "confidence_interval": {
                    "lower": None,
                    "upper": None,
                    "confidence_level": None,
                    "supported": False,
                    "note": "Model training pending: insufficient real historical data for statistical intervals.",
                },
                "estimated_renewable_pct": est_re_pct,
                "forecast_horizon": horizon_hours,
                "model_version": "baseline-diurnal-pending-v1",
                "data_source": data_source,
                "forecast_status": "training_pending_baseline_fallback",
                "point_type": "predicted",
            }
        )
    return points


def generate_region_forecast(
    db: Session,
    region: str,
    horizon_hours: int = 24,
    window_hours: int = 4,
    anchor_time: Optional[datetime] = None,
) -> Dict[str, Any]:
    """Produce actual recent history + hourly carbon intensity predictions for 6h, 12h, or 24h."""
    if region not in SUPPORTED_REGIONS:
        raise ValueError(f"Unsupported Indian region '{region}'. Supported: {SUPPORTED_REGIONS}")
    if horizon_hours not in SUPPORTED_HORIZONS:
        raise ValueError(f"Unsupported forecast horizon '{horizon_hours}'. Supported: {SUPPORTED_HORIZONS}")

    real_raw_df, _ = load_real_historical_from_postgres(db, region=region)
    real_clean_df = clean_and_preprocess_telemetry(real_raw_df) if not real_raw_df.empty else pd.DataFrame()

    using_fallback_history = False
    if len(real_clean_df) >= 24:
        hist_df = real_clean_df.tail(48).reset_index(drop=True)
        data_source = ", ".join(sorted(hist_df["source"].astype(str).unique().tolist()))
    else:
        hist_df = _load_fallback_history(db, region=region, hours=48)
        using_fallback_history = True
        data_source = (
            str(hist_df["source"].iloc[-1])
            if not hist_df.empty
            else FALLBACK_BASELINE_SOURCE
        )

    actual_points = []
    for _, row in hist_df.tail(24).iterrows():
        ts_utc = row["timestamp"].to_pydatetime() if hasattr(row["timestamp"], "to_pydatetime") else row["timestamp"]
        ts_ist = ts_utc.astimezone(IST)
        gen_mw = max(float(row["generation_mw"]), 1.0)
        re_pct = round(max(0.0, min(100.0, 100.0 * float(row["renewable_generation_mw"]) / gen_mw)), 1)
        actual_points.append(
            {
                "region": region,
                "timestamp": ts_utc.isoformat(),
                "ist_label": ts_ist.strftime("%d %b %H:%M IST"),
                "carbon_intensity": round(float(row["carbon_intensity"]), 2),
                "demand_mw": round(float(row["demand_mw"]), 2),
                "renewable_pct": re_pct,
                "data_source": data_source,
                "point_type": "actual",
            }
        )

    if anchor_time is not None:
        anchor = anchor_time if anchor_time.tzinfo else anchor_time.replace(tzinfo=timezone.utc)
        anchor = anchor.replace(minute=0, second=0, microsecond=0)
    elif not hist_df.empty:
        last_ts = hist_df["timestamp"].iloc[-1]
        anchor = last_ts.to_pydatetime() if hasattr(last_ts, "to_pydatetime") else last_ts
        anchor = anchor.replace(minute=0, second=0, microsecond=0)
    else:
        anchor = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

    bundle = _load_trained_bundle()
    report = load_evaluation_report()

    # Only serve ML-trained forecasts if a real-data-trained model exists AND real history seed is available
    if bundle is not None and not using_fallback_history and len(hist_df) >= 24:
        model = bundle["model"]
        feature_cols: List[str] = bundle["feature_columns"]
        residual_std: float = float(bundle.get("residual_std", 0.0))
        test_rows: int = int(bundle.get("test_rows", 0))
        model_version: str = str(bundle.get("model_version", "greensched-xgb-v2"))
        profiles: Dict[int, Dict[str, float]] = bundle.get("regional_profiles", {}).get(region, {})

        carbon_buf = [float(v) for v in hist_df["carbon_intensity"].tail(24).tolist()]
        demand_buf = [float(v) for v in hist_df["demand_mw"].tail(24).tolist()]
        while len(carbon_buf) < 24:
            carbon_buf.insert(0, carbon_buf[0])
        while len(demand_buf) < 24:
            demand_buf.insert(0, demand_buf[0])

        region_idx = REGION_TO_INDEX[region]
        stat_supported = test_rows >= 24 and residual_std > 0.0

        predictions: List[Dict[str, Any]] = []
        for step in range(1, horizon_hours + 1):
            ts_utc = anchor + timedelta(hours=step)
            ts_ist = ts_utc.astimezone(IST)
            ist_hr = ts_ist.hour
            dow = ts_ist.weekday()
            month = ts_ist.month

            hr_prof = profiles.get(ist_hr, {})
            est_demand = float(hr_prof.get("demand_mw", demand_buf[-1]))
            est_solar = float(hr_prof.get("solar_mw", 0.0))
            est_wind = float(hr_prof.get("wind_mw", 0.0))
            est_hydro = float(hr_prof.get("hydro_mw", 0.0))
            est_coal = float(hr_prof.get("coal_mw", 0.0))
            est_gas = float(hr_prof.get("gas_mw", 0.0))
            est_nuclear = float(hr_prof.get("nuclear_mw", 0.0))
            est_gen = max(
                float(hr_prof.get("generation_mw", est_solar + est_wind + est_hydro + est_coal + est_gas + est_nuclear)),
                1.0,
            )
            est_temp = float(hr_prof.get("temperature_c", hist_df["temperature_c"].iloc[-1]))

            re_pct = max(0.0, min(100.0, 100.0 * (est_solar + est_wind + est_hydro) / est_gen))
            thermal_pct = max(0.0, min(100.0, 100.0 * (est_coal + est_gas) / est_gen))
            solar_pct = max(0.0, min(100.0, 100.0 * est_solar / est_gen))
            wind_pct = max(0.0, min(100.0, 100.0 * est_wind / est_gen))

            row = {
                "region_idx": region_idx,
                "hour_of_day": ist_hr,
                "ist_hour_sin": math.sin(2.0 * math.pi * ist_hr / 24.0),
                "ist_hour_cos": math.cos(2.0 * math.pi * ist_hr / 24.0),
                "day_of_week": dow,
                "dow_sin": math.sin(2.0 * math.pi * dow / 7.0),
                "dow_cos": math.cos(2.0 * math.pi * dow / 7.0),
                "month": month,
                "month_sin": math.sin(2.0 * math.pi * (month - 1) / 12.0),
                "month_cos": math.cos(2.0 * math.pi * (month - 1) / 12.0),
                "is_weekend": 1 if dow >= 5 else 0,
                "is_holiday": 1 if ts_ist.date() in INDIA_HOLIDAYS else 0,
                "demand_mw": est_demand,
                "generation_mw": est_gen,
                "solar_mw": est_solar,
                "wind_mw": est_wind,
                "hydro_mw": est_hydro,
                "coal_mw": est_coal,
                "gas_mw": est_gas,
                "nuclear_mw": est_nuclear,
                "renewable_pct": re_pct,
                "thermal_share_pct": thermal_pct,
                "solar_share_pct": solar_pct,
                "wind_share_pct": wind_pct,
                "temperature_c": est_temp,
                "weather_reliable": 1,
                "carbon_lag_1h": carbon_buf[-1],
                "carbon_lag_2h": carbon_buf[-2],
                "carbon_lag_3h": carbon_buf[-3],
                "carbon_lag_6h": carbon_buf[-6],
                "carbon_lag_12h": carbon_buf[-12],
                "carbon_lag_24h": carbon_buf[-24],
                "carbon_rolling_mean_6h": float(np.mean(carbon_buf[-6:])),
                "carbon_rolling_std_6h": float(np.std(carbon_buf[-6:])),
                "carbon_rolling_mean_24h": float(np.mean(carbon_buf[-24:])),
                "demand_lag_1h": demand_buf[-1],
                "demand_lag_24h": demand_buf[-24],
                "demand_rolling_mean_6h": float(np.mean(demand_buf[-6:])),
            }

            X = pd.DataFrame([row], columns=feature_cols)
            pred_val = float(model.predict(X)[0])
            pred_val = max(40.0, min(1150.0, pred_val))

            carbon_buf.append(pred_val)
            demand_buf.append(est_demand)

            if stat_supported:
                half_width = 1.96 * residual_std * math.sqrt(1.0 + 0.04 * (step - 1))
                ci_obj = {
                    "lower": round(max(20.0, pred_val - half_width), 2),
                    "upper": round(min(1200.0, pred_val + half_width), 2),
                    "confidence_level": 0.95,
                    "supported": True,
                    "note": "95% interval calibrated from chronological test-set residuals.",
                }
            else:
                ci_obj = {
                    "lower": None,
                    "upper": None,
                    "confidence_level": None,
                    "supported": False,
                    "note": "Insufficient holdout residuals to compute statistical confidence interval.",
                }

            predictions.append(
                {
                    "region": region,
                    "prediction_timestamp": ts_utc.isoformat(),
                    "ist_label": ts_ist.strftime("%d %b %H:%M IST"),
                    "predicted_carbon_intensity": round(pred_val, 2),
                    "confidence_interval": ci_obj,
                    "estimated_renewable_pct": round(re_pct, 1),
                    "forecast_horizon": horizon_hours,
                    "model_version": model_version,
                    "data_source": data_source,
                    "forecast_status": "ml_trained",
                    "point_type": "predicted",
                }
            )

        forecast_status = "ml_trained"
        training_status = "trained"
        model_trained = True
    else:
        model_version = "baseline-diurnal-pending-v1"
        forecast_status = "training_pending_baseline_fallback"
        training_status = (
            report.get("training_status", "pending_insufficient_real_data")
            if report
            else "pending_insufficient_real_data"
        )
        model_trained = False
        predictions = _baseline_diurnal_forecast(
            region=region,
            history_df=hist_df,
            horizon_hours=horizon_hours,
            anchor=anchor,
            data_source=data_source,
        )

    # Identify top cleanest contiguous execution windows inside the forecast horizon
    eff_win = min(window_hours, len(predictions))
    cleanest_windows = []
    if eff_win >= 1:
        candidates = []
        for idx in range(len(predictions) - eff_win + 1):
            sl = predictions[idx : idx + eff_win]
            avg_c = sum(p["predicted_carbon_intensity"] for p in sl) / eff_win
            min_c = min(p["predicted_carbon_intensity"] for p in sl)
            avg_re = sum(p["estimated_renewable_pct"] for p in sl) / eff_win
            s_dt = datetime.fromisoformat(sl[0]["prediction_timestamp"])
            e_dt = datetime.fromisoformat(sl[-1]["prediction_timestamp"]) + timedelta(hours=1)
            candidates.append((avg_c, idx, s_dt, e_dt, min_c, avg_re))

        candidates.sort(key=lambda x: x[0])
        chosen: List[int] = []
        for avg_c, idx, s_dt, e_dt, min_c, avg_re in candidates:
            if any(abs(idx - ci) < eff_win for ci in chosen):
                continue
            chosen.append(idx)
            s_ist = s_dt.astimezone(IST).strftime("%d %b %H:%M")
            e_ist = e_dt.astimezone(IST).strftime("%H:%M IST")
            cleanest_windows.append(
                {
                    "region": region,
                    "start_at": s_dt.isoformat(),
                    "end_at": e_dt.isoformat(),
                    "ist_range": f"{s_ist} - {e_ist}",
                    "avg_carbon_intensity": round(avg_c, 2),
                    "min_carbon_intensity": round(min_c, 2),
                    "avg_renewable_pct": round(avg_re, 1),
                }
            )
            if len(cleanest_windows) >= 3:
                break

    return {
        "region": region,
        "forecast_horizon": horizon_hours,
        "model_version": model_version,
        "data_source": data_source,
        "forecast_status": forecast_status,
        "training_status": training_status,
        "model_trained": model_trained,
        "generated_at": datetime.now(timezone.utc).isoformat(),
        "actual_history": actual_points,
        "predictions": predictions,
        "cleanest_windows": cleanest_windows,
    }
