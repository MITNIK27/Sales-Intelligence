"""activity log (who changed what) and seed packs (starter data applied once)

Revision ID: f1c8a4d6e2b3
Revises: e5b9d3a7c214
Create Date: 2026-12-01

`activity_log` keeps one short row per change to things people maintain by hand, starting with role
categories, so a small history can be shown and a deleted category can be put back. `seed_packs`
records which starter data has been applied to this database, so it is applied once and never again.
New tables only; no existing row changes. The downgrade drops both.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "f1c8a4d6e2b3"
down_revision = "e5b9d3a7c214"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "activity_log",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("entity_type", sa.String(length=30), nullable=False),
        sa.Column("entity_id", sa.Uuid(), nullable=False),
        sa.Column("action", sa.String(length=20), nullable=False),
        sa.Column("summary", sa.String(length=400), nullable=False),
        sa.Column("before", postgresql.JSONB(), nullable=True),
        sa.Column("after", postgresql.JSONB(), nullable=True),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_activity_log")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_activity_log_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_activity_log_user_id_users"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(op.f("ix_activity_log_organization_id"), "activity_log", ["organization_id"])
    op.create_index(op.f("ix_activity_log_entity_type"), "activity_log", ["entity_type"])
    op.create_index(op.f("ix_activity_log_entity_id"), "activity_log", ["entity_id"])
    op.create_index(op.f("ix_activity_log_user_id"), "activity_log", ["user_id"])

    op.create_table(
        "seed_packs",
        sa.Column("name", sa.String(length=60), nullable=False),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("applied_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("rows_added", sa.Integer(), nullable=False),
        sa.PrimaryKeyConstraint("name", "version", name=op.f("pk_seed_packs")),
    )


def downgrade() -> None:
    op.drop_table("seed_packs")
    op.drop_index(op.f("ix_activity_log_user_id"), table_name="activity_log")
    op.drop_index(op.f("ix_activity_log_entity_id"), table_name="activity_log")
    op.drop_index(op.f("ix_activity_log_entity_type"), table_name="activity_log")
    op.drop_index(op.f("ix_activity_log_organization_id"), table_name="activity_log")
    op.drop_table("activity_log")
