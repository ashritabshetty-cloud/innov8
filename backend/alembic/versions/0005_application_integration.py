"""Complete application persistence schema.

Revision ID: 0005_application_integration
Revises: 0004_simulation_config
"""
from alembic import op
import sqlalchemy as sa

revision = "0005_application_integration"
down_revision = "0004_simulation_config"
branch_labels = None
depends_on = None


def upgrade() -> None:
    # Keep existing facility rows and FK references while normalizing the table name.
    op.rename_table("datacenters", "data_centres")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Mumbai' WHERE code = 'MUM-WE-01'")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Pune' WHERE code = 'PUN-WE-02'")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Bengaluru' WHERE code = 'BLR-SO-03'")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Hyderabad' WHERE code = 'HYD-SO-04'")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Chennai' WHERE code = 'MAA-SO-05'")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Delhi NCR' WHERE code = 'DEL-NO-06'")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Kolkata' WHERE code = 'CCU-EA-07'")
    op.execute("UPDATE data_centres SET name = 'Simulated candidate site — Guwahati' WHERE code = 'GAU-NE-08'")
    op.create_table(
        "users",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("email", sa.String(320), nullable=False),
        sa.Column("password_hash", sa.String(255), nullable=False),
        sa.Column("role", sa.String(32), nullable=False, server_default="operator"),
        sa.Column("is_active", sa.Boolean(), nullable=False, server_default=sa.true()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("email", name="uq_users_email"),
        sa.CheckConstraint("role IN ('admin','operator','viewer')", name="ck_users_role"),
    )
    op.create_index("ix_users_email", "users", ["email"], unique=True)
    op.add_column("workloads", sa.Column("user_id", sa.Integer(), nullable=True))
    op.create_index("ix_workloads_user_id", "workloads", ["user_id"])
    op.create_foreign_key("fk_workloads_user_id_users", "workloads", "users", ["user_id"], ["id"], ondelete="SET NULL")
    op.create_check_constraint("ck_workloads_compute_positive", "workloads", "required_compute_units > 0")
    op.create_check_constraint("ck_workloads_power_positive", "workloads", "estimated_power_kw > 0")
    op.create_check_constraint("ck_workloads_duration_positive", "workloads", "duration_hours > 0")
    op.create_check_constraint("ck_workloads_deadline_after_start", "workloads", "deadline > earliest_start")
    op.create_check_constraint("ck_workloads_status", "workloads", "status IN ('pending','scheduled','running','completed','cancelled')")
    op.create_check_constraint("ck_datacentres_compute_positive", "data_centres", "total_compute_units > 0")
    op.create_check_constraint("ck_datacentres_power_positive", "data_centres", "max_power_kw > 0")
    op.create_check_constraint("ck_datacentres_pue_min", "data_centres", "pue >= 1")
    op.create_check_constraint("ck_datacentres_renewable_pct", "data_centres", "renewable_ppa_pct >= 0 AND renewable_ppa_pct <= 100")

    op.create_table(
        "carbon_predictions",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("grid_zone", sa.String(16), nullable=False),
        sa.Column("predicted_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("predicted_carbon_gco2_kwh", sa.Float(), nullable=False),
        sa.Column("confidence_low", sa.Float(), nullable=False),
        sa.Column("confidence_high", sa.Float(), nullable=False),
        sa.Column("renewable_pct", sa.Float(), nullable=True),
        sa.Column("model_name", sa.String(128), nullable=False),
        sa.Column("source_name", sa.String(256), nullable=False),
        sa.Column("source_timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.UniqueConstraint("grid_zone", "predicted_at", "model_name", "source_timestamp", name="uq_carbon_prediction_run_point"),
        sa.CheckConstraint("predicted_carbon_gco2_kwh >= 0", name="ck_carbon_prediction_nonnegative"),
        sa.CheckConstraint("confidence_low >= 0 AND confidence_high >= confidence_low", name="ck_carbon_prediction_confidence"),
        sa.CheckConstraint("renewable_pct IS NULL OR (renewable_pct >= 0 AND renewable_pct <= 100)", name="ck_carbon_prediction_renewable_pct"),
    )
    op.create_index("ix_carbon_predictions_zone", "carbon_predictions", ["grid_zone"])
    op.create_index("ix_carbon_predictions_predicted_at", "carbon_predictions", ["predicted_at"])

    op.create_table(
        "scheduling_results",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("workload_id", sa.Integer(), nullable=True),
        sa.Column("datacenter_id", sa.Integer(), nullable=True),
        sa.Column("user_id", sa.Integer(), nullable=True),
        sa.Column("status", sa.String(32), nullable=False),
        sa.Column("baseline_emissions_kg", sa.Float(), nullable=False),
        sa.Column("optimized_emissions_kg", sa.Float(), nullable=False),
        sa.Column("carbon_savings_kg", sa.Float(), nullable=False),
        sa.Column("savings_pct", sa.Float(), nullable=False),
        sa.Column("carbon_intensity_gco2_kwh", sa.Float(), nullable=True),
        sa.Column("energy_kwh", sa.Float(), nullable=True),
        sa.Column("scheduled_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("scheduled_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("deadline_met", sa.Boolean(), nullable=True),
        sa.Column("data_source", sa.String(256), nullable=False),
        sa.Column("rationale", sa.Text(), nullable=False, server_default=""),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["workload_id"], ["workloads.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["datacenter_id"], ["data_centres.id"], ondelete="SET NULL"),
        sa.ForeignKeyConstraint(["user_id"], ["users.id"], ondelete="SET NULL"),
        sa.CheckConstraint("baseline_emissions_kg >= 0 AND optimized_emissions_kg >= 0", name="ck_scheduling_result_emissions_nonnegative"),
        sa.CheckConstraint("status IN ('scheduled','infeasible','reoptimized')", name="ck_scheduling_result_status"),
    )
    op.create_index("ix_scheduling_results_workload_id", "scheduling_results", ["workload_id"])
    op.create_index("ix_scheduling_results_datacenter_id", "scheduling_results", ["datacenter_id"])
    op.create_index("ix_scheduling_results_user_id", "scheduling_results", ["user_id"])
    op.create_index("ix_scheduling_results_created_at", "scheduling_results", ["created_at"])

    op.create_table(
        "simulation_metrics",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("simulation_run_id", sa.Integer(), nullable=False),
        sa.Column("data_center_id", sa.Integer(), nullable=True),
        sa.Column("hour_offset", sa.Integer(), nullable=False),
        sa.Column("frame_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("baseline_energy_kwh", sa.Float(), nullable=False),
        sa.Column("optimized_energy_kwh", sa.Float(), nullable=False),
        sa.Column("baseline_emissions_kg", sa.Float(), nullable=False),
        sa.Column("optimized_emissions_kg", sa.Float(), nullable=False),
        sa.Column("active_workloads", sa.Integer(), nullable=False),
        sa.Column("average_carbon_intensity_gco2_kwh", sa.Float(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
        sa.ForeignKeyConstraint(["simulation_run_id"], ["simulation_runs.id"], ondelete="CASCADE"),
        sa.ForeignKeyConstraint(["data_center_id"], ["data_centres.id"], ondelete="SET NULL"),
        sa.UniqueConstraint("simulation_run_id", "hour_offset", name="uq_simulation_metric_run_hour"),
        sa.CheckConstraint("hour_offset >= 0", name="ck_sim_metric_hour_nonnegative"),
        sa.CheckConstraint("baseline_energy_kwh >= 0 AND optimized_energy_kwh >= 0", name="ck_sim_metric_energy_nonnegative"),
        sa.CheckConstraint("baseline_emissions_kg >= 0 AND optimized_emissions_kg >= 0", name="ck_sim_metric_emissions_nonnegative"),
        sa.CheckConstraint("active_workloads >= 0", name="ck_sim_metric_workloads_nonnegative"),
    )
    op.create_index("ix_simulation_metrics_run_id", "simulation_metrics", ["simulation_run_id"])
    op.create_index("ix_simulation_metrics_dc_id", "simulation_metrics", ["data_center_id"])


def downgrade() -> None:
    op.drop_table("simulation_metrics")
    op.drop_table("scheduling_results")
    op.drop_table("carbon_predictions")
    op.drop_constraint("ck_workloads_status", "workloads", type_="check")
    op.drop_constraint("ck_workloads_deadline_after_start", "workloads", type_="check")
    op.drop_constraint("ck_workloads_duration_positive", "workloads", type_="check")
    op.drop_constraint("ck_workloads_power_positive", "workloads", type_="check")
    op.drop_constraint("ck_workloads_compute_positive", "workloads", type_="check")
    op.drop_constraint("ck_datacentres_renewable_pct", "data_centres", type_="check")
    op.drop_constraint("ck_datacentres_pue_min", "data_centres", type_="check")
    op.drop_constraint("ck_datacentres_power_positive", "data_centres", type_="check")
    op.drop_constraint("ck_datacentres_compute_positive", "data_centres", type_="check")
    op.drop_constraint("fk_workloads_user_id_users", "workloads", type_="foreignkey")
    op.drop_index("ix_workloads_user_id", table_name="workloads")
    op.drop_column("workloads", "user_id")
    op.drop_index("ix_users_email", table_name="users")
    op.drop_table("users")
    op.rename_table("data_centres", "datacenters")
