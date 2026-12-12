from datetime import datetime, timedelta, timezone


def test_ml_forecast_endpoint(client, db_session):
    resp = client.get("/api/v1/forecasts", params={"grid_zone": "IN-SO", "horizon_hours": 24, "window_hours": 4})
    assert resp.status_code == 200
    data = resp.json()
    assert data["grid_zone"] == "IN-SO"
    assert len(data["points"]) == 24
    assert len(data["cleanest_windows"]) >= 1
    for pt in data["points"]:
        assert 60.0 <= pt["predicted_carbon_gco2_kwh"] <= 1000.0
        assert pt["confidence_low"] <= pt["predicted_carbon_gco2_kwh"] <= pt["confidence_high"]
    from app.models.carbon_prediction import CarbonPrediction

    assert db_session.query(CarbonPrediction).count() >= 24

    history = client.get("/api/v1/grid/history", params={"grid_zone": "IN-WE", "hours": 24})
    assert history.status_code == 200
    assert history.json()["grid_zone"] == "IN-WE"
    assert all(point["grid_zone"] == "IN-WE" for point in history.json()["points"])


def test_workload_creation_optimization_and_persistence(client, db_session):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    payload = {
        "name": "Test Distributed PyTorch Training",
        "workload_type": "ai_training",
        "priority": "high",
        "required_compute_units": 48,
        "estimated_power_kw": 110.0,
        "duration_hours": 4,
        "earliest_start": now.isoformat(),
        "deadline": (now + timedelta(hours=24)).isoformat(),
        "max_latency_ms": 40.0,
        "eligible_zones": ["ALL"],
        "is_interruptible": True,
        "auto_schedule": True,
    }
    create_resp = client.post("/api/v1/workloads", json=payload)
    assert create_resp.status_code == 201
    created = create_resp.json()
    assert created["status"] == "scheduled"
    assert created["assigned_datacenter_id"] is not None
    assert len(created["recommendations"]) >= 1
    assert created["baseline_emissions_kg"] >= created["optimized_emissions_kg"]
    from app.models.scheduling_result import SchedulingResult

    assert db_session.query(SchedulingResult).filter_by(workload_id=created["id"]).count() >= 1

    edited = {**payload, "name": "Edited Distributed PyTorch Training", "estimated_power_kw": 125.0}
    edit_resp = client.put(f"/api/v1/workloads/{created['id']}", json=edited)
    assert edit_resp.status_code == 200
    assert edit_resp.json()["id"] == created["id"]
    assert edit_resp.json()["name"] == edited["name"]
    assert edit_resp.json()["estimated_power_kw"] == edited["estimated_power_kw"]

    # Switch to another recommendation if more than one exists
    if len(created["recommendations"]) > 1:
        alt_rec = created["recommendations"][1]
        opt_resp = client.post(
            f"/api/v1/workloads/{created['id']}/optimize",
            json={"recommendation_id": alt_rec["id"]},
        )
        assert opt_resp.status_code == 200
        assert opt_resp.json()["assigned_datacenter_id"] == alt_rec["datacenter_id"]

    # Transition status and verify persistence
    status_resp = client.patch(
        f"/api/v1/workloads/{created['id']}/status",
        params={"new_status": "completed"},
    )
    assert status_resp.status_code == 200
    assert status_resp.json()["status"] == "completed"

    # Cleanup
    del_resp = client.delete(f"/api/v1/workloads/{created['id']}")
    assert del_resp.status_code == 204


def test_invalid_deadline_rejected(client):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    resp = client.post(
        "/api/v1/workloads",
        json={
            "name": "Impossible Window Job",
            "workload_type": "batch_etl",
            "priority": "medium",
            "required_compute_units": 32,
            "estimated_power_kw": 60.0,
            "duration_hours": 8,
            "earliest_start": now.isoformat(),
            "deadline": (now + timedelta(hours=4)).isoformat(),
            "max_latency_ms": 50.0,
            "eligible_zones": ["ALL"],
            "is_interruptible": True,
            "auto_schedule": True,
        },
    )
    assert resp.status_code == 422
    assert resp.json()["error"]["code"] == "VALIDATION_ERROR"
