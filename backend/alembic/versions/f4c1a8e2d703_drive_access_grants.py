"""Google Drive: a person's own access for one check

Revision ID: f4c1a8e2d703
Revises: e2b7d4a9c351
Create Date: 2026-12-18

Phase 11. With DRIVE_ACCESS=user the manager who presses "Check now" gives read-only Google access
for that check. `drive_access_grants` holds it from the click until the worker starts the check
(the worker then deletes the row and keeps the access in memory only), so it never sits in the
job's payload. Rows left behind are deleted once their check ended or the access ran out. Additive
only; the downgrade drops the table.
"""

import sqlalchemy as sa
from alembic import op

revision = "f4c1a8e2d703"
down_revision = "e2b7d4a9c351"
branch_labels = None
depends_on = None


def upgrade() -> None:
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


def downgrade() -> None:
    op.drop_table("drive_access_grants")
