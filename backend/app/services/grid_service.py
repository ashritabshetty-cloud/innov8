from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx
from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.exceptions import ResourceNotFoundError
from app.core.logging import logger
from app.ml.features import GRID_ZONES, IST
from app.ml.forecaster import FALLBACK_SOURCE_LABEL, forecaster
from app.models.electricity_ingestion import DataSource, ElectricityData, EnergyMix
from app.models.carbon_prediction import CarbonPrediction
from app.models.grid_telemetry import GridTelemetry
from app.schemas.common import DataSourceMeta
from app.schemas.forecast import CleanWindowSlot, ForecastPoint, ForecastResponse
from app.schemas.grid import GridHistoryResponse, GridStatusResponse, GridTelemetryPoint, RegionSnapshot

REGION_NAMES: Dict[str, str] = {
    "IN-WE": "Western Grid (MH / GJ / MP)",
    "IN-SO": "Southern Grid (KA / TN / TS / AP)",
    "IN-NO": "Northern Grid (DL / UP / RJ / PB)",
    "IN-EA": "Eastern Grid (WB / OD / JH)",
    "IN-NE": "North-Eastern Grid (AS / ML)",
}


def _classify_carbon_band(carbon: float) -> str:
    if carbon < 360:
        return "very_clean"
    if carbon < 500:
        return "moderate"
    if carbon < 660:
        return "elevated"
    return "carbon_heavy"


def _fetch_live_electricity_maps(zone: str) -> Optional[Dict[str, Any]]:
    settings = get_settings()
    if not settings.ELECTRICITY_MAPS_API_KEY:
        return None
    url = f"{settings.ELECTRICITY_MAPS_BASE_URL.rstrip('/')}/carbon-intensity/latest"
    headers = {"auth-token": settings.ELECTRICITY_MAPS_API_KEY}
    try:
        with httpx.Client(timeout=settings.GRID_API_TIMEOUT_SECONDS) as client:
            resp = client.get(url, params={"zone": zone}, headers=headers)
            if resp.status_code == 200:
                payload = resp.json()
                return payload
            logger.warning("Electricity Maps API returned %s for %s", resp.status_code, zone)
    except Exception as exc:
        logger.warning("Electricity Maps API unavailable for %s: %s", zone, exc)
    return None


def get_current_grid_status(db: Session) -> GridStatusResponse:
    """Return latest regional grid telemetry across all 5 Indian grid zones.

    Priority order:
    1. Latest valid ingested records in `electricity_data` + `energy_mix` (with staleness detection).
    2. Baseline demo fallback dataset (`grid_telemetry`) clearly labelled as Demo/Fallback Mode.
    """
    settings = get_settings()
    snapshots: List[RegionSnapshot] = []
    any_fallback = False
    any_stale = False
    latest_source_name = FALLBACK_SOURCE_LABEL
    latest_source_ts = datetime.now(timezone.utc)

    sources_by_name = {
        ds.name: ds for ds in db.scalars(select(DataSource)).all()
    }

    for zone in GRID_ZONES:
        # 1. Check persisted real ingestion table first
        ingested_row = db.scalar(
            select(ElectricityData)
            .where(
                ElectricityData.region == zone,
                ElectricityData.data_type != "forecast",
                ElectricityData.carbon_intensity.is_not(None),
            )
            .order_by(desc(ElectricityData.timestamp))
            .limit(1)
        )
        ingested_mix = db.scalar(
            select(EnergyMix)
            .where(EnergyMix.region == zone)
            .order_by(desc(EnergyMix.timestamp))
            .limit(1)
        )

        latest_row = db.scalar(
            select(GridTelemetry)
            .where(GridTelemetry.grid_zone == zone)
            .order_by(desc(GridTelemetry.recorded_at))
            .limit(1)
        )

        if ingested_row is not None and ingested_row.carbon_intensity is not None:
            rec_at = (
                ingested_row.timestamp
                if ingested_row.timestamp.tzinfo is not None
                else ingested_row.timestamp.replace(tzinfo=timezone.utc)
            )
            age_min = (datetime.now(timezone.utc) - rec_at).total_seconds() / 60.0
            ds_obj = sources_by_name.get(ingested_row.source)
            row_stale = age_min > settings.STALE_THRESHOLD_MINUTES or (
                ds_obj is not None and ds_obj.status == "error"
            )
            any_stale = any_stale or row_stale

            solar_mw = (ingested_mix.solar_mw if ingested_mix and ingested_mix.solar_mw is not None else 0.0)
            wind_mw = (ingested_mix.wind_mw if ingested_mix and ingested_mix.wind_mw is not None else 0.0)
            hydro_mw = (ingested_mix.hydro_mw if ingested_mix and ingested_mix.hydro_mw is not None else 0.0)
            coal_mw = (ingested_mix.coal_mw if ingested_mix and ingested_mix.coal_mw is not None else 0.0)
            gas_mw = (ingested_mix.gas_mw if ingested_mix and ingested_mix.gas_mw is not None else 0.0)
            nuclear_mw = (ingested_mix.nuclear_mw if ingested_mix and ingested_mix.nuclear_mw is not None else 0.0)

            gen_total = ingested_row.generation_mw or (
                solar_mw + wind_mw + hydro_mw + coal_mw + gas_mw + nuclear_mw
            )
            re_total = ingested_row.renewable_generation_mw or (solar_mw + wind_mw + hydro_mw)
            re_pct = round((100.0 * re_total / gen_total), 2) if gen_total and gen_total > 0 else 0.0

            src_label = (
                f"{ingested_row.source} ({'estimated' if ingested_row.is_estimated else 'actual'})"
            )
            latest_source_name = src_label
            latest_source_ts = rec_at

            snapshots.append(
                RegionSnapshot(
                    grid_zone=zone,
                    region_name=REGION_NAMES[zone],
                    carbon_intensity_gco2_kwh=round(ingested_row.carbon_intensity, 2),
                    renewable_pct=re_pct,
                    solar_mw=solar_mw,
                    wind_mw=wind_mw,
                    hydro_mw=hydro_mw,
                    thermal_mw=coal_mw + gas_mw,
                    nuclear_mw=nuclear_mw,
                    demand_mw=ingested_row.demand_mw or (latest_row.demand_mw if latest_row else 0.0),
                    temperature_c=latest_row.temperature_c if latest_row else 28.0,
                    recorded_at=rec_at,
                    status_band=_classify_carbon_band(ingested_row.carbon_intensity),
                    is_fallback=row_stale,
                    source_name=src_label,
                    source_timestamp=rec_at,
                )
            )
            continue

        if latest_row is None:
            raise ResourceNotFoundError("GridTelemetry", zone)

        any_fallback = any_fallback or latest_row.is_fallback
        latest_source_name = latest_row.source_name
        latest_source_ts = latest_row.source_timestamp
        snapshots.append(
            RegionSnapshot(
                grid_zone=zone,
                region_name=REGION_NAMES[zone],
                carbon_intensity_gco2_kwh=latest_row.carbon_intensity_gco2_kwh,
                renewable_pct=latest_row.renewable_pct,
                solar_mw=latest_row.solar_mw,
                wind_mw=latest_row.wind_mw,
                hydro_mw=latest_row.hydro_mw,
                thermal_mw=latest_row.thermal_mw,
                nuclear_mw=latest_row.nuclear_mw,
                demand_mw=latest_row.demand_mw,
                temperature_c=latest_row.temperature_c,
                recorded_at=latest_row.recorded_at,
                status_band=_classify_carbon_band(latest_row.carbon_intensity_gco2_kwh),
                is_fallback=latest_row.is_fallback,
                source_name=latest_row.source_name,
                source_timestamp=latest_row.source_timestamp,
            )
        )

    if any_stale:
        note = "Stale-data warning: external API failed or exceeded freshness threshold; serving last valid database record."
    elif any_fallback:
        note = "Demo / Baseline Mode: no real external telemetry ingested yet; serving clearly labelled CEA/POSOCO India baseline dataset."
    else:
        note = "Live verified grid telemetry active."

    source_meta = DataSourceMeta(
        is_fallback=any_fallback or any_stale or (len(snapshots) == 0),
        source_name=latest_source_name,
        source_timestamp=latest_source_ts,
        note=note,
    )
    return GridStatusResponse(regions=snapshots, source_meta=source_meta)


def get_grid_history(db: Session, grid_zone: str, hours: int = 48) -> GridHistoryResponse:
    if grid_zone not in GRID_ZONES:
        raise ResourceNotFoundError("GridZone", grid_zone)

    rows = list(
        db.scalars(
            select(GridTelemetry)
            .where(GridTelemetry.grid_zone == grid_zone)
            .order_by(desc(GridTelemetry.recorded_at))
            .limit(hours)
        ).all()
    )
    rows.reverse()

    if not rows:
        raise ResourceNotFoundError("GridTelemetry", grid_zone)

    last = rows[-1]
    return GridHistoryResponse(
        grid_zone=grid_zone,
        points=[GridTelemetryPoint.model_validate(r) for r in rows],
        source_meta=DataSourceMeta(
            is_fallback=last.is_fallback,
            source_name=last.source_name,
            source_timestamp=last.source_timestamp,
            note=(
                "Historical telemetry served from persisted CEA/POSOCO India fallback dataset."
                if last.is_fallback
                else None
            ),
        ),
    )


def get_zone_history_dicts(db: Session, grid_zone: str, limit: int = 48) -> Tuple[List[Dict[str, Any]], bool, str, datetime]:
    rows = list(
        db.scalars(
            select(GridTelemetry)
            .where(GridTelemetry.grid_zone == grid_zone)
            .order_by(desc(GridTelemetry.recorded_at))
            .limit(limit)
        ).all()
    )
    rows.reverse()
    if not rows:
        now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
        return [], True, FALLBACK_SOURCE_LABEL, now

    dicts = [
        {
            "recorded_at": r.recorded_at,
            "carbon_intensity_gco2_kwh": r.carbon_intensity_gco2_kwh,
            "demand_mw": r.demand_mw,
            "temperature_c": r.temperature_c,
            "source_name": r.source_name,
            "source_timestamp": r.source_timestamp,
        }
        for r in rows
    ]
    last = rows[-1]
    return dicts, last.is_fallback, last.source_name, last.source_timestamp


def get_zone_forecast(
    db: Session,
    grid_zone: str,
    horizon_hours: int = 48,
    window_hours: int = 4,
    start_time: Optional[datetime] = None,
) -> ForecastResponse:
    if grid_zone not in GRID_ZONES:
        raise ResourceNotFoundError("GridZone", grid_zone)

    history, is_fallback, source_name, source_ts = get_zone_history_dicts(db, grid_zone, limit=48)
    raw_points = forecaster.forecast_zone(
        grid_zone=grid_zone,
        history_records=history,
        horizon_hours=horizon_hours,
        start_time=start_time,
    )

    points = [ForecastPoint(**p) for p in raw_points]

    # Persist forecast values by zone/model/time so reporting and later comparisons
    # can distinguish predictions from measured electricity telemetry.
    if points:
        existing = list(db.scalars(
            select(CarbonPrediction).where(
                CarbonPrediction.grid_zone == grid_zone,
                CarbonPrediction.predicted_at >= points[0].forecast_at,
                CarbonPrediction.predicted_at <= points[-1].forecast_at,
            )
        ).all())

        def utc_key(value: datetime) -> str:
            stamp = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value.astimezone(timezone.utc)
            return stamp.isoformat()

        existing_map = {(utc_key(r.predicted_at), r.model_name): r for r in existing}
        for point in points:
            key = (utc_key(point.forecast_at), point.model_name)
            row = existing_map.get(key)
            if row is None:
                row = CarbonPrediction(grid_zone=grid_zone, predicted_at=point.forecast_at,
                    model_name=point.model_name, source_timestamp=point.source_timestamp,
                    predicted_carbon_gco2_kwh=point.predicted_carbon_gco2_kwh,
                    confidence_low=point.confidence_low, confidence_high=point.confidence_high,
                    renewable_pct=point.estimated_renewable_pct, source_name=point.source_name)
                db.add(row)
            else:
                row.source_timestamp = point.source_timestamp
                row.predicted_carbon_gco2_kwh = point.predicted_carbon_gco2_kwh
                row.confidence_low = point.confidence_low
                row.confidence_high = point.confidence_high
                row.renewable_pct = point.estimated_renewable_pct
                row.source_name = point.source_name
        db.commit()

    # Identify top 3 cleanest contiguous windows of length `window_hours`
    windows: List[CleanWindowSlot] = []
    if len(points) >= window_hours:
        candidates = []
        for idx in range(len(points) - window_hours + 1):
            slice_pts = points[idx : idx + window_hours]
            avg_c = sum(p.predicted_carbon_gco2_kwh for p in slice_pts) / window_hours
            min_c = min(p.predicted_carbon_gco2_kwh for p in slice_pts)
            avg_re = sum(p.estimated_renewable_pct for p in slice_pts) / window_hours
            start_dt = slice_pts[0].forecast_at
            end_dt = slice_pts[-1].forecast_at + timedelta(hours=1)
            candidates.append((avg_c, idx, start_dt, end_dt, min_c, avg_re))

        candidates.sort(key=lambda item: item[0])
        chosen_indices: List[int] = []
        for avg_c, idx, start_dt, end_dt, min_c, avg_re in candidates:
            # Prefer non-overlapping cleanest windows
            if any(abs(idx - ci) < window_hours for ci in chosen_indices):
                continue
            chosen_indices.append(idx)
            s_ist = start_dt.astimezone(IST).strftime("%d %b %H:%M")
            e_ist = end_dt.astimezone(IST).strftime("%H:%M IST")
            windows.append(
                CleanWindowSlot(
                    grid_zone=grid_zone,
                    start_at=start_dt,
                    end_at=end_dt,
                    ist_range=f"{s_ist} - {e_ist}",
                    avg_carbon_gco2_kwh=round(avg_c, 2),
                    min_carbon_gco2_kwh=round(min_c, 2),
                    avg_renewable_pct=round(avg_re, 1),
                )
            )
            if len(windows) >= 3:
                break

    return ForecastResponse(
        grid_zone=grid_zone,
        horizon_hours=horizon_hours,
        points=points,
        cleanest_windows=windows,
        model_metadata=forecaster.get_metadata(),
        source_meta=DataSourceMeta(
            is_fallback=is_fallback,
            source_name=source_name,
            source_timestamp=source_ts,
            note=(
                "Forecast anchored to persisted CEA/POSOCO India fallback telemetry."
                if is_fallback
                else None
            ),
        ),
    )
