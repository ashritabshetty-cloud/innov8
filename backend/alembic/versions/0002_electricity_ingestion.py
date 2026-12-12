"""Add ElectricityData, EnergyMix, and DataSource ingestion tables

Revision ID: 0002_electricity_ingestion
Revises: 0001_initial_schema
Create Date: 2026-12-10 18:30:00.000000

"""
from typing import Sequence, Union

from alembic import op
import sqlalchemy as sa


revision: str = "0002_electricity_ingestion"
down_revision: Union[str, None] = "0001_initial_schema"
branch_labels: Union[str, Sequence[str], None] = None
depends_on: Union[str, Sequence[str], None] = None


def upgrade() -> None:
    op.create_table(
        "electricity_data",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("region", sa.String(length=64), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("demand_mw", sa.Float(), nullable=True),
        sa.Column("generation_mw", sa.Float(), nullable=True),
        sa.Column("renewable_generation_mw", sa.Float(), nullable=True),
        sa.Column("carbon_intensity", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=128), nullable=False),
        sa.Column("is_estimated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("data_type", sa.String(length=32), nullable=False, server_default="actual"),
        sa.Column("granularity", sa.String(length=32), nullable=False, server_default="hourly"),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "region",
            "timestamp",
            "source",
            "data_type",
            name="uq_electricity_region_ts_source_type",
        ),
    )
    op.create_index("ix_electricity_data_id", "electricity_data", ["id"], unique=False)
    op.create_index("ix_electricity_data_region", "electricity_data", ["region"], unique=False)
    op.create_index("ix_electricity_data_timestamp", "electricity_data", ["timestamp"], unique=False)
    op.create_index("ix_electricity_data_source", "electricity_data", ["source"], unique=False)
    op.create_index(
        "ix_electricity_region_timestamp",
        "electricity_data",
        ["region", "timestamp"],
        unique=False,
    )

    op.create_table(
        "energy_mix",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("region", sa.String(length=64), nullable=False),
        sa.Column("timestamp", sa.DateTime(timezone=True), nullable=False),
        sa.Column("coal_mw", sa.Float(), nullable=True),
        sa.Column("gas_mw", sa.Float(), nullable=True),
        sa.Column("hydro_mw", sa.Float(), nullable=True),
        sa.Column("solar_mw", sa.Float(), nullable=True),
        sa.Column("wind_mw", sa.Float(), nullable=True),
        sa.Column("nuclear_mw", sa.Float(), nullable=True),
        sa.Column("other_mw", sa.Float(), nullable=True),
        sa.Column("source", sa.String(length=128), nullable=False, server_default="unknown"),
        sa.Column("is_estimated", sa.Boolean(), nullable=False, server_default=sa.false()),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
        sa.UniqueConstraint(
            "region",
            "timestamp",
            "source",
            name="uq_energy_mix_region_ts_source",
        ),
    )
    op.create_index("ix_energy_mix_id", "energy_mix", ["id"], unique=False)
    op.create_index("ix_energy_mix_region", "energy_mix", ["region"], unique=False)
    op.create_index("ix_energy_mix_timestamp", "energy_mix", ["timestamp"], unique=False)
    op.create_index(
        "ix_energy_mix_region_timestamp",
        "energy_mix",
        ["region", "timestamp"],
        unique=False,
    )

    op.create_table(
        "data_sources",
        sa.Column("id", sa.Integer(), nullable=False),
        sa.Column("name", sa.String(length=128), nullable=False),
        sa.Column("endpoint", sa.String(length=512), nullable=False),
        sa.Column("status", sa.String(length=32), nullable=False, server_default="unconfigured"),
        sa.Column("last_successful_sync", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_error", sa.Text(), nullable=True),
        sa.Column("attribution", sa.String(length=256), nullable=False),
        sa.Column("update_frequency", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id"),
    )
    op.create_index("ix_data_sources_id", "data_sources", ["id"], unique=False)
    op.create_index("ix_data_sources_name", "data_sources", ["name"], unique=True)


def downgrade() -> None:
    op.drop_table("data_sources")
    op.drop_table("energy_mix")
    op.drop_table("electricity_data")
