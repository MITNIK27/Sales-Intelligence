"""service heartbeats: whether the background worker is alive and what it is doing

Revision ID: e5b9d3a7c214
Revises: d4a7c2e9f150
Create Date: 2026-12-01

The worker writes one row (replaced every few seconds) so the app and a person on the server can
tell that it is alive, instead of guessing from a job that says "running". New table only; no
existing row changes. The downgrade drops the table.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e5b9d3a7c214"
down_revision = "d4a7c2e9f150"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "service_heartbeats",
        sa.Column("name", sa.String(length=50), nullable=False),
        sa.Column("last_seen_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("pid", sa.Integer(), nullable=True),
        sa.Column("details", postgresql.JSONB(), nullable=True),
        sa.PrimaryKeyConstraint("name", name=op.f("pk_service_heartbeats")),
    )


def downgrade() -> None:
    op.drop_table("service_heartbeats")
