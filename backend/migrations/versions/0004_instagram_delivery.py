"""Add optional live delivery and follow requests."""

import sqlalchemy as sa
from alembic import op


revision = "0004_instagram_delivery"
down_revision = "0003_run_sources"
branch_labels = None
depends_on = None


def upgrade():
    for field in ("live_enabled", "require_follow"):
        op.add_column(
            "scenarios", sa.Column(field, sa.Boolean(), server_default=sa.false(), nullable=False)
        )
        op.alter_column("scenarios", field, server_default=None)
    op.add_column("scenarios", sa.Column("follow_prompt", sa.Text()))
    op.add_column("scenarios", sa.Column("follow_retry", sa.Text()))
    op.create_table(
        "follow_requests",
        sa.Column("code", sa.String(24), primary_key=True),
        sa.Column("run_id", sa.Integer(), sa.ForeignKey("simulation_runs.id"), unique=True, nullable=False),
        sa.Column("recipient_id", sa.String(255)),
    )


def downgrade():
    op.drop_table("follow_requests")
    op.drop_column("scenarios", "follow_retry")
    op.drop_column("scenarios", "follow_prompt")
    op.drop_column("scenarios", "require_follow")
    op.drop_column("scenarios", "live_enabled")
