from __future__ import annotations

import time
from datetime import datetime, timezone
from typing import Any, Dict, List, Optional, Tuple

import httpx

from app.core.config import get_settings
from app.services.ingestion.data_validator import (
    INDIAN_STATE_COVERAGE,
    RateLimiter,
    ValidatedElectricityRecord,
    ValidatedEnergyMixRecord,
    deduplicate_electricity_records,
    deduplicate_energy_mix_records,
    to_clean_float,
    validate_electricity_record,
    validate_energy_mix_record,
)

SOURCE_NAME = "india_energy_atlas"
ATTRIBUTION = "India Energy Atlas (https://www.energymap.in)"


class IndiaEnergyAtlasService:
    """Client for documented India Energy Atlas (energymap.in) REST API endpoints."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        enable_state_endpoints: Optional[bool] = None,
        timeout_seconds: Optional[float] = None,
        min_interval_seconds: float = 0.3,
        max_retries: int = 3,
    ) -> None:
        settings = get_settings()
        self.api_key = (
            api_key if api_key is not None else settings.INDIA_ENERGY_ATLAS_API_KEY
        ).strip()
        self.base_url = (base_url or settings.INDIA_ENERGY_ATLAS_BASE_URL).rstrip("/")
        self.enable_state_endpoints = (
            enable_state_endpoints
            if enable_state_endpoints is not None
            else settings.INDIA_ENERGY_ATLAS_ENABLE_STATE_ENDPOINTS
        )
        self.timeout_seconds = timeout_seconds or settings.GRID_API_TIMEOUT_SECONDS
        self.rate_limiter = RateLimiter(min_interval_seconds=min_interval_seconds)
        self.max_retries = max_retries

    @property
    def is_configured(self) -> bool:
        return bool(self.api_key)

    @property
    def endpoint_label(self) -> str:
        return f"{self.base_url}/developer/v1/grid/demand/latest"

    def _get_json(self, client: httpx.Client, path: str) -> Dict[str, Any]:
        url = f"{self.base_url}{path}"
        headers = {"X-API-Key": self.api_key}
        last_exc: Optional[Exception] = None
        for attempt in range(self.max_retries):
            self.rate_limiter.wait()
            try:
                resp = client.get(url, headers=headers)
                if resp.status_code == 200:
                    return resp.json()
                if resp.status_code in (401, 403, 404):
                    raise RuntimeError(f"India Energy Atlas HTTP {resp.status_code} on {path}")
                if resp.status_code == 429 or resp.status_code >= 500:
                    last_exc = RuntimeError(f"India Energy Atlas transient HTTP {resp.status_code}")
                    time.sleep(0.5 * (2**attempt))
                    continue
                raise RuntimeError(f"India Energy Atlas HTTP {resp.status_code}: {resp.text[:200]}")
            except httpx.HTTPError as exc:
                last_exc = exc
                time.sleep(0.5 * (2**attempt))
        raise last_exc or RuntimeError(f"Failed calling {path}")

    def check_health(self) -> bool:
        """Check public /api/health endpoint of India Energy Atlas."""
        try:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                resp = client.get(f"{self.base_url}/api/health")
                return resp.status_code == 200
        except Exception:
            return False

    def _extract_mix_and_totals(
        self,
        region: str,
        timestamp: Any,
        payload: Dict[str, Any],
    ) -> Tuple[Optional[ValidatedEnergyMixRecord], Optional[float], Optional[float]]:
        mix_raw = payload.get("fuel_mix") or payload.get("generation_mix") or payload.get("mix")
        if not isinstance(mix_raw, dict):
            return None, to_clean_float(payload.get("generation_mw")), to_clean_float(
                payload.get("renewable_generation_mw")
            )

        coal = to_clean_float(mix_raw.get("coal") or mix_raw.get("coal_mw"))
        gas = to_clean_float(mix_raw.get("gas") or mix_raw.get("gas_mw"))
        hydro = to_clean_float(mix_raw.get("hydro") or mix_raw.get("hydro_mw"))
        solar = to_clean_float(mix_raw.get("solar") or mix_raw.get("solar_mw"))
        wind = to_clean_float(mix_raw.get("wind") or mix_raw.get("wind_mw"))
        nuclear = to_clean_float(mix_raw.get("nuclear") or mix_raw.get("nuclear_mw"))
        other = to_clean_float(mix_raw.get("other") or mix_raw.get("other_mw"))

        mix_rec = validate_energy_mix_record(
            {
                "region": region,
                "timestamp": timestamp,
                "coal_mw": coal,
                "gas_mw": gas,
                "hydro_mw": hydro,
                "solar_mw": solar,
                "wind_mw": wind,
                "nuclear_mw": nuclear,
                "other_mw": other,
                "source": SOURCE_NAME,
                "is_estimated": True,
            }
        )
        parts = [v for v in (coal, gas, hydro, solar, wind, nuclear, other) if v is not None]
        gen_total = sum(parts) if parts else to_clean_float(payload.get("generation_mw"))
        re_parts = [v for v in (solar, wind, hydro) if v is not None]
        re_total = sum(re_parts) if re_parts else to_clean_float(
            payload.get("renewable_generation_mw")
        )
        return mix_rec, gen_total, re_total

    def fetch_all(
        self,
        states: Optional[List[str]] = None,
    ) -> Tuple[List[ValidatedElectricityRecord], List[ValidatedEnergyMixRecord], List[str]]:
        """Fetch latest national and (if tier allows) state demand/carbon telemetry."""
        if not self.is_configured:
            return [], [], ["INDIA_ENERGY_ATLAS_API_KEY is not configured."]

        elec_records: List[ValidatedElectricityRecord] = []
        mix_records: List[ValidatedEnergyMixRecord] = []
        errors: List[str] = []

        with httpx.Client(timeout=self.timeout_seconds) as client:
            demand_by_state: Dict[str, float] = {}
            demand_ts: Optional[str] = None

            # 1. Latest National & State Demand
            try:
                demand_payload = self._get_json(client, "/developer/v1/grid/demand/latest")
                demand_ts = (
                    demand_payload.get("timestamp")
                    or demand_payload.get("datetime")
                    or demand_payload.get("updated_at")
                )
                if demand_ts is None:
                    demand_ts = datetime.now(timezone.utc).isoformat()

                national_demand = to_clean_float(demand_payload.get("demand_mw"))
                mix_rec, gen_mw, re_mw = self._extract_mix_and_totals(
                    "IN", demand_ts, demand_payload
                )
                if mix_rec:
                    mix_records.append(mix_rec)

                if national_demand is not None:
                    rec = validate_electricity_record(
                        {
                            "region": "IN",
                            "timestamp": demand_ts,
                            "demand_mw": national_demand,
                            "generation_mw": gen_mw,
                            "renewable_generation_mw": re_mw,
                            "source": SOURCE_NAME,
                            "is_estimated": False,
                            "data_type": "actual",
                            "granularity": "hourly",
                        }
                    )
                    if rec:
                        elec_records.append(rec)

                # Extract state-wise demand if returned by endpoint
                state_map = demand_payload.get("states") or demand_payload.get("state_demand")
                if isinstance(state_map, dict):
                    for st_key, st_val in state_map.items():
                        val_mw = (
                            to_clean_float(st_val.get("demand_mw"))
                            if isinstance(st_val, dict)
                            else to_clean_float(st_val)
                        )
                        if val_mw is not None:
                            demand_by_state[st_key.lower()] = val_mw
                            st_rec = validate_electricity_record(
                                {
                                    "region": st_key,
                                    "timestamp": demand_ts,
                                    "demand_mw": val_mw,
                                    "source": SOURCE_NAME,
                                    "is_estimated": True,
                                    "data_type": "estimated",
                                    "granularity": "hourly",
                                }
                            )
                            if st_rec:
                                elec_records.append(st_rec)
            except Exception as exc:
                errors.append(f"grid/demand/latest: {exc}")

            # 2. Latest National Carbon Intensity (modelled from demand + CEA factors)
            try:
                ci_payload = self._get_json(client, "/developer/v1/carbon-intensity/latest")
                ci_ts = (
                    ci_payload.get("timestamp")
                    or ci_payload.get("datetime")
                    or demand_ts
                    or datetime.now(timezone.utc).isoformat()
                )
                ci_val = to_clean_float(
                    ci_payload.get("carbon_intensity")
                    or ci_payload.get("carbon_intensity_gco2_kwh")
                    or ci_payload.get("average_intensity")
                )
                mix_rec, gen_mw, re_mw = self._extract_mix_and_totals("IN", ci_ts, ci_payload)
                if mix_rec:
                    mix_records.append(mix_rec)
                if ci_val is not None:
                    rec = validate_electricity_record(
                        {
                            "region": "IN",
                            "timestamp": ci_ts,
                            "demand_mw": to_clean_float(ci_payload.get("demand_mw")),
                            "generation_mw": gen_mw,
                            "renewable_generation_mw": re_mw,
                            "carbon_intensity": ci_val,
                            "source": SOURCE_NAME,
                            "is_estimated": True,  # Atlas carbon intensity is model-derived
                            "data_type": "estimated",
                            "granularity": "hourly",
                        }
                    )
                    if rec:
                        elec_records.append(rec)
            except Exception as exc:
                errors.append(f"carbon-intensity/latest: {exc}")

            # 3. Optional State-level endpoints (Pro / Institutional / Enterprise tiers)
            if self.enable_state_endpoints:
                target_states = states or list(INDIAN_STATE_COVERAGE.keys())
                for state_name in target_states:
                    meta = INDIAN_STATE_COVERAGE.get(state_name)
                    slug = meta["slug"] if meta else state_name.lower().replace(" ", "-")
                    try:
                        st_payload = self._get_json(
                            client, f"/v1/carbon-intensity/latest/{slug}"
                        )
                        st_ts = (
                            st_payload.get("timestamp")
                            or st_payload.get("datetime")
                            or demand_ts
                            or datetime.now(timezone.utc).isoformat()
                        )
                        ci_val = to_clean_float(
                            st_payload.get("carbon_intensity")
                            or st_payload.get("carbon_intensity_gco2_kwh")
                        )
                        mix_rec, gen_mw, re_mw = self._extract_mix_and_totals(
                            state_name, st_ts, st_payload
                        )
                        if mix_rec:
                            mix_records.append(mix_rec)
                        st_demand = to_clean_float(st_payload.get("demand_mw")) or demand_by_state.get(
                            slug
                        )
                        rec = validate_electricity_record(
                            {
                                "region": state_name,
                                "timestamp": st_ts,
                                "demand_mw": st_demand,
                                "generation_mw": gen_mw,
                                "renewable_generation_mw": re_mw,
                                "carbon_intensity": ci_val,
                                "source": SOURCE_NAME,
                                "is_estimated": True,
                                "data_type": "estimated",
                                "granularity": "hourly",
                            }
                        )
                        if rec:
                            elec_records.append(rec)
                    except Exception as exc:
                        errors.append(f"state {state_name}: {exc}")

        return (
            deduplicate_electricity_records(elec_records),
            deduplicate_energy_mix_records(mix_records),
            errors,
        )
