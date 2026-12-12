"""Date-filtered analytics built from persisted workload, electricity, and simulation rows."""
from __future__ import annotations

import csv
import io
import calendar
from collections import defaultdict
from datetime import date, datetime, time, timedelta, timezone
from typing import Any, Optional

from sqlalchemy import select
from sqlalchemy.orm import Session

from app.models.datacenter import DataCenter
from app.models.electricity_ingestion import ElectricityData
from app.models.simulation_run import SimulationRun
from app.models.workload import Workload

ZONE_STATES = {
    "IN-SO": {"Karnataka", "Tamil Nadu", "Telangana", "Andhra Pradesh", "Kerala"},
    "IN-WE": {"Maharashtra", "Gujarat", "Madhya Pradesh", "Goa"},
    "IN-NO": {"Delhi", "Uttar Pradesh", "Rajasthan", "Punjab", "Haryana"},
    "IN-EA": {"West Bengal", "Odisha", "Jharkhand", "Bihar"},
    "IN-NE": {"Assam", "Meghalaya", "Manipur", "Tripura", "Nagaland", "Mizoram", "Arunachal Pradesh"},
}


def _in_period(value: datetime, start: date, end: date) -> bool:
    stamp = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    return datetime.combine(start, time.min, timezone.utc) <= stamp < datetime.combine(end + timedelta(days=1), time.min, timezone.utc)


def _bucket(value: datetime, period: str) -> str:
    stamp = value.replace(tzinfo=timezone.utc) if value.tzinfo is None else value
    if period == "weekly":
        return f"{stamp.isocalendar().year}-W{stamp.isocalendar().week:02d}"
    if period == "monthly":
        return stamp.strftime("%Y-%m")
    return stamp.strftime("%Y-%m-%d")


def calculate_emissions(energy_kwh: float, carbon_intensity_gco2_kwh: float) -> float:
    """Convert kWh and gCO2e/kWh to kgCO2e using the project accounting formula."""
    return max(0.0, energy_kwh) * max(0.0, carbon_intensity_gco2_kwh) / 1000.0


def build_analytics_report(
    db: Session,
    start_date: date,
    end_date: date,
    grid_zone: str = "ALL",
    workload_type: str = "ALL",
    workload_status: str = "ALL",
) -> dict[str, Any]:
    if end_date < start_date:
        raise ValueError("end_date must be on or after start_date")

    dcs = list(db.scalars(select(DataCenter)).all())
    dc_by_id = {dc.id: dc for dc in dcs}
    workloads = [w for w in db.scalars(select(Workload)).all() if _in_period(w.created_at, start_date, end_date)]
    if workload_type != "ALL":
        workloads = [w for w in workloads if w.workload_type == workload_type]
    if workload_status != "ALL":
        workloads = [w for w in workloads if w.status == workload_status]
    if grid_zone != "ALL":
        workloads = [w for w in workloads if dc_by_id.get(w.assigned_datacenter_id or -1) and dc_by_id[w.assigned_datacenter_id].grid_zone == grid_zone]

    active_workloads = [w for w in workloads if w.status != "cancelled"]
    completed = [w for w in workloads if w.status == "completed"]
    baseline_kg = sum(max(0.0, w.baseline_emissions_kg or 0.0) for w in active_workloads)
    optimized_kg = sum(max(0.0, w.optimized_emissions_kg or 0.0) for w in active_workloads)
    saved_kg = baseline_kg - optimized_kg
    reduction_pct = (saved_kg / baseline_kg * 100.0) if baseline_kg > 0 else None
    workload_energy = sum(max(0.0, w.estimated_energy_kwh or w.estimated_power_kw * w.duration_hours) for w in active_workloads)
    completed_with_deadline = [w for w in completed if w.scheduled_end is not None]
    deadline_success_pct = (
        sum(1 for w in completed_with_deadline if w.scheduled_end <= w.deadline) * 100.0 / len(completed_with_deadline)
        if completed_with_deadline else None
    )
    current_allocations: dict[int, int] = defaultdict(int)
    for w in workloads:
        if w.status in ("scheduled", "running") and w.assigned_datacenter_id in dc_by_id:
            current_allocations[w.assigned_datacenter_id] += w.required_compute_units
    utilization_dcs = [dc for dc in dcs if dc.is_active and (grid_zone == "ALL" or dc.grid_zone == grid_zone)]
    utilization_rows = [min(100.0, 100.0 * current_allocations[dc.id] / dc.total_compute_units) for dc in utilization_dcs if dc.total_compute_units]
    avg_resource_utilization_pct = sum(utilization_rows) / len(utilization_rows) if utilization_rows else None
    datacenter_utilization = [{"code": dc.code, "city": dc.city, "grid_zone": dc.grid_zone,
        "utilization_pct": round(min(100.0, 100.0 * current_allocations[dc.id] / dc.total_compute_units), 2) if dc.total_compute_units else None,
        "allocated_compute_units": current_allocations[dc.id], "total_compute_units": dc.total_compute_units}
        for dc in utilization_dcs]

    raw_electricity = list(db.scalars(select(ElectricityData).where(
        ElectricityData.timestamp >= datetime.combine(start_date, time.min, timezone.utc),
        ElectricityData.timestamp < datetime.combine(end_date + timedelta(days=1), time.min, timezone.utc),
        ElectricityData.data_type == "actual",
        ElectricityData.is_estimated.is_(False),
    )).all())
    states = ZONE_STATES.get(grid_zone, set()) if grid_zone != "ALL" else set()
    if states:
        raw_electricity = [r for r in raw_electricity if r.region == grid_zone or r.region in states]

    # A source can publish the same regional timestamp more than once. Count only
    # the most recently persisted source row for each region and timestamp.
    latest_by_key: dict[tuple[str, datetime], ElectricityData] = {}
    for row in raw_electricity:
        key = (row.region, row.timestamp)
        if key not in latest_by_key or row.id > latest_by_key[key].id:
            latest_by_key[key] = row
    measured = list(latest_by_key.values())
    # Avoid adding hourly, daily, and monthly aggregates for the same region
    # together. Use the finest persisted granularity available for each region.
    granularity_rank = {"hourly": 0, "daily": 1, "monthly": 2}
    chosen_granularity: dict[str, str] = {}
    for region_name in {row.region for row in measured}:
        rows_for_region = [row for row in measured if row.region == region_name]
        counts: dict[str, int] = defaultdict(int)
        for row in rows_for_region:
            counts[row.granularity] += 1
        chosen_granularity[region_name] = min(counts, key=lambda value: (-counts[value], granularity_rank.get(value, 3)))
    measured = [row for row in measured if row.granularity == chosen_granularity[row.region]]
    measured = [
        row for row in measured
        if row.granularity != "monthly" or (
            start_date <= date(row.timestamp.year, row.timestamp.month, 1)
            and end_date >= date(row.timestamp.year, row.timestamp.month, calendar.monthrange(row.timestamp.year, row.timestamp.month)[1])
        )
    ]
    measured_energy_kwh = measured_emissions_kg = 0.0
    demand_records = emissions_records = 0
    weighted_ci_numerator = ci_weight_kwh = renewable_mw = generation_mw = 0.0
    measured_buckets: dict[str, dict[str, float]] = defaultdict(lambda: {"emissions_kg": 0.0, "energy_kwh": 0.0})
    region_sums: dict[str, dict[str, float]] = defaultdict(lambda: {"emissions_kg": 0.0, "energy_kwh": 0.0, "ci_numerator": 0.0, "ci_weight": 0.0, "renewable_mw": 0.0, "generation_mw": 0.0})
    for row in measured:
        span = {"hourly": 1.0, "daily": 24.0}.get(row.granularity)
        if row.granularity == "monthly":
            span = 24.0 * calendar.monthrange(row.timestamp.year, row.timestamp.month)[1]
        span = span or 1.0
        energy = max(0.0, row.demand_mw or 0.0) * span * 1000.0
        if row.demand_mw is not None:
            demand_records += 1
        intensity = row.carbon_intensity
        has_emissions = row.demand_mw is not None and intensity is not None
        emissions = calculate_emissions(energy, intensity) if has_emissions else 0.0
        if has_emissions:
            emissions_records += 1
        measured_energy_kwh += energy
        measured_emissions_kg += emissions
        if intensity is not None and energy > 0:
            weighted_ci_numerator += intensity * energy
            ci_weight_kwh += energy
        renewable_mw += max(0.0, row.renewable_generation_mw or 0.0) * span
        generation_mw += max(0.0, row.generation_mw or 0.0) * span
        bucket_key = _bucket(row.timestamp, "daily")
        if row.granularity != "monthly" and has_emissions:
            measured_buckets[bucket_key]["energy_kwh"] += energy
            measured_buckets[bucket_key]["emissions_kg"] += emissions
        elif row.granularity != "monthly" and row.demand_mw is not None:
            measured_buckets[bucket_key]["energy_kwh"] += energy
        rs = region_sums[row.region]
        rs["energy_kwh"] += energy
        if has_emissions:
            rs["emissions_kg"] += emissions
        if intensity is not None and energy > 0:
            rs["ci_numerator"] += intensity * energy
            rs["ci_weight"] += energy
        rs["renewable_mw"] += max(0.0, row.renewable_generation_mw or 0.0) * span
        rs["generation_mw"] += max(0.0, row.generation_mw or 0.0) * span

    simulations = [r for r in db.scalars(select(SimulationRun)).all() if _in_period(r.created_at, start_date, end_date)]
    if grid_zone != "ALL":
        simulations = [r for r in simulations if r.grid_zone_filter in ("ALL", grid_zone)]
    simulated_base = sum(r.baseline_emissions_kg for r in simulations)
    simulated_opt = sum(r.optimized_emissions_kg for r in simulations)
    sim_energy_values = [r.summary_json.get("optimized_energy_kwh") for r in simulations if r.summary_json and r.summary_json.get("optimized_energy_kwh") is not None]
    daily_grid = [{"period": k, **v} for k, v in sorted(measured_buckets.items())]
    weekly_grid_map: dict[str, dict[str, float]] = defaultdict(lambda: {"emissions_kg": 0.0, "energy_kwh": 0.0})
    monthly_grid_map: dict[str, dict[str, float]] = defaultdict(lambda: {"emissions_kg": 0.0, "energy_kwh": 0.0})
    for row in measured:
        if row.granularity == "monthly":
            continue
        span = {"hourly": 1.0, "daily": 24.0}.get(row.granularity, 1.0)
        energy = max(0.0, row.demand_mw or 0.0) * span * 1000.0
        emissions = calculate_emissions(energy, row.carbon_intensity) if row.carbon_intensity is not None else 0.0
        if row.granularity != "monthly":
            for period, target in (("weekly", weekly_grid_map), ("monthly", monthly_grid_map)):
                bucket = target[_bucket(row.timestamp, period)]
                bucket["energy_kwh"] += energy
                bucket["emissions_kg"] += emissions
        else:
            bucket = monthly_grid_map[_bucket(row.timestamp, "monthly")]
            bucket["energy_kwh"] += energy
            bucket["emissions_kg"] += emissions
    weekly_grid = [{"period": k, **v} for k, v in sorted(weekly_grid_map.items())]
    monthly_grid = [{"period": k, **v} for k, v in sorted(monthly_grid_map.items())]

    completion_buckets: dict[str, dict[str, int]] = defaultdict(lambda: {"workloads": 0, "completed": 0})
    for workload in workloads:
        created_key = _bucket(workload.created_at, "daily")
        completion_buckets[created_key]["workloads"] += 1
        if workload.status == "completed":
            completion_key = _bucket(workload.updated_at, "daily")
            completion_buckets[completion_key]["completed"] += 1
    regional = [{"region": name, "energy_kwh": round(values["energy_kwh"], 2), "emissions_kg": round(values["emissions_kg"], 2), "average_carbon_intensity_gco2_kwh": round(values["ci_numerator"] / values["ci_weight"], 2) if values["ci_weight"] else None, "renewable_share_pct": round(100 * values["renewable_mw"] / values["generation_mw"], 2) if values["generation_mw"] else None} for name, values in sorted(region_sums.items())]
    return {
        "project_name": "GreenSched AI",
        "filters": {"start_date": start_date.isoformat(), "end_date": end_date.isoformat(), "grid_zone": grid_zone, "workload_type": workload_type, "workload_status": workload_status},
        "workload_types": sorted({w.workload_type for w in db.scalars(select(Workload)).all()}),
        "measured_electricity": {"energy_kwh": round(measured_energy_kwh, 2) if demand_records else None, "emissions_kg": round(measured_emissions_kg, 2) if emissions_records else None, "average_carbon_intensity_gco2_kwh": round(weighted_ci_numerator / ci_weight_kwh, 2) if ci_weight_kwh else None, "renewable_share_pct": round(100 * renewable_mw / generation_mw, 2) if generation_mw else None, "records": len(measured), "energy_records": demand_records, "emissions_records": emissions_records, "data_source": sorted({row.source for row in measured}), "daily": daily_grid, "weekly": weekly_grid, "monthly": monthly_grid, "regional": regional},
        "persisted_workloads": {"processed": len(workloads), "completed": len(completed), "workload_energy_estimate_kwh": round(workload_energy, 2), "baseline_emissions_estimate_kg": round(baseline_kg, 2), "optimized_emissions_estimate_kg": round(optimized_kg, 2), "carbon_savings_estimate_kg": round(saved_kg, 2), "carbon_reduction_pct": round(reduction_pct, 2) if reduction_pct is not None else None, "deadline_success_pct": round(deadline_success_pct, 2) if deadline_success_pct is not None else None, "average_resource_utilization_pct": round(avg_resource_utilization_pct, 2) if avg_resource_utilization_pct is not None else None, "deadline_evaluated_count": len(completed_with_deadline), "completion_trend": [{"period": k, **v} for k, v in sorted(completion_buckets.items())], "datacenter_utilization": datacenter_utilization},
        "simulated": {"run_count": len(simulations), "workloads": sum(r.workload_count for r in simulations), "baseline_emissions_kg": round(simulated_base, 2), "optimized_emissions_kg": round(simulated_opt, 2), "carbon_avoided_kg": round(simulated_base - simulated_opt, 2), "carbon_reduction_pct": round((simulated_base-simulated_opt) / simulated_base * 100, 2) if simulated_base else None, "optimized_energy_kwh": round(sum(sim_energy_values), 2) if sim_energy_values else None, "runs": [{"id": r.id, "name": r.name, "created_at": r.created_at.isoformat(), "workloads": r.workload_count, "duration_hours": r.duration_hours, "baseline_emissions_kg": r.baseline_emissions_kg, "optimized_emissions_kg": r.optimized_emissions_kg, "carbon_avoided_kg": r.baseline_emissions_kg-r.optimized_emissions_kg, "carbon_reduction_pct": r.savings_pct, "energy_kwh": r.summary_json.get("optimized_energy_kwh") if r.summary_json else None, "data_source": r.data_source, "config": r.config_json if hasattr(r, "config_json") else {}} for r in simulations]},
        "methodology": "Measured grid emissions = measured energy (kWh) × carbon intensity (gCO2e/kWh) / 1,000; measured energy = regional demand (MW) × interval hours × 1,000. Workload emissions and simulation outputs use persisted model accounting and are not measured facility emissions.",
        "limitations": ["Regional electricity demand and carbon intensity are grid-level values, not data-centre meter readings.", "Only electricity_data rows marked actual and not estimated contribute to measured KPIs; fallback telemetry is excluded.", "Persisted workload emissions and energy are scheduler estimates; deadline success compares stored scheduled end times with deadlines and is not an observed completion timestamp.", "Resource utilization is a current configured-capacity snapshot derived from scheduled/running workload allocations, not historical hourly utilization.", "Simulation results are modeled scenarios and are reported separately from measured electricity.", "Workload type and status filters apply to persisted workload metrics; saved simulation runs cannot be broken down by workload type because per-job results are not persisted.", "For each region, one persisted granularity is selected to avoid double-counting overlapping hourly, daily, and monthly aggregates; monthly records are included only when the full month is in the reporting period."],
    }


def generate_report_csv(report: dict[str, Any]) -> bytes:
    out = io.StringIO(newline="")
    writer = csv.writer(out)
    writer.writerow(["GreenSched AI Analytics Report"])
    writer.writerow(["Reporting period", report["filters"]["start_date"], report["filters"]["end_date"]])
    writer.writerow(["Grid zone", report["filters"]["grid_zone"], "Workload type", report["filters"]["workload_type"]])
    for section in ("measured_electricity", "persisted_workloads", "simulated"):
        writer.writerow([])
        writer.writerow([section.replace("_", " ").title()])
        writer.writerow(["metric", "value"])
        for key, value in report[section].items():
            if isinstance(value, (str, int, float)) or value is None:
                writer.writerow([key, "Unavailable" if value is None else value])
    writer.writerow([])
    writer.writerow(["Daily measured grid emissions"])
    writer.writerow(["date", "emissions_kg", "energy_kwh"])
    for point in report["measured_electricity"]["daily"]:
        writer.writerow([point["period"], point["emissions_kg"], point["energy_kwh"]])
    for key, title in (("weekly", "Weekly measured grid emissions"), ("monthly", "Monthly measured grid emissions")):
        writer.writerow([]); writer.writerow([title]); writer.writerow(["period", "emissions_kg", "energy_kwh"])
        for point in report["measured_electricity"][key]:
            writer.writerow([point["period"], point["emissions_kg"], point["energy_kwh"]])
    for key, title, columns in (
        ("regional", "Regional measured electricity", ("region", "energy_kwh", "emissions_kg", "average_carbon_intensity_gco2_kwh", "renewable_share_pct")),
        ("completion_trend", "Persisted workload completion trend", ("period", "workloads", "completed")),
        ("datacenter_utilization", "Configured data centre utilization", ("code", "city", "grid_zone", "utilization_pct", "allocated_compute_units", "total_compute_units")),
    ):
        section = report["measured_electricity"][key] if key == "regional" else report["persisted_workloads"][key]
        writer.writerow([]); writer.writerow([title]); writer.writerow(list(columns))
        for item in section:
            writer.writerow([item.get(column) for column in columns])
    writer.writerow([]); writer.writerow(["Methodology", report["methodology"]])
    writer.writerow(["Limitations", " | ".join(report["limitations"])])
    writer.writerow([])
    writer.writerow(["Historical simulation comparison"])
    writer.writerow(["run_id", "name", "date", "workloads", "baseline_kg", "optimized_kg", "avoided_kg", "reduction_pct", "optimized_energy_kwh", "source"])
    for run in report["simulated"]["runs"]:
        writer.writerow([run["id"], run["name"], run["created_at"], run["workloads"], run["baseline_emissions_kg"], run["optimized_emissions_kg"], run["carbon_avoided_kg"], run["carbon_reduction_pct"], run["energy_kwh"], run["data_source"]])
    return out.getvalue().encode("utf-8-sig")


def _pdf_escape(value: Any) -> str:
    ascii_text = str(value).encode("ascii", "replace").decode("ascii")
    return ascii_text.replace("\\", "\\\\").replace("(", "\\(").replace(")", "\\)")


def generate_report_pdf(report: dict[str, Any]) -> bytes:
    measured, workloads, simulated = report["measured_electricity"], report["persisted_workloads"], report["simulated"]
    lines = [
        report["project_name"], "Analytics and Carbon Performance Report",
        f"Reporting period: {report['filters']['start_date']} to {report['filters']['end_date']}",
        f"Filters: grid={report['filters']['grid_zone']}; workload={report['filters']['workload_type']}",
        "", "MEASURED REGIONAL ELECTRICITY", f"Measured grid energy: {measured['energy_kwh'] if measured['energy_kwh'] is not None else 'Unavailable'} kWh",
        f"Measured grid emissions: {measured['emissions_kg'] if measured['emissions_kg'] is not None else 'Unavailable'} kgCO2e",
        f"Average grid intensity: {measured['average_carbon_intensity_gco2_kwh'] if measured['average_carbon_intensity_gco2_kwh'] is not None else 'Unavailable'} gCO2e/kWh",
        f"Renewable share: {measured['renewable_share_pct'] if measured['renewable_share_pct'] is not None else 'Unavailable'}%",
        f"Electricity source records: {', '.join(measured['data_source']) or 'Unavailable'}",
        "", "PERSISTED WORKLOAD SCHEDULING PERFORMANCE", f"Workloads processed: {workloads['processed']}; completed: {workloads['completed']}",
        f"Workload energy estimate: {workloads['workload_energy_estimate_kwh']} kWh",
        f"Baseline emissions estimate: {workloads['baseline_emissions_estimate_kg']} kgCO2e",
        f"Optimized emissions estimate: {workloads['optimized_emissions_estimate_kg']} kgCO2e",
        f"Carbon savings estimate: {workloads['carbon_savings_estimate_kg']} kgCO2e ({workloads['carbon_reduction_pct'] if workloads['carbon_reduction_pct'] is not None else 'Unavailable'}%)",
        f"Deadline success: {workloads['deadline_success_pct'] if workloads['deadline_success_pct'] is not None else 'Unavailable'}%; resource utilization: {workloads['average_resource_utilization_pct'] if workloads['average_resource_utilization_pct'] is not None else 'Unavailable'}%",
        "", "SIMULATED SCENARIOS (SEPARATE FROM MEASURED RESULTS)", f"Runs: {simulated['run_count']}; workloads: {simulated['workloads']}",
        f"Baseline: {simulated['baseline_emissions_kg']} kgCO2e; optimized: {simulated['optimized_emissions_kg']} kgCO2e",
        f"Carbon avoided: {simulated['carbon_avoided_kg']} kgCO2e ({simulated['carbon_reduction_pct'] if simulated['carbon_reduction_pct'] is not None else 'Unavailable'}%)",
        "", "METHODOLOGY", report["methodology"], "", "DATA SOURCES",
        "Persisted electricity_data records (actual, non-estimated); workload and simulation_runs PostgreSQL records.",
        "", "LIMITATIONS",
    ] + [f"- {limitation}" for limitation in report["limitations"]]
    wrapped: list[str] = []
    for line in lines:
        words = line.split(" ")
        current = ""
        for word in words:
            if len(current) + len(word) + 1 > 92:
                wrapped.append(current); current = word
            else:
                current = f"{current} {word}".strip()
        wrapped.append(current)
    commands = ["BT", "/F1 9 Tf", "48 750 Td", "12 TL"]
    for line in wrapped[:56]:
        commands.extend([f"({_pdf_escape(line)}) Tj", "T*"])
    commands.append("ET")
    stream = "\n".join(commands).encode("ascii")
    objects = [
        b"<< /Type /Catalog /Pages 2 0 R >>",
        b"<< /Type /Pages /Kids [3 0 R] /Count 1 >>",
        b"<< /Type /Page /Parent 2 0 R /MediaBox [0 0 612 792] /Resources << /Font << /F1 4 0 R >> >> /Contents 5 0 R >>",
        b"<< /Type /Font /Subtype /Type1 /BaseFont /Helvetica /Encoding /WinAnsiEncoding >>",
        b"<< /Length " + str(len(stream)).encode() + b" >>\nstream\n" + stream + b"\nendstream",
    ]
    pdf = bytearray(b"%PDF-1.4\n%\xe2\xe3\xcf\xd3\n")
    offsets = [0]
    for index, body in enumerate(objects, start=1):
        offsets.append(len(pdf)); pdf.extend(f"{index} 0 obj\n".encode()); pdf.extend(body); pdf.extend(b"\nendobj\n")
    xref_at = len(pdf)
    pdf.extend(f"xref\n0 {len(objects)+1}\n0000000000 65535 f \n".encode())
    for offset in offsets[1:]: pdf.extend(f"{offset:010d} 00000 n \n".encode())
    pdf.extend(f"trailer\n<< /Size {len(objects)+1} /Root 1 0 R >>\nstartxref\n{xref_at}\n%%EOF\n".encode())
    return bytes(pdf)
