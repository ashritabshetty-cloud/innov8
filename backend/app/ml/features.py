from __future__ import annotations

from datetime import timedelta, timezone
from typing import List

import numpy as np
import pandas as pd

IST = timezone(timedelta(hours=5, minutes=30))

GRID_ZONES: List[str] = ["IN-WE", "IN-SO", "IN-NO", "IN-EA", "IN-NE"]
ZONE_TO_INDEX = {zone: idx for idx, zone in enumerate(GRID_ZONES)}

FEATURE_COLUMNS: List[str] = [
    "zone_idx",
    "ist_hour_sin",
    "ist_hour_cos",
    "dow_sin",
    "dow_cos",
    "is_weekend",
    "solar_window_proxy",
    "temperature_c",
    "demand_mw",
    "lag_1h",
    "lag_2h",
    "lag_24h",
    "rolling_mean_6h",
    "rolling_std_6h",
    "rolling_mean_24h",
]


def engineer_grid_features(df: pd.DataFrame) -> pd.DataFrame:
    """Transform raw regional grid telemetry into supervised ML forecasting features."""
    work = df.copy()
    work["recorded_at"] = pd.to_datetime(work["recorded_at"], utc=True)
    work = work.sort_values(["grid_zone", "recorded_at"]).reset_index(drop=True)

    ist_dt = work["recorded_at"].dt.tz_convert(IST)
    ist_hour = ist_dt.dt.hour + ist_dt.dt.minute / 60.0
    dow = ist_dt.dt.dayofweek

    work["zone_idx"] = work["grid_zone"].map(ZONE_TO_INDEX).fillna(0).astype(int)
    work["ist_hour_sin"] = np.sin(2.0 * np.pi * ist_hour / 24.0)
    work["ist_hour_cos"] = np.cos(2.0 * np.pi * ist_hour / 24.0)
    work["dow_sin"] = np.sin(2.0 * np.pi * dow / 7.0)
    work["dow_cos"] = np.cos(2.0 * np.pi * dow / 7.0)
    work["is_weekend"] = (dow >= 5).astype(int)

    # Physical solar elevation proxy over India daytime window (06:00-18:00 IST)
    solar_angle = np.clip((ist_hour - 6.0) / 12.0, 0.0, 1.0)
    work["solar_window_proxy"] = np.where(
        (ist_hour >= 6.0) & (ist_hour <= 18.0),
        np.sin(np.pi * solar_angle) ** 1.35,
        0.0,
    )

    grouped = work.groupby("grid_zone")["carbon_intensity_gco2_kwh"]
    work["lag_1h"] = grouped.shift(1)
    work["lag_2h"] = grouped.shift(2)
    work["lag_24h"] = grouped.shift(24)
    work["rolling_mean_6h"] = grouped.transform(lambda s: s.shift(1).rolling(6, min_periods=1).mean())
    work["rolling_std_6h"] = grouped.transform(lambda s: s.shift(1).rolling(6, min_periods=1).std()).fillna(0.0)
    work["rolling_mean_24h"] = grouped.transform(lambda s: s.shift(1).rolling(24, min_periods=1).mean())

    work = work.dropna(subset=["lag_1h", "lag_2h", "lag_24h"]).reset_index(drop=True)
    return work
