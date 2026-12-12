"""Add CPU/RAM/Energy columns and scheduler_history table

Revision ID: 0003_intelligent_scheduler
Revises: 0002_electricity_ingestion
Create Date: 2026-12-10 14:00:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0003_intelligent_scheduler"
down_revision: Union[str, None] = "0002_electricity_ingestion"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.add_column(
        "datacenters",
        sa.Column("total_cpu_cores", sa.Integer(), nullable=False, server_default="1024"),
    )
    op.add_column(
        "datacenters",
        sa.Column("total_ram_gb", sa.Integer(), nullable=False, server_default="4096"),
    )
    op.add_column(
        "workloads",
        sa.Column("cpu_cores_required", sa.Integer(), nullable=False, server_default="32"),
    )
    op.add_column(
        "workloads",
        sa.Column("ram_gb_required", sa.Integer(), nullable=False, server_default="128"),
    )
    op.add_column(
        "workloads",
        sa.Column("estimated_energy_kwh", sa.Float(), nullable=False, server_default="100.0"),
    )

    op.create_table(
        "scheduler_history",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("run_type", sa.String(length=32), nullable=False),
        sa.Column("workload_name", sa.String(length=160), nullable=False),
        sa.Column("feasible", sa.Boolean(), nullable=False),
        sa.Column("deadline_status", sa.String(length=48), nullable=False),
        sa.Column("selected_location", sa.String(length=64), nullable=True),
        sa.Column("selected_grid_zone", sa.String(length=16), nullable=True),
        sa.Column("selected_window_start", sa.DateTime(timezone=True), nullable=True),
        sa.Column("selected_window_end", sa.DateTime(timezone=True), nullable=True),
        sa.Column("expected_emissions_kg", sa.Float(), nullable=True),
        sa.Column("baseline_emissions_kg", sa.Float(), nullable=True),
        sa.Column("carbon_savings_kg", sa.Float(), nullable=False),
        sa.Column("savings_pct", sa.Float(), nullable=False),
        sa.Column("baseline_valid", sa.Boolean(), nullable=False),
        sa.Column("recommendation_reason", sa.Text(), nullable=False),
        sa.Column("original_plan_json", sa.JSON(), nullable=True),
        sa.Column("optimized_plan_json", sa.JSON(), nullable=True),
        sa.Column("alternatives_json", sa.JSON(), nullable=False),
        sa.Column("data_source", sa.String(length=256), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_scheduler_history_id", "scheduler_history", ["id"], unique=False)
    op.create_index("ix_scheduler_history_run_type", "scheduler_history", ["run_type"], unique=False)
    op.create_index("ix_scheduler_history_created_at", "scheduler_history", ["created_at"], unique=False)


def downgrade() -> None:
    op.drop_table("scheduler_history")
    op.drop_column("workloads", "estimated_energy_kwh")
    op.drop_column("workloads", "ram_gb_required")
    op.drop_column("workloads", "cpu_cores_required")
    op.drop_column("datacenters", "total_ram_gb")
    op.drop_column("datacenters", "total_cpu_cores")
