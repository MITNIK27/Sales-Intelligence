"""users.guide_seen_at: when a person was first shown the guide

Revision ID: e7b2c4d9a1f3
Revises: d4f1b7e2a930
Create Date: 2026-12-23

The owner asked that every person, new or long signed up, lands on About SI once after this
release, and never again. The column starts empty for everyone, so each existing person sees the
guide at their next visit; the app fills it the first time it shows it.

Expand only: one nullable column, no row changes. The downgrade drops it (the only loss is that
people would see the guide once more).
"""

import sqlalchemy as sa
from alembic import op

revision = "e7b2c4d9a1f3"
down_revision = "d4f1b7e2a930"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("users", sa.Column("guide_seen_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("users", "guide_seen_at")
