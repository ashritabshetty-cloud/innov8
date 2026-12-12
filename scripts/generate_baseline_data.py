"""Generate physically grounded India regional electricity grid telemetry dataset.

Models the 5 Indian regional grids (POSOCO / Grid-India & CEA CO2 Baseline v19.0
generation characteristics) across 60 days at hourly resolution (7,200 rows).
This dataset serves both as the ML training corpus and as the clearly labelled
fallback dataset whenever a live grid API key is not configured or unavailable.
"""

from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone
from pathlib import Path
from typing import Dict, List

import numpy as np
import pandas as pd

PROJECT_ROOT = Path(__file__).resolve().parents[1]
RAW_CSV_PATH = PROJECT_ROOT / "data" / "raw" / "india_grid_telemetry.csv"
PROCESSED_CSV_PATH = PROJECT_ROOT / "data" / "processed" / "india_grid_features.csv"

SOURCE_LABEL = "CEA CO2 Baseline v19.0 & POSOCO India Regional Fallback Dataset"

# Regional baseline capacities (MW) and generation characteristics
REGION_PROFILES: Dict[str, Dict[str, float]] = {
    "IN-WE": {
        "base_demand_mw": 56000.0,
        "solar_cap_mw": 24000.0,
        "wind_cap_mw": 14500.0,
        "hydro_base_mw": 3400.0,
        "nuclear_mw": 2400.0,
        "coal_ef_g_kwh": 915.0,
        "base_temp_c": 30.0,
        "cloud_bias": 0.16,
    },
    "IN-SO": {
        "base_demand_mw": 46000.0,
        "solar_cap_mw": 26000.0,
        "wind_cap_mw": 18500.0,
        "hydro_base_mw": 5800.0,
        "nuclear_mw": 3320.0,
        "coal_ef_g_kwh": 885.0,
        "base_temp_c": 28.5,
        "cloud_bias": 0.22,
    },
    "IN-NO": {
        "base_demand_mw": 52000.0,
        "solar_cap_mw": 22500.0,
        "wind_cap_mw": 5200.0,
        "hydro_base_mw": 7900.0,
        "nuclear_mw": 1620.0,
        "coal_ef_g_kwh": 925.0,
        "base_temp_c": 26.0,
        "cloud_bias": 0.14,
    },
    "IN-EA": {
        "base_demand_mw": 27000.0,
        "solar_cap_mw": 2600.0,
        "wind_cap_mw": 400.0,
        "hydro_base_mw": 2800.0,
        "nuclear_mw": 0.0,
        "coal_ef_g_kwh": 945.0,
        "base_temp_c": 29.0,
        "cloud_bias": 0.24,
    },
    "IN-NE": {
        "base_demand_mw": 3900.0,
        "solar_cap_mw": 450.0,
        "wind_cap_mw": 120.0,
        "hydro_base_mw": 2250.0,
        "nuclear_mw": 0.0,
        "coal_ef_g_kwh": 780.0,
        "base_temp_c": 24.0,
        "cloud_bias": 0.30,
    },
}

IST = timezone(timedelta(hours=5, minutes=30))


def build_india_grid_dataset(days: int = 60, anchor_utc: datetime | None = None) -> pd.DataFrame:
    """Create a deterministic hourly time-series dataset for all 5 Indian grid zones."""
    if anchor_utc is None:
        anchor_utc = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

    total_hours = days * 24
    start_utc = anchor_utc - timedelta(hours=total_hours - 1)
    rng = np.random.default_rng(seed=20261210)

    records: List[dict] = []

    for zone_idx, (zone, prof) in enumerate(REGION_PROFILES.items()):
        # Smooth multi-day synoptic weather wave per region
        weather_phase = zone_idx * 1.1
        cloud_noise = rng.normal(0.0, 0.05, size=total_hours)
        wind_noise = rng.normal(0.0, 0.06, size=total_hours)

        for h in range(total_hours):
            ts_utc = start_utc + timedelta(hours=h)
            ts_ist = ts_utc.astimezone(IST)
            ist_hour = ts_ist.hour
            day_of_week = ts_ist.weekday()
            is_weekend = 1 if day_of_week >= 5 else 0

            # Multi-day synoptic weather modulation
            synoptic = 0.5 + 0.5 * math.sin(2.0 * math.pi * h / (24.0 * 4.5) + weather_phase)

            # Solar curve in IST (peaks around 12:30-13:00 IST)
            if 6 <= ist_hour <= 18:
                solar_bell = math.sin(math.pi * (ist_hour - 6.0) / 12.0) ** 1.35
            else:
                solar_bell = 0.0
            cloud_attenuation = max(
                0.28,
                min(1.0, 1.0 - prof["cloud_bias"] * (0.4 + 0.6 * synoptic) + float(cloud_noise[h])),
            )
            solar_mw = round(prof["solar_cap_mw"] * solar_bell * cloud_attenuation, 2)

            # Wind curve: stronger late afternoon / night in South & West India
            diurnal_wind = 0.42 + 0.24 * math.cos(2.0 * math.pi * (ist_hour - 20.0) / 24.0)
            wind_cf = max(0.12, min(0.88, diurnal_wind + 0.14 * synoptic + float(wind_noise[h])))
            wind_mw = round(prof["wind_cap_mw"] * wind_cf, 2)

            # Hydro dispatch ramps up slightly during evening peak (18:00-22:00 IST)
            evening_peak_factor = 1.0 + 0.22 * math.exp(-((ist_hour - 20.0) ** 2) / 6.0)
            hydro_mw = round(prof["hydro_base_mw"] * evening_peak_factor, 2)

            # Regional electricity demand curve (morning + evening peaks, weekend dip)
            morning_ramp = 0.14 * math.exp(-((ist_hour - 10.5) ** 2) / 9.0)
            evening_ramp = 0.22 * math.exp(-((ist_hour - 19.5) ** 2) / 10.0)
            night_trough = -0.15 * math.exp(-((ist_hour - 3.5) ** 2) / 8.0)
            weekend_scale = 0.91 if is_weekend else 1.0
            demand_mw = round(
                prof["base_demand_mw"] * (0.94 + morning_ramp + evening_ramp + night_trough) * weekend_scale,
                2,
            )

            nuclear_mw = prof["nuclear_mw"]
            clean_mw = solar_mw + wind_mw + hydro_mw + nuclear_mw
            thermal_mw = round(max(demand_mw * 0.18, demand_mw - clean_mw), 2)
            total_gen_mw = clean_mw + thermal_mw

            # Lifecycle emission factors (gCO2eq/kWh): Solar ~40, Wind ~12, Hydro ~24, Nuclear ~12
            total_co2_g_per_h = (
                solar_mw * 40.0
                + wind_mw * 12.0
                + hydro_mw * 24.0
                + nuclear_mw * 12.0
                + thermal_mw * prof["coal_ef_g_kwh"]
            )
            carbon_intensity = round(total_co2_g_per_h / max(total_gen_mw, 1.0), 2)
            renewable_pct = round(100.0 * (solar_mw + wind_mw + hydro_mw) / max(total_gen_mw, 1.0), 2)

            temp_c = round(
                prof["base_temp_c"]
                + 5.2 * math.sin(math.pi * max(0.0, min(14.0, ist_hour - 5.0)) / 14.0)
                - 2.1 * synoptic,
                2,
            )

            records.append(
                {
                    "grid_zone": zone,
                    "recorded_at": ts_utc.isoformat(),
                    "carbon_intensity_gco2_kwh": carbon_intensity,
                    "renewable_pct": renewable_pct,
                    "solar_mw": solar_mw,
                    "wind_mw": wind_mw,
                    "hydro_mw": hydro_mw,
                    "thermal_mw": thermal_mw,
                    "nuclear_mw": nuclear_mw,
                    "demand_mw": demand_mw,
                    "temperature_c": temp_c,
                    "is_fallback": True,
                    "source_name": SOURCE_LABEL,
                    "source_timestamp": anchor_utc.isoformat(),
                }
            )

    df = pd.DataFrame(records)
    return df


def save_baseline_datasets(days: int = 60) -> Path:
    RAW_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)
    PROCESSED_CSV_PATH.parent.mkdir(parents=True, exist_ok=True)

    df = build_india_grid_dataset(days=days)
    df.to_csv(RAW_CSV_PATH, index=False)

    # Also build processed feature table for inspection & reproducibility
    import sys

    backend_dir = PROJECT_ROOT / "backend"
    if str(backend_dir) not in sys.path:
        sys.path.insert(0, str(backend_dir))

    from app.ml.features import engineer_grid_features

    feat_df = engineer_grid_features(df)
    feat_df.to_csv(PROCESSED_CSV_PATH, index=False)
    print(f"Generated {len(df)} raw rows -> {RAW_CSV_PATH}")
    print(f"Generated {len(feat_df)} processed feature rows -> {PROCESSED_CSV_PATH}")
    return RAW_CSV_PATH


if __name__ == "__main__":
    save_baseline_datasets()
