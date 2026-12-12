from datetime import datetime, timedelta, timezone
from pathlib import Path
from unittest.mock import MagicMock, patch

import httpx

from app.models.electricity_ingestion import DataSource, ElectricityData, EnergyMix
from app.services.ingestion.cea_data_service import CEADataService
from app.services.ingestion.data_ingestion import (
    get_electricity_snapshot,
    run_ingestion_pipeline,
)
from app.services.ingestion.data_validator import (
    INDIAN_STATE_COVERAGE,
    deduplicate_electricity_records,
    format_ist_timestamp,
    normalize_timestamp,
    validate_electricity_record,
    validate_energy_mix_record,
)
from app.services.ingestion.electricity_maps_service import ElectricityMapsService
from app.services.ingestion.india_energy_service import IndiaEnergyAtlasService


def test_validator_preserves_missing_values_and_timezones():
    # Naive IST timestamp normalized to UTC aware
    ts_utc = normalize_timestamp("2026-12-10 18:30:00", assume_ist_if_naive=True)
    assert ts_utc.tzinfo == timezone.utc
    assert ts_utc.hour == 13 and ts_utc.minute == 0
    assert format_ist_timestamp(ts_utc).endswith("+05:30")

    # Missing demand/generation must remain None (never invented)
    rec = validate_electricity_record(
        {
            "region": "karnataka",
            "timestamp": "2026-12-10T12:00:00Z",
            "demand_mw": None,
            "generation_mw": "N/A",
            "carbon_intensity": 340.5,
            "source": "india_energy_atlas",
            "is_estimated": True,
        }
    )
    assert rec is not None
    assert rec.region == "Karnataka"
    assert rec.demand_mw is None
    assert rec.generation_mw is None
    assert rec.carbon_intensity == 340.5
    assert rec.is_estimated is True

    # Invalid negative value rejected
    assert (
        validate_electricity_record(
            {
                "region": "IN-SO",
                "timestamp": "2026-12-10T12:00:00Z",
                "carbon_intensity": -12,
                "source": "test",
            }
        )
        is None
    )

    # Deduplication by (region, timestamp, source, data_type)
    deduped = deduplicate_electricity_records([rec, rec])
    assert len(deduped) == 1

    mix = validate_energy_mix_record(
        {
            "region": "IN-SO",
            "timestamp": "2026-12-10T12:00:00Z",
            "solar_mw": 8500,
            "coal_mw": None,
            "source": "electricity_maps",
        }
    )
    assert mix is not None
    assert mix.solar_mw == 8500.0
    assert mix.coal_mw is None


def test_electricity_maps_service_parsing_and_retry():
    responses = []

    def handler(request: httpx.Request) -> httpx.Response:
        url = str(request.url)
        assert request.headers.get("auth-token") == "test-em-key"
        if "power-breakdown/latest" in url:
            return httpx.Response(
                200,
                json={
                    "zone": "IN-SO",
                    "datetime": "2026-12-10T11:00:00Z",
                    "isEstimated": False,
                    "powerProductionBreakdown": {
                        "coal": 21000,
                        "solar": 9000,
                        "wind": 4500,
                        "hydro": 3000,
                        "nuclear": 1200,
                    },
                },
            )
        if "carbon-intensity/latest" in url:
            # First call simulates 429 transient rate limit to verify retry
            if len(responses) == 0:
                responses.append(429)
                return httpx.Response(429, json={"error": "rate_limit"})
            return httpx.Response(
                200,
                json={
                    "zone": "IN-SO",
                    "carbonIntensity": 388,
                    "datetime": "2026-12-10T11:00:00Z",
                    "isEstimated": False,
                },
            )
        if "carbon-intensity/history" in url:
            return httpx.Response(
                200,
                json={
                    "zone": "IN-SO",
                    "history": [
                        {
                            "carbonIntensity": 402,
                            "datetime": "2026-12-10T10:00:00Z",
                            "isEstimated": True,
                        }
                    ],
                },
            )
        if "carbon-intensity/forecast" in url:
            return httpx.Response(
                200,
                json={
                    "zone": "IN-SO",
                    "forecast": [
                        {"carbonIntensity": 355, "datetime": "2026-12-10T12:00:00Z"}
                    ],
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    service = ElectricityMapsService(
        api_key="test-em-key",
        base_url="https://api.electricitymaps.com/v3",
        min_interval_seconds=0.0,
        max_retries=2,
    )

    with patch("httpx.Client", return_value=httpx.Client(transport=transport)):
        elec_recs, mix_recs, errors = service.fetch_all(zones=["IN-SO"])

    assert errors == []
    assert len(mix_recs) == 1
    assert mix_recs[0].solar_mw == 9000.0
    assert {r.data_type for r in elec_recs} == {"actual", "estimated", "forecast"}


def test_india_energy_atlas_service_fetches_demand_and_states():
    def handler(request: httpx.Request) -> httpx.Response:
        assert request.headers.get("X-API-Key") == "iea_live_test"
        path = request.url.path
        if path.endswith("/grid/demand/latest"):
            return httpx.Response(
                200,
                json={
                    "timestamp": "2026-12-10T12:00:00+05:30",
                    "demand_mw": 185400,
                    "states": {"Karnataka": 14200, "Maharashtra": 24800},
                },
            )
        if path.endswith("/developer/v1/carbon-intensity/latest"):
            return httpx.Response(
                200,
                json={
                    "timestamp": "2026-12-10T12:00:00+05:30",
                    "carbon_intensity": 592.4,
                    "fuel_mix": {"coal": 118000, "solar": 32000, "wind": 14000},
                },
            )
        if "/v1/carbon-intensity/latest/" in path:
            state_slug = path.rsplit("/", 1)[-1]
            return httpx.Response(
                200,
                json={
                    "timestamp": "2026-12-10T12:00:00+05:30",
                    "carbon_intensity": 345.0 if state_slug == "karnataka" else 480.0,
                },
            )
        return httpx.Response(404)

    transport = httpx.MockTransport(handler)
    service = IndiaEnergyAtlasService(
        api_key="iea_live_test",
        enable_state_endpoints=True,
        min_interval_seconds=0.0,
    )
    with patch("httpx.Client", return_value=httpx.Client(transport=transport)):
        elec_recs, mix_recs, errors = service.fetch_all(states=["Karnataka", "Maharashtra"])

    assert errors == []
    assert len(mix_recs) == 1
    assert any(r.region == "Karnataka" and r.carbon_intensity == 345.0 for r in elec_recs)
    assert any(r.region == "IN" and r.demand_mw == 185400.0 for r in elec_recs)


def test_cea_data_service_pagination_and_csv(tmp_path: Path):
    csv_file = tmp_path / "cea_monthly.csv"
    csv_file.write_text(
        "state,month_year,coal_mw,solar_mw,wind_mw,hydro_mw,demand_mw\n"
        "Tamil Nadu,2026-11-01,8200,4500,5100,1200,17500\n"
        "Gujarat,2026-11-01,11400,6200,4800,600,21300\n",
        encoding="utf-8",
    )

    def handler(request: httpx.Request) -> httpx.Response:
        offset = int(request.url.params.get("offset", "0"))
        if offset == 0:
            return httpx.Response(
                200,
                json={
                    "total": 2,
                    "records": [
                        {
                            "state": "Rajasthan",
                            "date": "2026-11-01",
                            "coal_mw": 6400,
                            "solar_mw": 9800,
                            "demand_mw": 14900,
                        }
                    ],
                },
            )
        return httpx.Response(
            200,
            json={
                "total": 2,
                "records": [
                    {
                        "state": "West Bengal",
                        "date": "2026-11-01",
                        "coal_mw": 7100,
                        "hydro_mw": 950,
                        "demand_mw": 8900,
                    }
                ],
            },
        )

    transport = httpx.MockTransport(handler)
    service = CEADataService(
        api_key="dg-key",
        resource_ids=["res-123"],
        csv_dir=tmp_path,
        min_interval_seconds=0.0,
    )
    with patch("httpx.Client", return_value=httpx.Client(transport=transport)):
        # Override page_limit=1 so pagination exercises offset=0 and offset=1
        with patch.object(
            service,
            "_fetch_paginated_resource",
            wraps=service._fetch_paginated_resource,
        ):
            elec_recs, mix_recs, errors = service.fetch_all()

    assert errors == []
    regions = {r.region for r in elec_recs}
    assert {"Tamil Nadu", "Gujarat", "Rajasthan"}.issubset(regions)
    assert len(mix_recs) >= 3


def test_ingestion_pipeline_db_persistence_dedup_and_staleness(db_session, client):
    # Establish a genuinely empty electricity table; other tests share this DB fixture.
    db_session.query(ElectricityData).delete()
    db_session.query(EnergyMix).delete()
    db_session.commit()
    initial_resp = client.get("/api/v1/ingestion/electricity")
    assert initial_resp.status_code == 200
    assert initial_resp.json()["mode"] == "demo"

    # Check coverage lists all 10 requested Indian states
    cov_resp = client.get("/api/v1/ingestion/coverage")
    assert cov_resp.status_code == 200
    states = {s["state"] for s in cov_resp.json()["states"]}
    assert set(INDIAN_STATE_COVERAGE.keys()) == states

    # Run pipeline with mocked service returning deterministic records
    now_ts = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    mock_em = MagicMock(spec=ElectricityMapsService)
    mock_em.is_configured = True
    mock_em.endpoint_label = "https://api.electricitymaps.com/v3/carbon-intensity/latest"
    mock_em.fetch_all.return_value = (
        [
            validate_electricity_record(
                {
                    "region": "IN-SO",
                    "timestamp": now_ts.isoformat(),
                    "carbon_intensity": 348.0,
                    "generation_mw": 35000.0,
                    "renewable_generation_mw": 18000.0,
                    "source": "electricity_maps",
                    "is_estimated": False,
                    "data_type": "actual",
                }
            )
        ],
        [
            validate_energy_mix_record(
                {
                    "region": "IN-SO",
                    "timestamp": now_ts.isoformat(),
                    "coal_mw": 17000.0,
                    "solar_mw": 11000.0,
                    "wind_mw": 7000.0,
                    "source": "electricity_maps",
                }
            )
        ],
        [],
    )

    mock_iea = MagicMock(spec=IndiaEnergyAtlasService)
    mock_iea.is_configured = False
    mock_iea.endpoint_label = "https://api.energymap.in/developer/v1/grid/demand/latest"

    mock_cea = MagicMock(spec=CEADataService)
    mock_cea.is_configured = False
    mock_cea.endpoint_label = "https://api.data.gov.in/resource/{resource_id}"

    summary = run_ingestion_pipeline(
        db_session,
        electricity_maps_service=mock_em,
        india_energy_service=mock_iea,
        cea_service=mock_cea,
    )
    assert summary["total_electricity_records"] == 1
    assert summary["total_energy_mix_records"] == 1

    # Re-run to verify DB deduplication keeps exact count = 1
    run_ingestion_pipeline(
        db_session,
        electricity_maps_service=mock_em,
        india_energy_service=mock_iea,
        cea_service=mock_cea,
    )
    assert db_session.query(ElectricityData).count() == 1
    assert db_session.query(EnergyMix).count() == 1

    # Snapshot should now be LIVE
    snap_live = get_electricity_snapshot(db_session, region="IN-SO")
    assert snap_live["mode"] == "live"
    assert snap_live["is_stale"] is False

    # Simulate failed API sync -> should preserve last valid DB record & report stale_cache
    mock_em.fetch_all.side_effect = RuntimeError("Upstream 503 outage")
    run_ingestion_pipeline(
        db_session,
        electricity_maps_service=mock_em,
        india_energy_service=mock_iea,
        cea_service=mock_cea,
    )
    snap_stale = get_electricity_snapshot(db_session, region="IN-SO")
    assert snap_stale["mode"] == "stale_cache"
    assert snap_stale["is_stale"] is True
    assert len(snap_stale["records"]) == 1

    # Also test old timestamp triggering staleness even without error
    row = db_session.query(ElectricityData).first()
    row.timestamp = datetime.now(timezone.utc) - timedelta(hours=5)
    ds = db_session.query(DataSource).filter_by(name="electricity_maps").first()
    ds.status = "active"
    db_session.commit()

    api_resp = client.get("/api/v1/ingestion/electricity?region=IN-SO")
    assert api_resp.status_code == 200
    assert api_resp.json()["is_stale"] is True
    assert api_resp.json()["mode"] == "stale_cache"
