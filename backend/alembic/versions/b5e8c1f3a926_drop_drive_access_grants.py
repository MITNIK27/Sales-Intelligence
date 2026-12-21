"""Google Drive: drop the one-check access table

Revision ID: b5e8c1f3a926
Revises: a7d3e9c2f518
Create Date: 2026-12-21

Phase 11, the contract step after a7d3e9c2f518. `drive_access_grants` held an hour's Google access
for one check, from the click until the worker started it. Since a7d3e9c2f518 each person's
permission is kept in `drive_connections` and nothing writes to or reads this table, so it is
dropped. Any rows still in it are accesses Google stopped accepting within the hour they were
given, so nothing of use is lost. The downgrade puts the table back, empty, exactly as f4c1a8e2d703
made it.
"""

import sqlalchemy as sa
from alembic import op

revision = "b5e8c1f3a926"
down_revision = "a7d3e9c2f518"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.drop_index(op.f("ix_drive_access_grants_created_by"), table_name="drive_access_grants")
    op.drop_index(op.f("ix_drive_access_grants_expires_at"), table_name="drive_access_grants")
    op.drop_index(op.f("ix_drive_access_grants_organization_id"), table_name="drive_access_grants")
    op.drop_table("drive_access_grants")


def downgrade() -> None:
    op.create_table(
        "drive_access_grants",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("job_id", sa.Uuid(), nullable=False),
        sa.Column("account_email", sa.String(length=255), nullable=False),
        sa.Column("access_token", sa.Text(), nullable=False),
        sa.Column("expires_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drive_access_grants")),
        sa.UniqueConstraint("job_id", name=op.f("uq_drive_access_grants_job_id")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_drive_access_grants_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["job_id"],
            ["jobs.id"],
            name=op.f("fk_drive_access_grants_job_id_jobs"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_drive_access_grants_created_by_users")
        ),
    )
    op.create_index(
        op.f("ix_drive_access_grants_organization_id"), "drive_access_grants", ["organization_id"]
    )
    op.create_index(
        op.f("ix_drive_access_grants_expires_at"), "drive_access_grants", ["expires_at"]
    )
    op.create_index(
        op.f("ix_drive_access_grants_created_by"), "drive_access_grants", ["created_by"]
    )
