from __future__ import annotations

import threading
import time
from dataclasses import dataclass
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple
from zoneinfo import ZoneInfo

IST_TZ = ZoneInfo("Asia/Kolkata")

# Target Indian states and their true synchronous POSOCO/RLDC grid zones
INDIAN_STATE_COVERAGE: Dict[str, Dict[str, Any]] = {
    "Karnataka": {
        "slug": "karnataka",
        "rldc_zone": "IN-SO",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Maharashtra": {
        "slug": "maharashtra",
        "rldc_zone": "IN-WE",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Tamil Nadu": {
        "slug": "tamil-nadu",
        "rldc_zone": "IN-SO",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Telangana": {
        "slug": "telangana",
        "rldc_zone": "IN-SO",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Andhra Pradesh": {
        "slug": "andhra-pradesh",
        "rldc_zone": "IN-SO",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Gujarat": {
        "slug": "gujarat",
        "rldc_zone": "IN-WE",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Rajasthan": {
        "slug": "rajasthan",
        "rldc_zone": "IN-NO",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Delhi": {
        "slug": "delhi",
        "rldc_zone": "IN-NO",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "Uttar Pradesh": {
        "slug": "uttar-pradesh",
        "rldc_zone": "IN-NO",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
    "West Bengal": {
        "slug": "west-bengal",
        "rldc_zone": "IN-EA",
        "electricity_maps_direct": False,
        "india_energy_atlas_tier": "pro_or_higher",
        "cea_monthly_supported": True,
    },
}

ELECTRICITY_MAPS_INDIA_ZONES: List[str] = ["IN-SO", "IN-WE", "IN-NO", "IN-EA", "IN-NE", "IN"]

STATE_ALIASES: Dict[str, str] = {
    **{k.lower(): k for k in INDIAN_STATE_COVERAGE},
    **{v["slug"].lower(): k for k, v in INDIAN_STATE_COVERAGE.items()},
    "nct of delhi": "Delhi",
    "delhi ncr": "Delhi",
    "ap": "Andhra Pradesh",
    "tn": "Tamil Nadu",
    "ka": "Karnataka",
    "mh": "Maharashtra",
    "gj": "Gujarat",
    "rj": "Rajasthan",
    "up": "Uttar Pradesh",
    "wb": "West Bengal",
    "ts": "Telangana",
}


class RateLimiter:
    """Thread-safe minimum-interval rate limiter for outbound API calls."""

    def __init__(self, min_interval_seconds: float = 0.25) -> None:
        self.min_interval_seconds = max(0.0, min_interval_seconds)
        self._lock = threading.Lock()
        self._last_call = 0.0

    def wait(self) -> None:
        if self.min_interval_seconds <= 0:
            return
        with self._lock:
            now = time.monotonic()
            elapsed = now - self._last_call
            if elapsed < self.min_interval_seconds:
                time.sleep(self.min_interval_seconds - elapsed)
            self._last_call = time.monotonic()


def normalize_timestamp(value: Any, assume_ist_if_naive: bool = True) -> datetime:
    """Parse timestamps into timezone-aware UTC datetimes without losing source precision."""
    if isinstance(value, datetime):
        dt = value
    elif isinstance(value, str):
        raw = value.strip()
        if raw.endswith("Z"):
            raw = raw[:-1] + "+00:00"
        try:
            dt = datetime.fromisoformat(raw)
        except ValueError:
            for fmt in (
                "%Y-%m-%d %H:%M:%S",
                "%Y-%m-%d %H:%M",
                "%Y-%m-%d",
                "%d-%m-%Y",
                "%d/%m/%Y",
                "%b-%Y",
                "%B %Y",
                "%Y-%m",
            ):
                try:
                    dt = datetime.strptime(raw, fmt)
                    break
                except ValueError:
                    continue
            else:
                raise ValueError(f"Unparseable timestamp: {value!r}")
    else:
        raise ValueError(f"Unsupported timestamp type: {type(value)}")

    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=IST_TZ if assume_ist_if_naive else timezone.utc)
    return dt.astimezone(timezone.utc)


def format_ist_timestamp(dt: Optional[datetime]) -> Optional[str]:
    """Format a timezone-aware datetime into Asia/Kolkata ISO-8601 string."""
    if dt is None:
        return None
    aware = dt if dt.tzinfo is not None else dt.replace(tzinfo=timezone.utc)
    return aware.astimezone(IST_TZ).isoformat()


def to_clean_float(value: Any) -> Optional[float]:
    """Convert numeric values safely; return None for missing/NA values without fabricating."""
    if value is None or isinstance(value, bool):
        return None
    if isinstance(value, (int, float)):
        num = float(value)
        return None if num != num else num  # guard NaN
    if isinstance(value, str):
        cleaned = value.strip().replace(",", "")
        if cleaned in ("", "-", "NA", "N/A", "null", "None", "nan", "NaN"):
            return None
        try:
            num = float(cleaned)
            return None if num != num else num
        except ValueError:
            return None
    return None


def canonicalize_region(raw_region: str) -> str:
    """Normalize state/zone names to canonical names where recognized."""
    cleaned = raw_region.strip()
    if cleaned.upper() in ELECTRICITY_MAPS_INDIA_ZONES:
        return cleaned.upper()
    return STATE_ALIASES.get(cleaned.lower(), cleaned)


@dataclass(frozen=True)
class ValidatedElectricityRecord:
    region: str
    timestamp: datetime
    demand_mw: Optional[float]
    generation_mw: Optional[float]
    renewable_generation_mw: Optional[float]
    carbon_intensity: Optional[float]
    source: str
    is_estimated: bool
    data_type: str  # actual | estimated | forecast
    granularity: str  # hourly | daily | monthly


@dataclass(frozen=True)
class ValidatedEnergyMixRecord:
    region: str
    timestamp: datetime
    coal_mw: Optional[float]
    gas_mw: Optional[float]
    hydro_mw: Optional[float]
    solar_mw: Optional[float]
    wind_mw: Optional[float]
    nuclear_mw: Optional[float]
    other_mw: Optional[float]
    source: str
    is_estimated: bool


def validate_electricity_record(payload: Dict[str, Any]) -> Optional[ValidatedElectricityRecord]:
    """Validate and normalize an electricity record. Returns None if invalid or empty."""
    region_raw = str(payload.get("region") or "").strip()
    if not region_raw:
        return None
    region = canonicalize_region(region_raw)

    try:
        ts = normalize_timestamp(payload.get("timestamp"))
    except ValueError:
        return None

    demand_mw = to_clean_float(payload.get("demand_mw"))
    generation_mw = to_clean_float(payload.get("generation_mw"))
    renewable_mw = to_clean_float(payload.get("renewable_generation_mw"))
    carbon = to_clean_float(payload.get("carbon_intensity"))

    # Enforce physical bounds without inventing missing values
    for val in (demand_mw, generation_mw, renewable_mw):
        if val is not None and (val < 0 or val > 1_000_000):
            return None
    if carbon is not None and (carbon < 0 or carbon > 2000):
        return None

    # Must carry at least one real measurement
    if all(v is None for v in (demand_mw, generation_mw, renewable_mw, carbon)):
        return None

    data_type = str(payload.get("data_type") or "actual").lower()
    if data_type not in {"actual", "estimated", "forecast"}:
        data_type = "estimated" if payload.get("is_estimated") else "actual"

    granularity = str(payload.get("granularity") or "hourly").lower()
    if granularity not in {"hourly", "daily", "monthly"}:
        granularity = "hourly"

    return ValidatedElectricityRecord(
        region=region,
        timestamp=ts,
        demand_mw=round(demand_mw, 3) if demand_mw is not None else None,
        generation_mw=round(generation_mw, 3) if generation_mw is not None else None,
        renewable_generation_mw=round(renewable_mw, 3) if renewable_mw is not None else None,
        carbon_intensity=round(carbon, 3) if carbon is not None else None,
        source=str(payload.get("source") or "unknown")[:128],
        is_estimated=bool(payload.get("is_estimated", False)),
        data_type=data_type,
        granularity=granularity,
    )


def validate_energy_mix_record(payload: Dict[str, Any]) -> Optional[ValidatedEnergyMixRecord]:
    """Validate and normalize a fuel-mix record while preserving missing fields as None."""
    region_raw = str(payload.get("region") or "").strip()
    if not region_raw:
        return None
    region = canonicalize_region(region_raw)

    try:
        ts = normalize_timestamp(payload.get("timestamp"))
    except ValueError:
        return None

    fuels = {
        key: to_clean_float(payload.get(key))
        for key in ("coal_mw", "gas_mw", "hydro_mw", "solar_mw", "wind_mw", "nuclear_mw", "other_mw")
    }
    for val in fuels.values():
        if val is not None and (val < 0 or val > 1_000_000):
            return None

    if all(v is None for v in fuels.values()):
        return None

    return ValidatedEnergyMixRecord(
        region=region,
        timestamp=ts,
        coal_mw=round(fuels["coal_mw"], 3) if fuels["coal_mw"] is not None else None,
        gas_mw=round(fuels["gas_mw"], 3) if fuels["gas_mw"] is not None else None,
        hydro_mw=round(fuels["hydro_mw"], 3) if fuels["hydro_mw"] is not None else None,
        solar_mw=round(fuels["solar_mw"], 3) if fuels["solar_mw"] is not None else None,
        wind_mw=round(fuels["wind_mw"], 3) if fuels["wind_mw"] is not None else None,
        nuclear_mw=round(fuels["nuclear_mw"], 3) if fuels["nuclear_mw"] is not None else None,
        other_mw=round(fuels["other_mw"], 3) if fuels["other_mw"] is not None else None,
        source=str(payload.get("source") or "unknown")[:128],
        is_estimated=bool(payload.get("is_estimated", False)),
    )


def deduplicate_electricity_records(
    records: List[ValidatedElectricityRecord],
) -> List[ValidatedElectricityRecord]:
    """Remove duplicate records by (region, timestamp, source, data_type), keeping latest."""
    seen: Dict[Tuple[str, datetime, str, str], ValidatedElectricityRecord] = {}
    for rec in records:
        key = (rec.region, rec.timestamp, rec.source, rec.data_type)
        seen[key] = rec
    return list(seen.values())


def deduplicate_energy_mix_records(
    records: List[ValidatedEnergyMixRecord],
) -> List[ValidatedEnergyMixRecord]:
    """Remove duplicate fuel-mix records by (region, timestamp, source)."""
    seen: Dict[Tuple[str, datetime, str], ValidatedEnergyMixRecord] = {}
    for rec in records:
        key = (rec.region, rec.timestamp, rec.source)
        seen[key] = rec
    return list(seen.values())
