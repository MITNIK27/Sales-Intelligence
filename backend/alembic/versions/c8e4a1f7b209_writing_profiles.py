"""writing profiles: each person's writing style, and the team default, in versions

Revision ID: c8e4a1f7b209
Revises: b3d6f0a2c914
Create Date: 2026-12-11

Phase 1 (3/4). `writing_profiles` keeps, per person (or, with no user, for the team), numbered
versions of how they write: what they told us, the fields they chose, the rules, phrases and
templates a model proposed from it, the checks code ran, and who approved it. `drafts` gains a
nullable `writing_profile_id`: the approved style a draft was written with. A new table and one
nullable column; no existing value changes. The downgrade drops both.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "c8e4a1f7b209"
down_revision = "b3d6f0a2c914"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "writing_profiles",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("description", sa.Text(), nullable=False),
        sa.Column("example_emails", postgresql.JSONB(), nullable=False),
        sa.Column("tone", sa.String(length=10), nullable=False),
        sa.Column("max_lines", sa.Integer(), nullable=False),
        sa.Column("greeting", sa.String(length=80), nullable=False),
        sa.Column("sign_off", sa.String(length=200), nullable=False),
        sa.Column("preferred_ask", sa.String(length=200), nullable=False),
        sa.Column("audience_roles", postgresql.JSONB(), nullable=False),
        sa.Column("rules", postgresql.JSONB(), nullable=False),
        sa.Column("phrases_use", postgresql.JSONB(), nullable=False),
        sa.Column("phrases_avoid", postgresql.JSONB(), nullable=False),
        sa.Column("templates", postgresql.JSONB(), nullable=False),
        sa.Column("checks", postgresql.JSONB(), nullable=False),
        sa.Column("edited", sa.Boolean(), nullable=False),
        sa.Column("based_on_version", sa.Integer(), nullable=True),
        sa.Column("change_request", sa.String(length=500), nullable=True),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("model_used", sa.String(length=50), nullable=False),
        sa.Column("prompt_version", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_writing_profiles")),
        sa.CheckConstraint(
            "status IN ('proposed', 'approved', 'discarded')",
            name=op.f("ck_writing_profiles_status"),
        ),
        sa.CheckConstraint(
            "tone IN ('plain', 'warm', 'formal')", name=op.f("ck_writing_profiles_tone")
        ),
        sa.CheckConstraint(
            "max_lines BETWEEN 4 AND 10", name=op.f("ck_writing_profiles_max_lines")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_writing_profiles_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"], ["users.id"], name=op.f("fk_writing_profiles_user_id_users")
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_writing_profiles_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_writing_profiles_approved_by_user_id_users"),
            ondelete="SET NULL",
        ),
    )
    for column in ("organization_id", "user_id", "created_by_user_id", "approved_by_user_id"):
        op.create_index(op.f(f"ix_writing_profiles_{column}"), "writing_profiles", [column])
    # A version number is used once per person, and once for the team default (no user).
    op.create_index(
        "uq_writing_profiles_user_version",
        "writing_profiles",
        ["organization_id", "user_id", "version"],
        unique=True,
        postgresql_where=sa.text("user_id IS NOT NULL"),
    )
    op.create_index(
        "uq_writing_profiles_team_version",
        "writing_profiles",
        ["organization_id", "version"],
        unique=True,
        postgresql_where=sa.text("user_id IS NULL"),
    )

    op.add_column("drafts", sa.Column("writing_profile_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_drafts_writing_profile_id_writing_profiles"),
        "drafts",
        "writing_profiles",
        ["writing_profile_id"],
        ["id"],
    )
    op.create_index(op.f("ix_drafts_writing_profile_id"), "drafts", ["writing_profile_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_drafts_writing_profile_id"), table_name="drafts")
    op.drop_constraint(
        op.f("fk_drafts_writing_profile_id_writing_profiles"), "drafts", type_="foreignkey"
    )
    op.drop_column("drafts", "writing_profile_id")
    op.drop_table("writing_profiles")
