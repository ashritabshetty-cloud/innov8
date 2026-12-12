"""PostgreSQL historical telemetry loader, cleaner, and time-series feature engineering."""

from __future__ import annotations

from datetime import date, timedelta, timezone
from typing import Dict, List, Optional, Tuple

import numpy as np
import pandas as pd
from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.electricity_ingestion import ElectricityData, EnergyMix
from app.models.grid_telemetry import GridTelemetry

IST = timezone(timedelta(hours=5, minutes=30))

SUPPORTED_REGIONS: List[str] = ["IN-WE", "IN-SO", "IN-NO", "IN-EA", "IN-NE"]
REGION_TO_INDEX: Dict[str, int] = {zone: idx for idx, zone in enumerate(SUPPORTED_REGIONS)}

# Major Indian national holidays (Gazetted + major pan-India industrial holidays)
INDIA_HOLIDAYS = {
    # 2025
    date(2025, 1, 26),
    date(2025, 3, 14),
    date(2025, 3, 31),
    date(2025, 4, 18),
    date(2025, 5, 1),
    date(2025, 8, 15),
    date(2025, 10, 2),
    date(2025, 10, 20),
    date(2025, 11, 5),
    date(2025, 12, 25),
    # 2026
    date(2026, 1, 26),
    date(2026, 3, 4),
    date(2026, 3, 21),
    date(2026, 4, 3),
    date(2026, 5, 1),
    date(2026, 8, 15),
    date(2026, 10, 2),
    date(2026, 10, 20),
    date(2026, 11, 8),
    date(2026, 12, 25),
    # 2027
    date(2027, 1, 26),
    date(2027, 5, 1),
    date(2027, 8, 15),
    date(2027, 10, 2),
    date(2027, 12, 25),
}

MODEL_FEATURE_COLUMNS: List[str] = [
    "region_idx",
    "hour_of_day",
    "ist_hour_sin",
    "ist_hour_cos",
    "day_of_week",
    "dow_sin",
    "dow_cos",
    "month",
    "month_sin",
    "month_cos",
    "is_weekend",
    "is_holiday",
    "demand_mw",
    "generation_mw",
    "solar_mw",
    "wind_mw",
    "hydro_mw",
    "coal_mw",
    "gas_mw",
    "nuclear_mw",
    "renewable_pct",
    "thermal_share_pct",
    "solar_share_pct",
    "wind_share_pct",
    "temperature_c",
    "weather_reliable",
    "carbon_lag_1h",
    "carbon_lag_2h",
    "carbon_lag_3h",
    "carbon_lag_6h",
    "carbon_lag_12h",
    "carbon_lag_24h",
    "carbon_rolling_mean_6h",
    "carbon_rolling_std_6h",
    "carbon_rolling_mean_24h",
    "demand_lag_1h",
    "demand_lag_24h",
    "demand_rolling_mean_6h",
]


def is_india_holiday(dt_ist: pd.Series) -> pd.Series:
    """Return binary indicator (1/0) for Indian national/public holidays in IST."""
    dates = dt_ist.dt.date
    return dates.isin(INDIA_HOLIDAYS).astype(int)


def load_real_historical_from_postgres(
    db: Session,
    region: Optional[str] = None,
) -> Tuple[pd.DataFrame, Dict[str, object]]:
    """Load real ingested historical electricity & generation-mix records from PostgreSQL.

    Reads from `electricity_data` (excluding forecast rows) left-joined conceptually
    with `energy_mix`, and enriches with reliable weather (`temperature_c`) from
    `grid_telemetry` when matching hourly timestamps exist.
    """
    stmt = (
        select(ElectricityData)
        .where(
            ElectricityData.data_type != "forecast",
            ElectricityData.carbon_intensity.is_not(None),
        )
        .order_by(ElectricityData.region, ElectricityData.timestamp)
    )
    if region:
        stmt = stmt.where(ElectricityData.region == region)

    ed_rows = list(db.scalars(stmt).all())
    if not ed_rows:
        return pd.DataFrame(), {
            "raw_rows": 0,
            "regions_present": [],
            "sources": [],
            "earliest_timestamp": None,
            "latest_timestamp": None,
        }

    mix_stmt = select(EnergyMix).order_by(EnergyMix.region, EnergyMix.timestamp)
    if region:
        mix_stmt = mix_stmt.where(EnergyMix.region == region)
    mix_rows = list(db.scalars(mix_stmt).all())

    # Map (region, floored UTC hour) -> EnergyMix
    mix_lookup: Dict[Tuple[str, pd.Timestamp], EnergyMix] = {}
    for m in mix_rows:
        ts_hour = pd.Timestamp(m.timestamp).tz_convert("UTC").floor("h") if pd.Timestamp(m.timestamp).tzinfo else pd.Timestamp(m.timestamp, tz="UTC").floor("h")
        mix_lookup[(m.region, ts_hour)] = m

    # Optional weather lookup from grid_telemetry where temperature_c is valid
    gt_stmt = select(GridTelemetry.grid_zone, GridTelemetry.recorded_at, GridTelemetry.temperature_c)
    if region:
        gt_stmt = gt_stmt.where(GridTelemetry.grid_zone == region)
    weather_lookup: Dict[Tuple[str, pd.Timestamp], float] = {}
    for g_zone, rec_at, temp_c in db.execute(gt_stmt).all():
        if temp_c is not None and -5.0 <= float(temp_c) <= 55.0:
            ts_hour = pd.Timestamp(rec_at).tz_convert("UTC").floor("h") if pd.Timestamp(rec_at).tzinfo else pd.Timestamp(rec_at, tz="UTC").floor("h")
            weather_lookup[(str(g_zone), ts_hour)] = float(temp_c)

    records = []
    sources = set()
    for row in ed_rows:
        ts_utc = (
            pd.Timestamp(row.timestamp).tz_convert("UTC")
            if pd.Timestamp(row.timestamp).tzinfo
            else pd.Timestamp(row.timestamp, tz="UTC")
        )
        ts_hour = ts_utc.floor("h")
        mix = mix_lookup.get((row.region, ts_hour))
        temp_c = weather_lookup.get((row.region, ts_hour))

        sources.add(row.source)
        records.append(
            {
                "region": row.region,
                "timestamp": ts_hour,
                "carbon_intensity": float(row.carbon_intensity),
                "demand_mw": float(row.demand_mw) if row.demand_mw is not None else np.nan,
                "generation_mw": float(row.generation_mw) if row.generation_mw is not None else np.nan,
                "renewable_generation_mw": (
                    float(row.renewable_generation_mw)
                    if row.renewable_generation_mw is not None
                    else np.nan
                ),
                "coal_mw": float(mix.coal_mw) if mix and mix.coal_mw is not None else np.nan,
                "gas_mw": float(mix.gas_mw) if mix and mix.gas_mw is not None else np.nan,
                "hydro_mw": float(mix.hydro_mw) if mix and mix.hydro_mw is not None else np.nan,
                "solar_mw": float(mix.solar_mw) if mix and mix.solar_mw is not None else np.nan,
                "wind_mw": float(mix.wind_mw) if mix and mix.wind_mw is not None else np.nan,
                "nuclear_mw": float(mix.nuclear_mw) if mix and mix.nuclear_mw is not None else np.nan,
                "temperature_c": temp_c if temp_c is not None else np.nan,
                "weather_reliable": 1 if temp_c is not None else 0,
                "source": row.source,
                "is_estimated": bool(row.is_estimated),
            }
        )

    df = pd.DataFrame(records)
    meta = {
        "raw_rows": int(len(df)),
        "regions_present": sorted(df["region"].unique().tolist()),
        "sources": sorted(sources),
        "earliest_timestamp": df["timestamp"].min().isoformat() if not df.empty else None,
        "latest_timestamp": df["timestamp"].max().isoformat() if not df.empty else None,
    }
    return df, meta


def clean_and_preprocess_telemetry(raw_df: pd.DataFrame) -> pd.DataFrame:
    """Clean, deduplicate, bound-check, and resample PostgreSQL telemetry into hourly series."""
    if raw_df.empty:
        return raw_df

    df = raw_df.copy()
    df["timestamp"] = pd.to_datetime(df["timestamp"], utc=True).dt.floor("h")

    # Filter to supported Indian regions and physically valid carbon intensity bounds
    df = df[df["region"].isin(SUPPORTED_REGIONS)].copy()
    df = df[(df["carbon_intensity"] >= 20.0) & (df["carbon_intensity"] <= 1300.0)].copy()

    if df.empty:
        return df

    # Prefer actual (non-estimated) readings when multiple sources exist for same (region, hour)
    df["priority_rank"] = df["is_estimated"].astype(int)
    df = (
        df.sort_values(["region", "timestamp", "priority_rank"])
        .drop_duplicates(subset=["region", "timestamp"], keep="first")
        .drop(columns=["priority_rank"])
        .sort_values(["region", "timestamp"])
        .reset_index(drop=True)
    )

    cleaned_frames: List[pd.DataFrame] = []
    for reg, rdf in df.groupby("region"):
        rdf = rdf.set_index("timestamp").sort_index()
        # Reindex onto regular hourly grid across the observed span
        full_idx = pd.date_range(rdf.index.min(), rdf.index.max(), freq="1h", tz="UTC")
        rdf = rdf.reindex(full_idx)
        rdf.index.name = "timestamp"
        rdf["region"] = reg

        # Short-gap interpolation (<= 3h) for continuous hourly telemetry; drop longer missing gaps
        num_cols = [
            "carbon_intensity",
            "demand_mw",
            "generation_mw",
            "renewable_generation_mw",
            "coal_mw",
            "gas_mw",
            "hydro_mw",
            "solar_mw",
            "wind_mw",
            "nuclear_mw",
            "temperature_c",
        ]
        for col in num_cols:
            if col in rdf.columns:
                rdf[col] = pd.to_numeric(rdf[col], errors="coerce").interpolate(
                    method="linear", limit=3, limit_area="inside"
                )

        # Fill non-negative generation components safely after short interpolation
        for gen_col in ["solar_mw", "wind_mw", "hydro_mw", "coal_mw", "gas_mw", "nuclear_mw"]:
            rdf[gen_col] = rdf[gen_col].fillna(0.0).clip(lower=0.0)

        mix_sum = (
            rdf["solar_mw"]
            + rdf["wind_mw"]
            + rdf["hydro_mw"]
            + rdf["coal_mw"]
            + rdf["gas_mw"]
            + rdf["nuclear_mw"]
        )
        rdf["generation_mw"] = rdf["generation_mw"].fillna(mix_sum)
        rdf["generation_mw"] = np.where(
            rdf["generation_mw"] <= 0, mix_sum, rdf["generation_mw"]
        )
        rdf["demand_mw"] = rdf["demand_mw"].fillna(rdf["generation_mw"]).ffill().bfill().fillna(0.0)

        re_sum = rdf["solar_mw"] + rdf["wind_mw"] + rdf["hydro_mw"]
        rdf["renewable_generation_mw"] = rdf["renewable_generation_mw"].fillna(re_sum)

        rdf["weather_reliable"] = rdf["weather_reliable"].fillna(0).astype(int)
        temp_median = rdf["temperature_c"].median()
        rdf["temperature_c"] = rdf["temperature_c"].fillna(
            28.0 if pd.isna(temp_median) else float(temp_median)
        )
        rdf["source"] = rdf["source"].ffill().bfill().fillna("postgresql")
        rdf["is_estimated"] = rdf["is_estimated"].fillna(True).astype(bool)

        rdf = rdf.dropna(subset=["carbon_intensity"]).reset_index()
        cleaned_frames.append(rdf)

    if not cleaned_frames:
        return pd.DataFrame()

    out = pd.concat(cleaned_frames, ignore_index=True)
    return out.sort_values(["region", "timestamp"]).reset_index(drop=True)


def engineer_prediction_features(clean_df: pd.DataFrame) -> pd.DataFrame:
    """Create cyclical calendar, generation-mix, weather, and autoregressive lag features."""
    if clean_df.empty:
        return clean_df

    work = clean_df.copy()
    work["timestamp"] = pd.to_datetime(work["timestamp"], utc=True)
    work = work.sort_values(["region", "timestamp"]).reset_index(drop=True)

    ist_dt = work["timestamp"].dt.tz_convert(IST)
    hour = ist_dt.dt.hour + ist_dt.dt.minute / 60.0
    dow = ist_dt.dt.dayofweek
    month = ist_dt.dt.month

    work["region_idx"] = work["region"].map(REGION_TO_INDEX).fillna(0).astype(int)
    work["hour_of_day"] = ist_dt.dt.hour.astype(int)
    work["ist_hour_sin"] = np.sin(2.0 * np.pi * hour / 24.0)
    work["ist_hour_cos"] = np.cos(2.0 * np.pi * hour / 24.0)
    work["day_of_week"] = dow.astype(int)
    work["dow_sin"] = np.sin(2.0 * np.pi * dow / 7.0)
    work["dow_cos"] = np.cos(2.0 * np.pi * dow / 7.0)
    work["month"] = month.astype(int)
    work["month_sin"] = np.sin(2.0 * np.pi * (month - 1) / 12.0)
    work["month_cos"] = np.cos(2.0 * np.pi * (month - 1) / 12.0)
    work["is_weekend"] = (dow >= 5).astype(int)
    work["is_holiday"] = is_india_holiday(ist_dt)

    denom = np.maximum(work["generation_mw"].to_numpy(), 1.0)
    re_mw = work["renewable_generation_mw"].to_numpy()
    work["renewable_pct"] = np.clip(100.0 * re_mw / denom, 0.0, 100.0)
    work["thermal_share_pct"] = np.clip(
        100.0 * (work["coal_mw"].to_numpy() + work["gas_mw"].to_numpy()) / denom,
        0.0,
        100.0,
    )
    work["solar_share_pct"] = np.clip(100.0 * work["solar_mw"].to_numpy() / denom, 0.0, 100.0)
    work["wind_share_pct"] = np.clip(100.0 * work["wind_mw"].to_numpy() / denom, 0.0, 100.0)

    c_grp = work.groupby("region")["carbon_intensity"]
    work["carbon_lag_1h"] = c_grp.shift(1)
    work["carbon_lag_2h"] = c_grp.shift(2)
    work["carbon_lag_3h"] = c_grp.shift(3)
    work["carbon_lag_6h"] = c_grp.shift(6)
    work["carbon_lag_12h"] = c_grp.shift(12)
    work["carbon_lag_24h"] = c_grp.shift(24)
    work["carbon_rolling_mean_6h"] = c_grp.transform(
        lambda s: s.shift(1).rolling(6, min_periods=1).mean()
    )
    work["carbon_rolling_std_6h"] = (
        c_grp.transform(lambda s: s.shift(1).rolling(6, min_periods=1).std()).fillna(0.0)
    )
    work["carbon_rolling_mean_24h"] = c_grp.transform(
        lambda s: s.shift(1).rolling(24, min_periods=1).mean()
    )

    d_grp = work.groupby("region")["demand_mw"]
    work["demand_lag_1h"] = d_grp.shift(1)
    work["demand_lag_24h"] = d_grp.shift(24)
    work["demand_rolling_mean_6h"] = d_grp.transform(
        lambda s: s.shift(1).rolling(6, min_periods=1).mean()
    )

    required_lags = ["carbon_lag_1h", "carbon_lag_2h", "carbon_lag_24h", "demand_lag_24h"]
    work = work.dropna(subset=required_lags).reset_index(drop=True)
    return work
