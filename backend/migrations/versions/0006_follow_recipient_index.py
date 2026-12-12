"""Index open follow requests by recipient."""

from alembic import op


revision = "0006_follow_recipient_index"
down_revision = "0005_campaign_cards"
branch_labels = None
depends_on = None


def upgrade():
    op.create_index("ix_follow_requests_recipient_id", "follow_requests", ["recipient_id"])


def downgrade():
    op.drop_index("ix_follow_requests_recipient_id", table_name="follow_requests")
