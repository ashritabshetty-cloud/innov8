def test_health_endpoint(client):
    resp = client.get("/api/v1/health")
    assert resp.status_code == 200
    payload = resp.json()
    assert payload["app_name"] == "GreenSched AI"
    assert payload["ml_model_ready"] is True
    assert payload["grid_api_mode"] in ("fallback_cea_posoco_dataset", "live_electricity_maps")


def test_datacenters_and_grid_status_endpoints(client):
    dcs_resp = client.get("/api/v1/datacenters")
    assert dcs_resp.status_code == 200
    dcs = dcs_resp.json()
    assert len(dcs) == 8
    codes = {dc["code"] for dc in dcs}
    assert {"MUM-WE-01", "BLR-SO-03", "DEL-NO-06", "CCU-EA-07", "GAU-NE-08"}.issubset(codes)

    grid_resp = client.get("/api/v1/grid/status")
    assert grid_resp.status_code == 200
    grid = grid_resp.json()
    assert len(grid["regions"]) == 5
    assert grid["source_meta"]["is_fallback"] is True
    assert "CEA CO2 Baseline" in grid["source_meta"]["source_name"]
    assert grid["source_meta"]["source_timestamp"] is not None
