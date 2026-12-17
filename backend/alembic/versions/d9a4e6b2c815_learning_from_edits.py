"""learning from edits: what was changed before sending, each person's choice, and learned rules

Revision ID: d9a4e6b2c815
Revises: c8e4a1f7b209
Create Date: 2026-12-11

Phase 1 (4/4). `drafts` gains who logged it as sent (`sent_by_user_id`) and how much of the AI's
text was changed (`edit_share`, `lines_added`, `lines_removed`), all nullable: older drafts stay
empty, since nothing is guessed. Three new tables: `writing_learning_settings` (each person's
choice: learning on or off, how often, and a separate consent to share for training),
`style_learning_runs` (each reading of a person's edits) and `learned_style_rules` (the rules it
proposed, and the person's decision on each). Additive only; the downgrade drops them.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "d9a4e6b2c815"
down_revision = "c8e4a1f7b209"
branch_labels = None
depends_on = None

_CADENCES = "('every_5', 'weekly', 'monthly', 'manual')"


def _org_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["organization_id"],
        ["organizations.id"],
        name=op.f(f"fk_{table}_organization_id_organizations"),
    )


def _user_fk(table: str) -> sa.ForeignKeyConstraint:
    return sa.ForeignKeyConstraint(
        ["user_id"], ["users.id"], name=op.f(f"fk_{table}_user_id_users")
    )


def _stamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.add_column("drafts", sa.Column("sent_by_user_id", sa.Uuid(), nullable=True))
    op.add_column("drafts", sa.Column("edit_share", sa.Float(), nullable=True))
    op.add_column("drafts", sa.Column("lines_added", sa.Integer(), nullable=True))
    op.add_column("drafts", sa.Column("lines_removed", sa.Integer(), nullable=True))
    op.create_foreign_key(
        op.f("fk_drafts_sent_by_user_id_users"),
        "drafts",
        "users",
        ["sent_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_drafts_sent_by_user_id"), "drafts", ["sent_by_user_id"])

    op.create_table(
        "writing_learning_settings",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("learn_from_edits", sa.Boolean(), nullable=False),
        sa.Column("cadence", sa.String(length=10), nullable=False),
        sa.Column("share_for_training", sa.Boolean(), nullable=False),
        sa.Column("enabled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_run_at", sa.DateTime(timezone=True), nullable=True),
        *_stamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_writing_learning_settings")),
        sa.UniqueConstraint("user_id", name=op.f("uq_writing_learning_settings_user_id")),
        sa.CheckConstraint(
            f"cadence IN {_CADENCES}", name=op.f("ck_writing_learning_settings_cadence")
        ),
        _org_fk("writing_learning_settings"),
        _user_fk("writing_learning_settings"),
    )
    op.create_index(
        op.f("ix_writing_learning_settings_organization_id"),
        "writing_learning_settings",
        ["organization_id"],
    )

    op.create_table(
        "style_learning_runs",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("trigger", sa.String(length=10), nullable=False),
        sa.Column("draft_ids", postgresql.JSONB(), nullable=False),
        sa.Column("example_draft_ids", postgresql.JSONB(), nullable=False),
        sa.Column("checks", postgresql.JSONB(), nullable=False),
        sa.Column("error", sa.String(length=500), nullable=True),
        sa.Column("model_used", sa.String(length=50), nullable=False),
        sa.Column("prompt_version", sa.String(length=20), nullable=True),
        *_stamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_style_learning_runs")),
        sa.CheckConstraint(
            "status IN ('done', 'no_edits', 'failed')",
            name=op.f("ck_style_learning_runs_status"),
        ),
        sa.CheckConstraint(f"trigger IN {_CADENCES}", name=op.f("ck_style_learning_runs_trigger")),
        _org_fk("style_learning_runs"),
        _user_fk("style_learning_runs"),
    )
    for column in ("organization_id", "user_id"):
        op.create_index(op.f(f"ix_style_learning_runs_{column}"), "style_learning_runs", [column])

    op.create_table(
        "learned_style_rules",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=False),
        sa.Column("run_id", sa.Uuid(), nullable=False),
        sa.Column("text", sa.String(length=200), nullable=False),
        sa.Column("original_text", sa.String(length=200), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("decided_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("model_used", sa.String(length=50), nullable=False),
        sa.Column("prompt_version", sa.String(length=20), nullable=True),
        *_stamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_learned_style_rules")),
        sa.CheckConstraint(
            "status IN ('proposed', 'accepted', 'removed')",
            name=op.f("ck_learned_style_rules_status"),
        ),
        _org_fk("learned_style_rules"),
        _user_fk("learned_style_rules"),
        sa.ForeignKeyConstraint(
            ["run_id"],
            ["style_learning_runs.id"],
            name=op.f("fk_learned_style_rules_run_id_style_learning_runs"),
        ),
    )
    for column in ("organization_id", "user_id", "run_id"):
        op.create_index(op.f(f"ix_learned_style_rules_{column}"), "learned_style_rules", [column])


def downgrade() -> None:
    op.drop_table("learned_style_rules")
    op.drop_table("style_learning_runs")
    op.drop_table("writing_learning_settings")
    op.drop_index(op.f("ix_drafts_sent_by_user_id"), table_name="drafts")
    op.drop_constraint(op.f("fk_drafts_sent_by_user_id_users"), "drafts", type_="foreignkey")
    for column in ("lines_removed", "lines_added", "edit_share", "sent_by_user_id"):
        op.drop_column("drafts", column)
