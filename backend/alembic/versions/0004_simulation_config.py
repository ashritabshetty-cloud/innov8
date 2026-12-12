"""Persist digital twin simulation controls."""
from alembic import op
import sqlalchemy as sa

revision = "0004_simulation_config"
down_revision = "0003_intelligent_scheduler"
branch_labels = None
depends_on = None

def upgrade() -> None:
    op.add_column("simulation_runs", sa.Column("config_json", sa.JSON(), nullable=False, server_default="{}"))

def downgrade() -> None:
    op.drop_column("simulation_runs", "config_json")
