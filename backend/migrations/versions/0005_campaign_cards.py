"""Add optional captions and an image for the opening Direct card."""

import sqlalchemy as sa
from alembic import op


revision = "0005_campaign_cards"
down_revision = "0004_instagram_delivery"
branch_labels = None
depends_on = None


def upgrade():
    op.add_column("scenarios", sa.Column("opening_title", sa.String(80)))
    op.add_column("scenarios", sa.Column("opening_subtitle", sa.String(80)))
    op.add_column("scenarios", sa.Column("opening_image_url", sa.Text()))


def downgrade():
    op.drop_column("scenarios", "opening_image_url")
    op.drop_column("scenarios", "opening_subtitle")
    op.drop_column("scenarios", "opening_title")
