"""Add configurable scenarios and the simulation journal."""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql


revision = "0002_scenarios"
down_revision = "0001_received_events"
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "scenarios",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("name", sa.String(100), nullable=False),
        sa.Column("enabled", sa.Boolean(), nullable=False),
        sa.Column("priority", sa.Integer(), nullable=False),
        sa.Column("media_type", sa.String(8), nullable=False),
        sa.Column("media_ids", postgresql.JSONB(), nullable=False),
        sa.Column("match_mode", sa.String(10), nullable=False),
        sa.Column("keywords", postgresql.JSONB(), nullable=False),
        sa.Column("public_reply", sa.Text()),
        sa.Column("direct_reply", sa.Text()),
        sa.Column("direct_url", sa.Text()),
    )
    op.create_table(
        "simulation_runs",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_key", sa.String(255), nullable=False, unique=True),
        sa.Column("comment", sa.Text(), nullable=False),
        sa.Column("media_type", sa.String(8), nullable=False),
        sa.Column("media_id", sa.String(255)),
        sa.Column("scenario_id", sa.Integer()),
        sa.Column("scenario_name", sa.String(100)),
        sa.Column("keyword", sa.String(100)),
        sa.Column("actions", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False, server_default=sa.func.now()),
    )


def downgrade():
    op.drop_table("simulation_runs")
    op.drop_table("scenarios")
