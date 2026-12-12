from __future__ import annotations

import time
from pathlib import Path
from typing import Any, Dict, List, Optional, Tuple

import httpx
import pandas as pd

from app.core.config import get_settings
from app.services.ingestion.data_validator import (
    RateLimiter,
    ValidatedElectricityRecord,
    ValidatedEnergyMixRecord,
    canonicalize_region,
    deduplicate_electricity_records,
    deduplicate_energy_mix_records,
    to_clean_float,
    validate_electricity_record,
    validate_energy_mix_record,
)

SOURCE_NAME = "cea_data_gov_in"
ATTRIBUTION = "Central Electricity Authority (CEA) via Open Government Data Platform India (data.gov.in)"

# CEA default emission intensity factors (gCO2/kWh) applied only when deriving estimated CO2
CEA_THERMAL_EF = 980.0
CEA_GAS_EF = 490.0


class CEADataService:
    """Ingests CEA monthly generation, capacity, and renewable stats via data.gov.in API & CSV."""

    def __init__(
        self,
        api_key: Optional[str] = None,
        base_url: Optional[str] = None,
        resource_ids: Optional[List[str]] = None,
        csv_dir: Optional[Path] = None,
        timeout_seconds: Optional[float] = None,
        min_interval_seconds: float = 0.35,
        max_retries: int = 3,
    ) -> None:
        settings = get_settings()
        self.api_key = (api_key if api_key is not None else settings.DATA_GOV_IN_API_KEY).strip()
        self.base_url = (base_url or settings.DATA_GOV_IN_BASE_URL).rstrip("/")
        if resource_ids is not None:
            self.resource_ids = [r.strip() for r in resource_ids if r.strip()]
        else:
            self.resource_ids = [
                r.strip()
                for r in (
                    settings.CEA_GENERATION_RESOURCE_ID,
                    settings.CEA_CAPACITY_RESOURCE_ID,
                    settings.CEA_RENEWABLE_RESOURCE_ID,
                )
                if r and r.strip()
            ]
        self.csv_dir = csv_dir or settings.cea_csv_dir_path
        self.timeout_seconds = timeout_seconds or settings.GRID_API_TIMEOUT_SECONDS
        self.rate_limiter = RateLimiter(min_interval_seconds=min_interval_seconds)
        self.max_retries = max_retries

    @property
    def is_configured(self) -> bool:
        has_api = bool(self.api_key and self.resource_ids)
        has_csv = self.csv_dir.exists() and any(self.csv_dir.glob("*.csv"))
        return has_api or has_csv

    @property
    def endpoint_label(self) -> str:
        if self.resource_ids:
            return f"{self.base_url}/{self.resource_ids[0]}"
        return f"{self.base_url}/{{resource_id}}"

    def _fetch_paginated_resource(
        self,
        client: httpx.Client,
        resource_id: str,
        page_limit: int = 100,
        max_pages: int = 20,
    ) -> List[Dict[str, Any]]:
        records: List[Dict[str, Any]] = []
        offset = 0
        url = f"{self.base_url}/{resource_id}"

        for _ in range(max_pages):
            params = {
                "api-key": self.api_key,
                "format": "json",
                "offset": offset,
                "limit": page_limit,
            }
            payload: Optional[Dict[str, Any]] = None
            last_exc: Optional[Exception] = None
            for attempt in range(self.max_retries):
                self.rate_limiter.wait()
                try:
                    resp = client.get(url, params=params)
                    if resp.status_code == 200:
                        payload = resp.json()
                        break
                    if resp.status_code in (401, 403, 404):
                        raise RuntimeError(
                            f"data.gov.in HTTP {resp.status_code} for resource {resource_id}"
                        )
                    if resp.status_code == 429 or resp.status_code >= 500:
                        last_exc = RuntimeError(f"data.gov.in transient HTTP {resp.status_code}")
                        time.sleep(0.5 * (2**attempt))
                        continue
                    raise RuntimeError(f"data.gov.in HTTP {resp.status_code}: {resp.text[:200]}")
                except httpx.HTTPError as exc:
                    last_exc = exc
                    time.sleep(0.5 * (2**attempt))

            if payload is None:
                raise last_exc or RuntimeError(f"Failed fetching CEA resource {resource_id}")

            batch = payload.get("records") or []
            if not isinstance(batch, list) or len(batch) == 0:
                break

            records.extend(batch)
            total = int(payload.get("total") or len(records))
            offset += len(batch)
            if offset >= total or len(batch) < page_limit:
                break

        return records

    @staticmethod
    def _pick(row: Dict[str, Any], candidates: List[str]) -> Any:
        lowered = {str(k).strip().lower(): v for k, v in row.items()}
        for cand in candidates:
            if cand.lower() in lowered and lowered[cand.lower()] not in (None, ""):
                return lowered[cand.lower()]
        return None

    def _normalize_row(
        self, row: Dict[str, Any]
    ) -> Tuple[Optional[ValidatedElectricityRecord], Optional[ValidatedEnergyMixRecord]]:
        raw_region = self._pick(
            row, ["state", "state_ut", "state_name", "region", "states_uts", "zone"]
        )
        if not raw_region:
            return None, None
        region = canonicalize_region(str(raw_region))

        raw_ts = self._pick(
            row, ["timestamp", "date", "month_year", "month", "period", "year_month", "year"]
        )
        if not raw_ts:
            return None, None
        ts_str = str(raw_ts).strip()
        if ts_str.isdigit() and len(ts_str) == 4:
            ts_str = f"{ts_str}-01-01"

        coal = to_clean_float(self._pick(row, ["coal_mw", "thermal_coal_mw", "coal", "thermal"]))
        gas = to_clean_float(self._pick(row, ["gas_mw", "gas", "natural_gas"]))
        hydro = to_clean_float(self._pick(row, ["hydro_mw", "hydro", "large_hydro"]))
        solar = to_clean_float(self._pick(row, ["solar_mw", "solar"]))
        wind = to_clean_float(self._pick(row, ["wind_mw", "wind"]))
        nuclear = to_clean_float(self._pick(row, ["nuclear_mw", "nuclear"]))
        other = to_clean_float(
            self._pick(row, ["other_mw", "bio_power", "biomass", "small_hydro", "other"])
        )

        mix_rec = validate_energy_mix_record(
            {
                "region": region,
                "timestamp": ts_str,
                "coal_mw": coal,
                "gas_mw": gas,
                "hydro_mw": hydro,
                "solar_mw": solar,
                "wind_mw": wind,
                "nuclear_mw": nuclear,
                "other_mw": other,
                "source": SOURCE_NAME,
                "is_estimated": False,
            }
        )

        demand_mw = to_clean_float(self._pick(row, ["demand_mw", "peak_demand_mw", "requirement_mw"]))
        gen_mw = to_clean_float(
            self._pick(row, ["generation_mw", "total_generation_mw", "total_installed_mw", "total_mw"])
        )
        re_mw = to_clean_float(
            self._pick(row, ["renewable_generation_mw", "renewable_mw", "total_re_mw"])
        )

        fuel_parts = [v for v in (coal, gas, hydro, solar, wind, nuclear, other) if v is not None]
        if gen_mw is None and fuel_parts:
            gen_mw = sum(fuel_parts)

        re_parts = [v for v in (solar, wind, hydro) if v is not None]
        if re_mw is None and re_parts:
            re_mw = sum(re_parts)

        carbon_intensity = to_clean_float(
            self._pick(row, ["carbon_intensity", "emission_factor_gco2_kwh"])
        )
        is_estimated = False
        if carbon_intensity is None and gen_mw and gen_mw > 0 and (coal is not None or gas is not None):
            carbon_intensity = (
                ((coal or 0.0) * CEA_THERMAL_EF) + ((gas or 0.0) * CEA_GAS_EF)
            ) / gen_mw
            is_estimated = True

        elec_rec = validate_electricity_record(
            {
                "region": region,
                "timestamp": ts_str,
                "demand_mw": demand_mw,
                "generation_mw": gen_mw,
                "renewable_generation_mw": re_mw,
                "carbon_intensity": carbon_intensity,
                "source": SOURCE_NAME,
                "is_estimated": is_estimated,
                "data_type": "estimated" if is_estimated else "actual",
                "granularity": "monthly",
            }
        )
        return elec_rec, mix_rec

    def fetch_all(
        self,
    ) -> Tuple[List[ValidatedElectricityRecord], List[ValidatedEnergyMixRecord], List[str]]:
        """Fetch CEA records from configured data.gov.in resource IDs and/or official CSV files."""
        if not self.is_configured:
            return [], [], [
                "DATA_GOV_IN_API_KEY / CEA resource IDs not configured and no CSV files found in data/cea."
            ]

        raw_rows: List[Dict[str, Any]] = []
        errors: List[str] = []

        if self.api_key and self.resource_ids:
            with httpx.Client(timeout=self.timeout_seconds) as client:
                for rid in self.resource_ids:
                    try:
                        rows = self._fetch_paginated_resource(client, rid)
                        raw_rows.extend(rows)
                    except Exception as exc:
                        errors.append(f"resource {rid}: {exc}")

        if self.csv_dir.exists():
            for csv_file in sorted(self.csv_dir.glob("*.csv")):
                try:
                    df = pd.read_csv(csv_file)
                    raw_rows.extend(df.to_dict(orient="records"))
                except Exception as exc:
                    errors.append(f"csv {csv_file.name}: {exc}")

        elec_records: List[ValidatedElectricityRecord] = []
        mix_records: List[ValidatedEnergyMixRecord] = []
        for row in raw_rows:
            elec_rec, mix_rec = self._normalize_row(row)
            if elec_rec:
                elec_records.append(elec_rec)
            if mix_rec:
                mix_records.append(mix_rec)

        return (
            deduplicate_electricity_records(elec_records),
            deduplicate_energy_mix_records(mix_records),
            errors,
        )
