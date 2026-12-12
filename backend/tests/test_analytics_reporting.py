from datetime import datetime, timedelta, timezone

from app.models.electricity_ingestion import ElectricityData
from app.services.analytics_report_service import (
    build_analytics_report,
    calculate_emissions,
    generate_report_csv,
    generate_report_pdf,
)


def test_emissions_formula_uses_kwh_and_grams_per_kwh():
    assert calculate_emissions(2500, 400) == 1000


def test_report_aggregates_measured_electricity_and_workload_records(db_session):
    now = datetime.now(timezone.utc).replace(minute=0, second=0, microsecond=0)
    db_session.add(ElectricityData(
        region="IN-SO", timestamp=now, demand_mw=5.0, generation_mw=8.0,
        renewable_generation_mw=2.0, carbon_intensity=400.0,
        source="analytics-report-test", is_estimated=False,
        data_type="actual", granularity="hourly",
    ))
    db_session.commit()
    report = build_analytics_report(
        db_session, (now - timedelta(days=1)).date(), (now + timedelta(days=1)).date(), "IN-SO", "ALL"
    )
    measured = report["measured_electricity"]
    assert measured["energy_kwh"] == 5000
    assert measured["emissions_kg"] == 2000
    assert measured["average_carbon_intensity_gco2_kwh"] == 400
    assert measured["renewable_share_pct"] == 25
    assert "persisted_workloads" in report and "simulated" in report
    assert "not data-centre meter readings" in report["limitations"][0]


def test_csv_and_pdf_report_generators_return_downloadable_documents(db_session):
    today = datetime.now(timezone.utc).date()
    report = build_analytics_report(db_session, today - timedelta(days=2), today, "ALL", "ALL")
    csv_bytes = generate_report_csv(report)
    pdf_bytes = generate_report_pdf(report)
    assert csv_bytes.startswith(b"\xef\xbb\xbf")
    assert b"GreenSched AI Analytics Report" in csv_bytes
    assert pdf_bytes.startswith(b"%PDF-1.4")
    assert b"startxref" in pdf_bytes and pdf_bytes.endswith(b"%%EOF\n")
    assert b"METHODOLOGY" in pdf_bytes


def test_report_api_filters_exports_and_empty_state(client):
    today = datetime.now(timezone.utc).date().isoformat()
    params = {
        "start_date": today,
        "end_date": today,
        "grid_zone": "IN-SO",
        "workload_type": "ai_training",
        "workload_status": "ALL",
    }
    report_response = client.get("/api/v1/analytics/report", params=params)
    assert report_response.status_code == 200
    assert report_response.json()["filters"]["grid_zone"] == "IN-SO"

    csv_response = client.get("/api/v1/analytics/report.csv", params=params)
    pdf_response = client.get("/api/v1/analytics/report.pdf", params=params)
    assert csv_response.status_code == 200 and csv_response.content.startswith(b"\xef\xbb\xbf")
    assert pdf_response.status_code == 200 and pdf_response.content.startswith(b"%PDF-1.4")

    empty = client.get("/api/v1/analytics/report", params={"start_date": "2020-01-01", "end_date": "2020-01-01"})
    assert empty.status_code == 200
    assert empty.json()["measured_electricity"]["regional"] == []
    invalid = client.get("/api/v1/analytics/report", params={"start_date": "2026-12-02", "end_date": "2026-12-01"})
    assert invalid.status_code == 422
