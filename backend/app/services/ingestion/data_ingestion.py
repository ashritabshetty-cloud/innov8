from __future__ import annotations

from datetime import datetime, timedelta, timezone
from typing import Any, Dict, List, Optional, Tuple

from sqlalchemy import desc, select
from sqlalchemy.orm import Session

from app.core.config import get_settings
from app.core.logging import logger
from app.models.audit_log import AuditLog
from app.models.electricity_ingestion import DataSource, ElectricityData, EnergyMix
from app.services.ingestion.cea_data_service import (
    ATTRIBUTION as CEA_ATTRIBUTION,
    SOURCE_NAME as CEA_SOURCE,
    CEADataService,
)
from app.services.ingestion.data_validator import (
    ELECTRICITY_MAPS_INDIA_ZONES,
    INDIAN_STATE_COVERAGE,
    ValidatedElectricityRecord,
    ValidatedEnergyMixRecord,
    format_ist_timestamp,
)
from app.services.ingestion.electricity_maps_service import (
    ATTRIBUTION as EM_ATTRIBUTION,
    SOURCE_NAME as EM_SOURCE,
    ElectricityMapsService,
)
from app.services.ingestion.india_energy_service import (
    ATTRIBUTION as IEA_ATTRIBUTION,
    SOURCE_NAME as IEA_SOURCE,
    IndiaEnergyAtlasService,
)

SOURCE_REGISTRY_DEFAULTS: List[Dict[str, str]] = [
    {
        "name": EM_SOURCE,
        "attribution": EM_ATTRIBUTION,
        "update_frequency": "hourly",
    },
    {
        "name": IEA_SOURCE,
        "attribution": IEA_ATTRIBUTION,
        "update_frequency": "hourly",
    },
    {
        "name": CEA_SOURCE,
        "attribution": CEA_ATTRIBUTION,
        "update_frequency": "monthly",
    },
]


def ensure_data_sources_registered(db: Session) -> List[DataSource]:
    """Idempotently register the 3 documented Indian electricity data sources."""
    em = ElectricityMapsService()
    iea = IndiaEnergyAtlasService()
    cea = CEADataService()

    endpoints = {
        EM_SOURCE: em.endpoint_label,
        IEA_SOURCE: iea.endpoint_label,
        CEA_SOURCE: cea.endpoint_label,
    }
    configured = {
        EM_SOURCE: em.is_configured,
        IEA_SOURCE: iea.is_configured,
        CEA_SOURCE: cea.is_configured,
    }

    existing = {ds.name: ds for ds in db.scalars(select(DataSource)).all()}
    changed = False
    for item in SOURCE_REGISTRY_DEFAULTS:
        name = item["name"]
        if name not in existing:
            ds = DataSource(
                name=name,
                endpoint=endpoints[name],
                status="pending" if configured[name] else "unconfigured",
                attribution=item["attribution"],
                update_frequency=item["update_frequency"],
                last_error=None if configured[name] else "API credentials / dataset not configured.",
            )
            db.add(ds)
            existing[name] = ds
            changed = True
        else:
            ds = existing[name]
            ds.endpoint = endpoints[name]
            if not configured[name] and ds.status == "pending":
                ds.status = "unconfigured"
                changed = True

    if changed:
        db.commit()
    return list(db.scalars(select(DataSource).order_by(DataSource.id)).all())


def _upsert_electricity_records(
    db: Session, records: List[ValidatedElectricityRecord]
) -> int:
    inserted_or_updated = 0
    for rec in records:
        existing = db.scalar(
            select(ElectricityData).where(
                ElectricityData.region == rec.region,
                ElectricityData.timestamp == rec.timestamp,
                ElectricityData.source == rec.source,
                ElectricityData.data_type == rec.data_type,
            )
        )
        if existing is None:
            db.add(
                ElectricityData(
                    region=rec.region,
                    timestamp=rec.timestamp,
                    demand_mw=rec.demand_mw,
                    generation_mw=rec.generation_mw,
                    renewable_generation_mw=rec.renewable_generation_mw,
                    carbon_intensity=rec.carbon_intensity,
                    source=rec.source,
                    is_estimated=rec.is_estimated,
                    data_type=rec.data_type,
                    granularity=rec.granularity,
                )
            )
            inserted_or_updated += 1
        else:
            existing.demand_mw = rec.demand_mw if rec.demand_mw is not None else existing.demand_mw
            existing.generation_mw = (
                rec.generation_mw if rec.generation_mw is not None else existing.generation_mw
            )
            existing.renewable_generation_mw = (
                rec.renewable_generation_mw
                if rec.renewable_generation_mw is not None
                else existing.renewable_generation_mw
            )
            existing.carbon_intensity = (
                rec.carbon_intensity
                if rec.carbon_intensity is not None
                else existing.carbon_intensity
            )
            existing.is_estimated = rec.is_estimated
            existing.granularity = rec.granularity
            inserted_or_updated += 1
    return inserted_or_updated


def _upsert_energy_mix_records(
    db: Session, records: List[ValidatedEnergyMixRecord]
) -> int:
    inserted_or_updated = 0
    for rec in records:
        existing = db.scalar(
            select(EnergyMix).where(
                EnergyMix.region == rec.region,
                EnergyMix.timestamp == rec.timestamp,
                EnergyMix.source == rec.source,
            )
        )
        if existing is None:
            db.add(
                EnergyMix(
                    region=rec.region,
                    timestamp=rec.timestamp,
                    coal_mw=rec.coal_mw,
                    gas_mw=rec.gas_mw,
                    hydro_mw=rec.hydro_mw,
                    solar_mw=rec.solar_mw,
                    wind_mw=rec.wind_mw,
                    nuclear_mw=rec.nuclear_mw,
                    other_mw=rec.other_mw,
                    source=rec.source,
                    is_estimated=rec.is_estimated,
                )
            )
            inserted_or_updated += 1
        else:
            for field in (
                "coal_mw",
                "gas_mw",
                "hydro_mw",
                "solar_mw",
                "wind_mw",
                "nuclear_mw",
                "other_mw",
            ):
                val = getattr(rec, field)
                if val is not None:
                    setattr(existing, field, val)
            existing.is_estimated = rec.is_estimated
            inserted_or_updated += 1
    return inserted_or_updated


def run_ingestion_pipeline(
    db: Session,
    source_filter: Optional[str] = None,
    electricity_maps_service: Optional[ElectricityMapsService] = None,
    india_energy_service: Optional[IndiaEnergyAtlasService] = None,
    cea_service: Optional[CEADataService] = None,
) -> Dict[str, Any]:
    """Run real ingestion across all configured sources, persist records, and update DataSource."""
    ensure_data_sources_registered(db)
    now = datetime.now(timezone.utc)

    services: List[Tuple[str, Any]] = [
        (EM_SOURCE, electricity_maps_service or ElectricityMapsService()),
        (IEA_SOURCE, india_energy_service or IndiaEnergyAtlasService()),
        (CEA_SOURCE, cea_service or CEADataService()),
    ]
    if source_filter and source_filter != "ALL":
        services = [(name, svc) for name, svc in services if name == source_filter]

    summary: Dict[str, Any] = {
        "synced_at": now.isoformat(),
        "synced_at_ist": format_ist_timestamp(now),
        "sources": {},
        "total_electricity_records": 0,
        "total_energy_mix_records": 0,
    }

    for source_name, service in services:
        ds = db.scalar(select(DataSource).where(DataSource.name == source_name))
        if ds is None:
            continue

        if not service.is_configured:
            ds.status = "unconfigured"
            ds.last_error = f"{source_name} credentials/resources not configured."
            summary["sources"][source_name] = {
                "status": "unconfigured",
                "electricity_records": 0,
                "energy_mix_records": 0,
                "errors": [ds.last_error],
            }
            continue

        try:
            elec_recs, mix_recs, errors = service.fetch_all()
            elec_count = _upsert_electricity_records(db, elec_recs)
            mix_count = _upsert_energy_mix_records(db, mix_recs)

            if elec_count > 0 or mix_count > 0:
                ds.last_successful_sync = now
                ds.status = "degraded" if errors else "active"
                ds.last_error = "; ".join(errors)[:1000] if errors else None
            else:
                ds.status = "error" if errors else "degraded"
                ds.last_error = (
                    "; ".join(errors)[:1000]
                    if errors
                    else "API returned zero valid records."
                )

            summary["total_electricity_records"] += elec_count
            summary["total_energy_mix_records"] += mix_count
            summary["sources"][source_name] = {
                "status": ds.status,
                "electricity_records": elec_count,
                "energy_mix_records": mix_count,
                "errors": errors,
            }
        except Exception as exc:
            logger.warning("Ingestion error for %s: %s", source_name, exc)
            ds.status = "error"
            ds.last_error = str(exc)[:1000]
            summary["sources"][source_name] = {
                "status": "error",
                "electricity_records": 0,
                "energy_mix_records": 0,
                "errors": [str(exc)],
            }

    db.add(
        AuditLog(
            event_type="DATA_INGESTION_SYNC",
            entity_type="data_source",
            entity_id=source_filter or "ALL",
            message=(
                f"Ingestion sync processed {summary['total_electricity_records']} electricity rows "
                f"and {summary['total_energy_mix_records']} energy mix rows."
            ),
            details_json=summary["sources"],
        )
    )
    db.commit()
    return summary


def get_electricity_snapshot(
    db: Session,
    region: Optional[str] = None,
    limit: int = 100,
) -> Dict[str, Any]:
    """Query persisted real electricity data and compute explicit live/stale/demo status."""
    settings = get_settings()
    sources = ensure_data_sources_registered(db)

    stmt = select(ElectricityData).order_by(desc(ElectricityData.timestamp))
    if region and region != "ALL":
        stmt = stmt.where(ElectricityData.region == region)
    rows = list(db.scalars(stmt.limit(limit)).all())

    mix_stmt = select(EnergyMix).order_by(desc(EnergyMix.timestamp))
    if region and region != "ALL":
        mix_stmt = mix_stmt.where(EnergyMix.region == region)
    mix_rows = list(db.scalars(mix_stmt.limit(limit)).all())

    if not rows:
        return {
            "mode": "demo",
            "is_stale": False,
            "stale_reason": "No real external electricity records ingested yet. Configure API keys or CEA CSVs to switch out of demo mode.",
            "last_updated": None,
            "last_updated_ist": None,
            "records": [],
            "energy_mix": [],
            "sources": sources,
        }

    now = datetime.now(timezone.utc)
    latest_ts = max(
        (r.timestamp if r.timestamp.tzinfo else r.timestamp.replace(tzinfo=timezone.utc))
        for r in rows
    )
    age_minutes = (now - latest_ts).total_seconds() / 60.0
    any_error_with_stale = any(s.status in ("error", "degraded") for s in sources)
    hourly_rows = [r for r in rows if r.granularity == "hourly"]
    is_stale = False
    stale_reason: Optional[str] = None

    if hourly_rows and age_minutes > settings.STALE_THRESHOLD_MINUTES:
        is_stale = True
        stale_reason = (
            f"Serving last valid database record from {format_ist_timestamp(latest_ts)} "
            f"({int(age_minutes)} min old; threshold {settings.STALE_THRESHOLD_MINUTES} min)."
        )
    elif any_error_with_stale and any(s.last_successful_sync for s in sources):
        errored = [s.name for s in sources if s.status == "error"]
        if errored:
            is_stale = True
            stale_reason = (
                f"External source(s) {', '.join(errored)} failed on last sync; "
                f"serving last valid database record from {format_ist_timestamp(latest_ts)}."
            )

    mode = "stale_cache" if is_stale else "live"
    return {
        "mode": mode,
        "is_stale": is_stale,
        "stale_reason": stale_reason,
        "last_updated": latest_ts,
        "last_updated_ist": format_ist_timestamp(latest_ts),
        "records": rows,
        "energy_mix": mix_rows,
        "sources": sources,
    }


def get_india_coverage_matrix() -> Dict[str, Any]:
    """Return exact source coverage across the 10 target Indian states and 5 RLDC zones."""
    return {
        "states": [
            {"state": state, **meta} for state, meta in INDIAN_STATE_COVERAGE.items()
        ],
        "rldc_zones": ELECTRICITY_MAPS_INDIA_ZONES,
        "note": (
            "Electricity Maps provides regional RLDC-level coverage (IN-SO, IN-WE, IN-NO, IN-EA, IN-NE, IN). "
            "State-level metrics come strictly from CEA (data.gov.in / CSV) and India Energy Atlas state tiers."
        ),
    }
