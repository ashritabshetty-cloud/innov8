def test_simpy_simulation_endpoint(client, db_session):
    resp = client.post(
        "/api/v1/simulations",
        json={
            "name": "Pytest 24h Solar Shift Simulation",
            "scenario_type": "solar_shift_stress",
            "duration_hours": 24,
            "workload_count": 12,
            "grid_zone_filter": "ALL",
        },
    )
    assert resp.status_code == 201
    sim = resp.json()
    assert sim["workload_count"] == 12
    assert sim["duration_hours"] == 24
    assert len(sim["timeline_json"]) == 24
    # The discrete-event twin models the four configured virtual city nodes.
    assert len(sim["datacenter_utilization_json"]) == 4
    assert sim["carbon_savings_kg"] == round(
        sim["baseline_emissions_kg"] - sim["optimized_emissions_kg"], 3
    )
    from app.models.simulation_metric import SimulationMetric

    assert db_session.query(SimulationMetric).filter_by(simulation_run_id=sim["id"]).count() == 24

    list_resp = client.get("/api/v1/simulations")
    assert list_resp.status_code == 200
    assert len(list_resp.json()) >= 1


def test_analytics_overview_and_audit_logs(client):
    ov_resp = client.get("/api/v1/analytics/overview")
    assert ov_resp.status_code == 200
    ov = ov_resp.json()
    assert ov["total_datacenters"] == 8
    assert len(ov["zone_breakdown"]) == 5

    logs_resp = client.get("/api/v1/analytics/audit-logs")
    assert logs_resp.status_code == 200
    assert len(logs_resp.json()) >= 1


def test_demo_mode_persists_reproducible_three_policy_comparison(client, db_session):
    from app.models.simulation_metric import SimulationMetric

    first = client.post("/api/v1/simulations/demo")
    assert first.status_code == 201
    first_runs = first.json()
    assert len(first_runs) == 3
    assert {row["config_json"]["scheduler_mode"] for row in first_runs} == {
        "traditional", "carbon", "multi_region"
    }
    assert all(row["config_json"]["demo_mode"] is True for row in first_runs)
    assert all(row["config_json"]["random_seed"] == 42 for row in first_runs)
    assert all("not measured" in row["data_source"] for row in first_runs)

    second = client.post("/api/v1/simulations/demo")
    assert second.status_code == 201
    second_runs = second.json()
    assert [row["optimized_emissions_kg"] for row in first_runs] == [
        row["optimized_emissions_kg"] for row in second_runs
    ]
    assert sum(db_session.query(SimulationMetric).filter_by(simulation_run_id=row["id"]).count() for row in first_runs) == 144
