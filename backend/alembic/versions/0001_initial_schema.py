"""Initial schema for GreenSched AI

Revision ID: 0001_initial_schema
Revises:
Create Date: 2026-12-10 00:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0001_initial_schema"
down_revision: Union[str, None] = None
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "datacenters",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("code", sa.String(length=32), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("city", sa.String(length=64), nullable=False),
        sa.Column("state", sa.String(length=64), nullable=False),
        sa.Column("grid_zone", sa.String(length=16), nullable=False),
        sa.Column("latitude", sa.Float(), nullable=False),
        sa.Column("longitude", sa.Float(), nullable=False),
        sa.Column("total_compute_units", sa.Integer(), nullable=False),
        sa.Column("max_power_kw", sa.Float(), nullable=False),
        sa.Column("pue", sa.Float(), nullable=False),
        sa.Column("base_latency_ms", sa.Float(), nullable=False),
        sa.Column("renewable_ppa_pct", sa.Float(), nullable=False),
        sa.Column("tier", sa.String(length=32), nullable=False),
        sa.Column("data_residency_zone", sa.String(length=32), nullable=False),
        sa.Column("is_active", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_datacenters_id", "datacenters", ["id"], unique=False)
    op.create_index("ix_datacenters_code", "datacenters", ["code"], unique=True)
    op.create_index("ix_datacenters_grid_zone", "datacenters", ["grid_zone"], unique=False)

    op.create_table(
        "grid_telemetry",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("grid_zone", sa.String(length=16), nullable=False),
        sa.Column("recorded_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("carbon_intensity_gco2_kwh", sa.Float(), nullable=False),
        sa.Column("renewable_pct", sa.Float(), nullable=False),
        sa.Column("solar_mw", sa.Float(), nullable=False),
        sa.Column("wind_mw", sa.Float(), nullable=False),
        sa.Column("hydro_mw", sa.Float(), nullable=False),
        sa.Column("thermal_mw", sa.Float(), nullable=False),
        sa.Column("nuclear_mw", sa.Float(), nullable=False),
        sa.Column("demand_mw", sa.Float(), nullable=False),
        sa.Column("temperature_c", sa.Float(), nullable=False),
        sa.Column("is_fallback", sa.Boolean(), nullable=False),
        sa.Column("source_name", sa.String(length=256), nullable=False),
        sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_grid_telemetry_id", "grid_telemetry", ["id"], unique=False)
    op.create_index("ix_grid_telemetry_grid_zone", "grid_telemetry", ["grid_zone"], unique=False)
    op.create_index("ix_grid_telemetry_recorded_at", "grid_telemetry", ["recorded_at"], unique=False)
    op.create_index(
        "ix_grid_zone_recorded_at",
        "grid_telemetry",
        ["grid_zone", "recorded_at"],
        unique=False,
    )

    op.create_table(
        "workloads",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("workload_type", sa.String(length=64), nullable=False),
        sa.Column("priority", sa.String(length=32), nullable=False),
        sa.Column("required_compute_units", sa.Integer(), nullable=False),
        sa.Column("estimated_power_kw", sa.Float(), nullable=False),
        sa.Column("duration_hours", sa.Integer(), nullable=False),
        sa.Column("earliest_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("deadline", sa.DateTime(timezone=True), nullable=False),
        sa.Column("max_latency_ms", sa.Float(), nullable=False),
        sa.Column("eligible_zones", sa.JSON(), nullable=False),
        sa.Column("preferred_datacenter_id", sa.Integer(), nullable=True),
        sa.Column("assigned_datacenter_id", sa.Integer(), nullable=True),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("status", sa.String(length=32), nullable=False),
        sa.Column("baseline_emissions_kg", sa.Float(), nullable=False),
        sa.Column("optimized_emissions_kg", sa.Float(), nullable=False),
        sa.Column("carbon_savings_kg", sa.Float(), nullable=False),
        sa.Column("savings_pct", sa.Float(), nullable=False),
        sa.Column("is_interruptible", sa.Boolean(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["assigned_datacenter_id"], ["datacenters.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["preferred_datacenter_id"], ["datacenters.id"], ondelete="SET NULL"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_workloads_id", "workloads", ["id"], unique=False)
    op.create_index("ix_workloads_workload_type", "workloads", ["workload_type"], unique=False)
    op.create_index("ix_workloads_assigned_datacenter_id", "workloads", ["assigned_datacenter_id"], unique=False)
    op.create_index("ix_workloads_status", "workloads", ["status"], unique=False)

    op.create_table(
        "schedule_recommendations",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("workload_id", sa.Integer(), nullable=False),
        sa.Column("datacenter_id", sa.Integer(), nullable=False),
        sa.Column("recommended_start", sa.DateTime(timezone=True), nullable=False),
        sa.Column("recommended_end", sa.DateTime(timezone=True), nullable=False),
        sa.Column("predicted_avg_carbon_gco2_kwh", sa.Float(), nullable=False),
        sa.Column("expected_emissions_kg", sa.Float(), nullable=False),
        sa.Column("baseline_emissions_kg", sa.Float(), nullable=False),
        sa.Column("carbon_savings_kg", sa.Float(), nullable=False),
        sa.Column("savings_pct", sa.Float(), nullable=False),
        sa.Column("capacity_headroom_units", sa.Integer(), nullable=False),
        sa.Column("latency_ms", sa.Float(), nullable=False),
        sa.Column("score", sa.Float(), nullable=False),
        sa.Column("is_selected", sa.Boolean(), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False),
        sa.Column("forecast_source", sa.String(length=256), nullable=False),
        sa.Column("forecast_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.ForeignKeyConstraint(["datacenter_id"], ["datacenters.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["workload_id"], ["workloads.id"], ondelete="CASCADE"),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_schedule_recommendations_id", "schedule_recommendations", ["id"], unique=False)
    op.create_index("ix_schedule_recommendations_workload_id", "schedule_recommendations", ["workload_id"], unique=False)
    op.create_index("ix_schedule_recommendations_datacenter_id", "schedule_recommendations", ["datacenter_id"], unique=False)

    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=160), nullable=False),
        sa.Column("scenario_type", sa.String(length=64), nullable=False),
        sa.Column("duration_hours", sa.Integer(), nullable=False),
        sa.Column("workload_count", sa.Integer(), nullable=False),
        sa.Column("grid_zone_filter", sa.String(length=32), nullable=False),
        sa.Column("baseline_emissions_kg", sa.Float(), nullable=False),
        sa.Column("optimized_emissions_kg", sa.Float(), nullable=False),
        sa.Column("carbon_savings_kg", sa.Float(), nullable=False),
        sa.Column("savings_pct", sa.Float(), nullable=False),
        sa.Column("baseline_sla_met_pct", sa.Float(), nullable=False),
        sa.Column("optimized_sla_met_pct", sa.Float(), nullable=False),
        sa.Column("avg_wait_hours", sa.Float(), nullable=False),
        sa.Column("peak_power_kw", sa.Float(), nullable=False),
        sa.Column("summary_json", sa.JSON(), nullable=False),
        sa.Column("timeline_json", sa.JSON(), nullable=False),
        sa.Column("datacenter_utilization_json", sa.JSON(), nullable=False),
        sa.Column("data_source", sa.String(length=256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_simulation_runs_id", "simulation_runs", ["id"], unique=False)

    op.create_table(
        "audit_logs",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("entity_type", sa.String(length=64), nullable=False),
        sa.Column("entity_id", sa.String(length=64), nullable=True),
        sa.Column("message", sa.Text(), nullable=False),
        sa.Column("details_json", sa.JSON(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_audit_logs_id", "audit_logs", ["id"], unique=False)
    op.create_index("ix_audit_logs_event_type", "audit_logs", ["event_type"], unique=False)
    op.create_index("ix_audit_logs_created_at", "audit_logs", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_table("audit_logs")
    op.drop_table("simulation_runs")
    op.drop_table("schedule_recommendations")
    op.drop_table("workloads")
    op.drop_table("grid_telemetry")
    op.drop_table("datacenters")
