from __future__ import annotations

import time
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings
from app.core.logging import logger
from app.services.ingestion.data_validator import (
    ELECTRICITY_MAPS_INDIA_ZONES,
    RateLimiter,
    ValidatedElectricityRecord,
    ValidatedEnergyMixRecord,
    deduplicate_electricity_records,
    deduplicate_energy_mix_records,
    to_clean_float,
    validate_electricity_record,
    validate_energy_mix_record,
)

SOURCE_NAME = "electricity_maps"
ATTRIBUTION = "Electricity Maps API (https://app.electricitymaps.com)"


class ElectricityMapsService:
    """Client for Electricity Maps v3/v4 REST endpoints across India RLDC zones."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        timeout_seconds: Optional[float] = None,
        min_interval_seconds: float = 0.25,
        max_retries: int = 3,
    ) -> None:
        settings = get_settings()
        self.api_key = (api_key if api_key is not None else settings.ELECTRICITY_MAPS_API_KEY).strip()
        self.base_url = (base_url or settings.ELECTRICITY_MAPS_BASE_URL).rstrip("/")
        self.timeout_seconds = timeout_seconds or settings.GRID_API_TIMEOUT_SECONDS
        self.rate_limiter = RateLimiter(min_interval_seconds=min_interval_seconds)
        self.max_retries = max_retries

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    @property
    def endpoint_label(self) -> str:
        return f"{self.base_url}/carbon-intensity/latest"

    def _get_json(
        self,
        client: httpx.Client,
        url: str,
        params: Optional[Dict[str, Any]] = None,
    ) -> Optional[Dict[str, Any]]:
        headers = {"auth-token": self.api_key}
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            self.rate_limiter.wait()
            try:
                resp = client.get(url, params=params, headers=headers)
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code in (401, 403, 404):
                    raise RuntimeError(
                        f"Electricity Maps HTTP {resp.status_code} for {url}: {resp.text[:200]}"
                    )
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_exc = RuntimeError(
                        f"Electricity Maps transient HTTP {resp.status_code}"
                    )
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise RuntimeError(f"Electricity Maps HTTP {resp.status_code}: {resp.text[:200]}")
            except httpx.HTTPError as exc:
                last_exc = exc
                time.sleep(0.5 * (2**attempt))
        if last_exc:
            raise last_exc
        return None

    def _forecast_url(self) -> str:
        if self.base_url.endswith("/v3"):
            return self.base_url[:-3] + "/v4/carbon-intensity/forecast"
        return f"{self.base_url}/carbon-intensity/forecast"

    def _parse_power_breakdown(
        self,
        zone: str,
        payload: Dict[str, Any],
    ) -> Tuple[Optional[ValidatedEnergyMixRecord], Optional[float], Optional[float]]:
        breakdown = payload.get("powerProductionBreakdown") or payload.get(
            "powerConsumptionBreakdown"
        )
        ts = payload.get("datetime") or payload.get("updatedAt")
        if not isinstance(breakdown, dict) or not ts:
            return None, None, None

        coal = to_clean_float(breakdown.get("coal"))
        gas = to_clean_float(breakdown.get("gas"))
        hydro = to_clean_float(breakdown.get("hydro"))
        solar = to_clean_float(breakdown.get("solar"))
        wind = to_clean_float(breakdown.get("wind"))
        nuclear = to_clean_float(breakdown.get("nuclear"))
        oil = to_clean_float(breakdown.get("oil")) or 0.0
        biomass = to_clean_float(breakdown.get("biomass")) or 0.0
        geothermal = to_clean_float(breakdown.get("geothermal")) or 0.0
        unknown = to_clean_float(breakdown.get("unknown")) or 0.0
        has_other = any(
            breakdown.get(k) is not None for k in ("oil", "biomass", "geothermal", "unknown")
        )
        other = (oil + biomass + geothermal + unknown) if has_other else None

        mix_rec = validate_energy_mix_record(
            {
                "region": zone,
                "timestamp": ts,
                "coal_mw": coal,
                "gas_mw": gas,
                "hydro_mw": hydro,
                "solar_mw": solar,
                "wind_mw": wind,
                "nuclear_mw": nuclear,
                "other_mw": other,
                "source": SOURCE_NAME,
                "is_estimated": bool(payload.get("isEstimated", False)),
            }
        )

        total_gen = to_clean_float(payload.get("powerProductionTotal"))
        if total_gen is None:
            present = [v for v in (coal, gas, hydro, solar, wind, nuclear, other) if v is not None]
            total_gen = sum(present) if present else None

        re_parts = [v for v in (solar, wind, hydro, to_clean_float(breakdown.get("geothermal"))) if v is not None]
        renewable_gen = sum(re_parts) if re_parts else None
        if renewable_gen is None and total_gen is not None:
            re_pct = to_clean_float(payload.get("renewablePercentage"))
            if re_pct is not None:
                renewable_gen = round(total_gen * re_pct / 100.0, 3)

        return mix_rec, total_gen, renewable_gen

    def fetch_all(
        self,
        zones: Optional[List[str]] = None,
        include_history: bool = True,
        include_forecast: bool = True,
    ) -> Tuple[List[ValidatedElectricityRecord], List[ValidatedEnergyMixRecord], List[str]]:
        """Fetch latest, historical, and forecast telemetry for India zones."""
        if not self.is_configured:
            return [], [], ["ELECTRICITY_MAPS_API_KEY is not configured."]

        target_zones = zones or ELECTRICITY_MAPS_INDIA_ZONES
        elec_records: List[ValidatedElectricityRecord] = []
        mix_records: List[ValidatedEnergyMixRecord] = []
        errors: List[str] = []

        with httpx.Client(timeout=self.timeout_seconds) as client:
            for zone in target_zones:
                latest_mix_gen: Optional[float] = None
                latest_mix_re: Optional[float] = None
                latest_ts: Optional[str] = None

                # 1. Power Breakdown Latest
                try:
                    pb_latest = self._get_json(
                        client,
                        f"{self.base_url}/power-breakdown/latest",
                        params={"zone": zone},
                    )
                    if pb_latest:
                        mix_rec, gen_mw, re_mw = self._parse_power_breakdown(zone, pb_latest)
                        if mix_rec:
                            mix_records.append(mix_rec)
                        latest_mix_gen = gen_mw
                        latest_mix_re = re_mw
                        latest_ts = pb_latest.get("datetime")
                except Exception as exc:
                    errors.append(f"{zone} power-breakdown/latest: {exc}")

                # 2. Carbon Intensity Latest
                try:
                    ci_latest = self._get_json(
                        client,
                        f"{self.base_url}/carbon-intensity/latest",
                        params={"zone": zone},
                    )
                    if ci_latest and "carbonIntensity" in ci_latest:
                        is_est = bool(ci_latest.get("isEstimated", False))
                        rec = validate_electricity_record(
                            {
                                "region": zone,
                                "timestamp": ci_latest.get("datetime") or latest_ts,
                                "demand_mw": to_clean_float(ci_latest.get("powerConsumptionTotal")),
                                "generation_mw": latest_mix_gen,
                                "renewable_generation_mw": latest_mix_re,
                                "carbon_intensity": ci_latest.get("carbonIntensity"),
                                "source": SOURCE_NAME,
                                "is_estimated": is_est,
                                "data_type": "estimated" if is_est else "actual",
                                "granularity": "hourly",
                            }
                        )
                        if rec:
                            elec_records.append(rec)
                except Exception as exc:
                    errors.append(f"{zone} carbon-intensity/latest: {exc}")

                # 3. Carbon Intensity History
                if include_history:
                    try:
                        ci_hist = self._get_json(
                            client,
                            f"{self.base_url}/carbon-intensity/history",
                            params={"zone": zone, "temporalGranularity": "hourly"},
                        )
                        for item in (ci_hist or {}).get("history", []):
                            is_est = bool(item.get("isEstimated", False))
                            rec = validate_electricity_record(
                                {
                                    "region": zone,
                                    "timestamp": item.get("datetime"),
                                    "carbon_intensity": item.get("carbonIntensity"),
                                    "source": SOURCE_NAME,
                                    "is_estimated": is_est,
                                    "data_type": "estimated" if is_est else "actual",
                                    "granularity": "hourly",
                                }
                            )
                            if rec:
                                elec_records.append(rec)
                    except Exception as exc:
                        errors.append(f"{zone} carbon-intensity/history: {exc}")

                # 4. Carbon Intensity Forecast
                if include_forecast:
                    try:
                        fc_data = self._get_json(
                            client,
                            self._forecast_url(),
                            params={"zone": zone, "horizonHours": 24, "temporalGranularity": "hourly"},
                        )
                        for item in (fc_data or {}).get("forecast", []):
                            rec = validate_electricity_record(
                                {
                                    "region": zone,
                                    "timestamp": item.get("datetime"),
                                    "carbon_intensity": item.get("carbonIntensity"),
                                    "source": SOURCE_NAME,
                                    "is_estimated": True,
                                    "data_type": "forecast",
                                    "granularity": "hourly",
                                }
                            )
                            if rec:
                                elec_records.append(rec)
                    except Exception as exc:
                        logger.debug("Electricity Maps forecast skipped for %s: %s", zone, exc)

        return (
            deduplicate_electricity_records(elec_records),
            deduplicate_energy_mix_records(mix_records),
            errors,
        )
