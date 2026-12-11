"""Create the event registration table."""

from alembic import op
import sqlalchemy as sa


revision = "0001_received_events"
down_revision = None
branch_labels = None
depends_on = None


def upgrade():
    op.create_table(
        "received_events",
        sa.Column("source", sa.String(40), nullable=False),
        sa.Column("event_key", sa.String(255), nullable=False),
        sa.Column("received_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False),
        sa.PrimaryKeyConstraint("source", "event_key"),
    )


def downgrade():
    op.drop_table("received_events")
