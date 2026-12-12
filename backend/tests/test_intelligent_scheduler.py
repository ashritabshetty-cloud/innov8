from __future__ import annotations

from datetime import datetime, timedelta, timezone

from app.services.carbon_calculator import calculate_carbon_savings, calculate_emissions_kg


def test_carbon_calculator_formula_and_baseline_guard():
    assert calculate_emissions_kg(200.0, 450.0) == 90.0
    sav, pct, _ = calculate_carbon_savings(100.0, 75.0, baseline_valid=True)
    assert sav == 25.0
    assert pct == 25.0

    # Never claim carbon savings without a valid baseline comparison
    sav_invalid, pct_invalid, msg = calculate_carbon_savings(None, 75.0, baseline_valid=False)
    assert sav_invalid == 0.0
    assert pct_invalid == 0.0
    assert "No valid baseline" in msg


def test_scheduler_optimize_and_persistence(client):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    resp = client.post(
        "/api/scheduler/optimize",
        json={
            "workload_name": "Intelligent Scheduler Pytest Job",
            "cpu_cores": 64,
            "ram_gb": 256,
            "estimated_duration_hours": 4,
            "estimated_energy_kwh": 320.0,
            "deadline": (now + timedelta(hours=24)).isoformat(),
            "priority": "medium",
            "is_flexible": True,
            "earliest_execution_time": now.isoformat(),
            "allowed_locations": ["ALL"],
            "original_location": "CCU-EA-07",
            "save_workload": True,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["feasible"] is True
    assert data["deadline_status"] == "met"
    assert data["baseline_valid"] is True
    assert data["original_plan"]["location_code"] == "CCU-EA-07"
    assert data["optimized_plan"] is not None
    assert data["expected_carbon_emissions_kg"] <= data["baseline_carbon_emissions_kg"]
    assert data["carbon_savings_kg"] >= 0.0
    assert len(data["alternative_options"]) >= 1
    assert data["history_id"] is not None

    # Verify history & recommendations endpoints
    hist_resp = client.get("/api/scheduler/history")
    assert hist_resp.status_code == 200
    assert any(h["id"] == data["history_id"] for h in hist_resp.json())

    recs_resp = client.get("/api/scheduler/recommendations")
    assert recs_resp.status_code == 200
    assert len(recs_resp.json()) >= 1


def test_scheduler_non_flexible_locks_start_time(client):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    resp = client.post(
        "/api/scheduler/optimize",
        json={
            "workload_name": "Strict Non-Flexible Job",
            "cpu_cores": 32,
            "ram_gb": 128,
            "estimated_duration_hours": 3,
            "estimated_energy_kwh": 150.0,
            "deadline": (now + timedelta(hours=12)).isoformat(),
            "priority": "high",
            "is_flexible": False,
            "earliest_execution_time": now.isoformat(),
            "allowed_locations": ["IN-SO", "IN-WE"],
            "original_location": "MUM-WE-01",
            "save_workload": False,
        },
    )
    assert resp.status_code == 200
    data = resp.json()
    assert data["feasible"] is True
    start_dt = datetime.fromisoformat(data["selected_time_window_start"])
    assert start_dt == now


def test_scheduler_infeasible_deadline_and_capacity_explanations(client):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)

    # 1. Window shorter than execution duration
    resp1 = client.post(
        "/api/scheduler/optimize",
        json={
            "workload_name": "Too Tight Deadline Job",
            "cpu_cores": 32,
            "ram_gb": 128,
            "estimated_duration_hours": 6,
            "estimated_energy_kwh": 240.0,
            "deadline": (now + timedelta(hours=3)).isoformat(),
            "priority": "high",
            "is_flexible": True,
            "earliest_execution_time": now.isoformat(),
            "allowed_locations": ["ALL"],
            "save_workload": False,
        },
    )
    assert resp1.status_code == 200
    d1 = resp1.json()
    assert d1["feasible"] is False
    assert d1["deadline_status"] == "deadline_window_too_short"
    assert len(d1["infeasibility_reasons"]) >= 1

    # 2. Impossible CPU requirement
    resp2 = client.post(
        "/api/scheduler/optimize",
        json={
            "workload_name": "Oversized CPU Job",
            "cpu_cores": 4000,
            "ram_gb": 512,
            "estimated_duration_hours": 2,
            "estimated_energy_kwh": 100.0,
            "deadline": (now + timedelta(hours=10)).isoformat(),
            "priority": "medium",
            "is_flexible": True,
            "earliest_execution_time": now.isoformat(),
            "allowed_locations": ["ALL"],
            "save_workload": False,
        },
    )
    assert resp2.status_code == 200
    d2 = resp2.json()
    assert d2["feasible"] is False
    assert d2["deadline_status"] == "infeasible"
    assert any("total CPU cores" in r for r in d2["infeasibility_reasons"])


def test_scheduler_batch_simulate(client):
    resp = client.post(
        "/api/scheduler/simulate",
        json={
            "name": "Pytest Multi-Objective Batch",
            "use_persisted_workloads": False,
            "workload_count": 6,
        },
    )
    assert resp.status_code == 200
    sim = resp.json()
    assert sim["total_workloads"] == 6
    assert sim["feasible_workloads"] >= 1
    assert sim["total_optimized_emissions_kg"] <= sim["total_baseline_emissions_kg"]
    assert len(sim["results"]) == 6
    assert len(sim["datacenter_load_summary"]) == 8
