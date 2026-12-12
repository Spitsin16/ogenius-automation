"""Allow built-in Direct buttons per scenario."""

import sqlalchemy as sa
from alembic import op


revision = "0007_direct_card_buttons"
down_revision = "0006_follow_recipient_index"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column(
        "scenarios", sa.Column("direct_card_buttons", sa.Boolean(), server_default=sa.false(), nullable=False)
    )
    op.alter_column("scenarios", "direct_card_buttons", server_default=None)


def downgrade():
    op.drop_column("scenarios", "direct_card_buttons")
