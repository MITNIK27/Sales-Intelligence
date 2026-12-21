"""Google Drive: each person's kept read-only permission

Revision ID: a7d3e9c2f518
Revises: f4c1a8e2d703
Create Date: 2026-12-21

Phase 11. With DRIVE_ACCESS=user a person allows read-only Drive, Sheets and Slides once in a
Google window; the lasting permission is kept here, encrypted with DRIVE_TOKEN_KEY (which is not
in the database), one row per person, so later checks never ask again. Deleted when the person is
switched off or the permission stops working. Additive only: `drive_access_grants` stays until a
later migration removes it (expand, then contract). The downgrade drops the table.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a7d3e9c2f518"
down_revision = "f4c1a8e2d703"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "drive_connections",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("account_email", sa.String(length=255), nullable=False),
        sa.Column("permission", sa.Text(), nullable=False),
        sa.Column("scopes", postgresql.JSONB(), nullable=False),
        sa.Column("last_used_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drive_connections")),
        sa.UniqueConstraint("user_id", name=op.f("uq_drive_connections_user_id")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_drive_connections_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_drive_connections_user_id_users"),
            ondelete="CASCADE",
        ),
    )
    op.create_index(
        op.f("ix_drive_connections_organization_id"), "drive_connections", ["organization_id"]
    )


def downgrade() -> None:
    op.drop_table("drive_connections")
