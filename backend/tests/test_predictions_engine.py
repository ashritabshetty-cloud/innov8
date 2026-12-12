from __future__ import annotations

import math
from datetime import datetime, timedelta, timezone

from app.core.config import get_settings
from app.models.electricity_ingestion import ElectricityData, EnergyMix


def test_pending_training_and_baseline_predictions(client, tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MODEL_ARTIFACT_DIR", str(tmp_path / "ml_pending"))

    perf_resp = client.get("/api/predictions/model-performance")
    assert perf_resp.status_code == 200
    perf = perf_resp.json()
    assert perf["model_trained"] is False
    assert perf["training_status"] == "pending_insufficient_real_data"
    assert perf["forecast_status"] == "training_pending_baseline_fallback"

    for horizon in (6, 12, 24):
        fc_resp = client.get(
            "/api/predictions/IN-SO/forecast",
            params={"horizon": horizon, "window_hours": 4},
        )
        assert fc_resp.status_code == 200
        fc = fc_resp.json()
        assert fc["region"] == "IN-SO"
        assert fc["forecast_horizon"] == horizon
        assert fc["forecast_status"] == "training_pending_baseline_fallback"
        assert len(fc["predictions"]) == horizon
        assert all(p["point_type"] == "predicted" for p in fc["predictions"])
        assert all(a["point_type"] == "actual" for a in fc["actual_history"])
        assert fc["predictions"][0]["confidence_interval"]["supported"] is False

    summary_resp = client.get("/api/predictions/IN-SO", params={"horizon": 12})
    assert summary_resp.status_code == 200
    summary = summary_resp.json()
    assert summary["region"] == "IN-SO"
    assert summary["forecast_horizon"] == 12
    assert summary["model_version"] == "baseline-diurnal-pending-v1"
    assert summary["data_source"]


def test_invalid_horizon_rejected(client):
    resp = client.get("/api/predictions/IN-SO/forecast", params={"horizon": 36})
    assert resp.status_code == 422


def test_real_db_ml_training_and_predictions(client, db_session, tmp_path, monkeypatch):
    settings = get_settings()
    monkeypatch.setattr(settings, "MODEL_ARTIFACT_DIR", str(tmp_path / "ml_trained"))

    # Insert 180 hours of real-like chronological telemetry into electricity_data & energy_mix
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    start = now - timedelta(hours=179)

    for h in range(180):
        ts = start + timedelta(hours=h)
        ist_hr = (ts + timedelta(hours=5, minutes=30)).hour
        solar = max(0.0, 14000.0 * math.sin(math.pi * max(0.0, min(12.0, ist_hr - 6.0)) / 12.0)) if 6 <= ist_hr <= 18 else 0.0
        wind = 6500.0 + 1800.0 * math.cos(2.0 * math.pi * ist_hr / 24.0)
        hydro = 3200.0
        coal = max(12000.0, 38000.0 - solar - wind - hydro + ((h % 7) - 3) * 420.0)
        gen = solar + wind + hydro + coal
        ci = (solar * 40.0 + wind * 12.0 + hydro * 24.0 + coal * 900.0) / gen + ((h % 5) - 2) * 4.5

        db_session.add(
            ElectricityData(
                region="IN-SO",
                timestamp=ts,
                demand_mw=round(gen * 0.96, 2),
                generation_mw=round(gen, 2),
                renewable_generation_mw=round(solar + wind + hydro, 2),
                carbon_intensity=round(ci, 2),
                source="ElectricityMaps-TestIngest",
                is_estimated=False,
                data_type="actual",
                granularity="hourly",
            )
        )
        db_session.add(
            EnergyMix(
                region="IN-SO",
                timestamp=ts,
                coal_mw=round(coal, 2),
                gas_mw=0.0,
                hydro_mw=round(hydro, 2),
                solar_mw=round(solar, 2),
                wind_mw=round(wind, 2),
                nuclear_mw=0.0,
                other_mw=0.0,
                source="ElectricityMaps-TestIngest",
                is_estimated=False,
            )
        )
    db_session.commit()

    train_resp = client.post("/api/predictions/train")
    assert train_resp.status_code == 200
    perf = train_resp.json()
    assert perf["model_trained"] is True
    assert perf["training_status"] == "trained"
    assert len(perf["models"]) == 4
    assert any(m["model_name"] == "XGBoostRegressor" for m in perf["models"])
    assert perf["test_rows"] > 0

    fc_resp = client.get("/api/predictions/IN-SO/forecast", params={"horizon": 12})
    assert fc_resp.status_code == 200
    fc = fc_resp.json()
    assert fc["forecast_status"] == "ml_trained"
    assert fc["model_trained"] is True
    assert len(fc["predictions"]) == 12
    first_pt = fc["predictions"][0]
    assert first_pt["confidence_interval"]["supported"] is True
    assert first_pt["confidence_interval"]["lower"] < first_pt["predicted_carbon_intensity"]
    assert first_pt["predicted_carbon_intensity"] < first_pt["confidence_interval"]["upper"]
    assert "ElectricityMaps-TestIngest" in fc["data_source"]
