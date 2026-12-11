"""Track the source of each dry run."""

import sqlalchemy as sa
from alembic import op


revision = "0003_run_sources"
down_revision = "0002_scenarios"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "simulation_runs",
        sa.Column("source", sa.String(24), nullable=False, server_default="instagram_mock"),
    )
    op.alter_column("simulation_runs", "source", server_default=None)
    op.drop_constraint("simulation_runs_event_key_key", "simulation_runs", type_="unique")
    op.create_unique_constraint(
        "uq_simulation_runs_source_event", "simulation_runs", ["source", "event_key"]
    )


def downgrade():
    op.execute("""
        DO $$
        BEGIN
            IF EXISTS (SELECT 1 FROM simulation_runs WHERE source = 'instagram_webhook') THEN
                RAISE EXCEPTION 'Cannot downgrade with Instagram webhook history present';
            END IF;
        END
        $$;
    """)
    op.drop_constraint("uq_simulation_runs_source_event", "simulation_runs", type_="unique")
    op.create_unique_constraint("simulation_runs_event_key_key", "simulation_runs", ["event_key"])
    op.drop_column("simulation_runs", "source")
