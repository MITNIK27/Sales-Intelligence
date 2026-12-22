"""knowledge search: conversations on the Our Offerings search and the answers they got

Revision ID: a7d3f9c1b254
Revises: b5e8c1f3a926
Create Date: 2026-12-22

Phase 12. A person asks a question about a market or a technology and gets an answer written from
our own documents and offerings. `knowledge_threads` is one conversation (a first question and its
follow-ups); `knowledge_turns` is each question with the checked answer and a copy of every source
it cited, so it can be shown as it was. Each person sees their own.

New tables only; no existing row changes and nothing is backfilled. The downgrade drops both.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "a7d3f9c1b254"
down_revision = "b5e8c1f3a926"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "knowledge_threads",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("user_id", sa.Uuid(), nullable=True),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("business_units", postgresql.JSONB(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_threads")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_knowledge_threads_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["user_id"],
            ["users.id"],
            name=op.f("fk_knowledge_threads_user_id_users"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(
        "ix_knowledge_threads_org_user_updated",
        "knowledge_threads",
        ["organization_id", "user_id", "updated_at"],
    )
    op.create_index(op.f("ix_knowledge_threads_user_id"), "knowledge_threads", ["user_id"])

    op.create_table(
        "knowledge_turns",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("thread_id", sa.Uuid(), nullable=False),
        sa.Column("position", sa.Integer(), nullable=False),
        sa.Column("question", sa.String(length=500), nullable=False),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("answer", postgresql.JSONB(), nullable=False),
        sa.Column("sources", postgresql.JSONB(), nullable=False),
        sa.Column("error", sa.Text(), nullable=True),
        sa.Column("model_used", sa.String(length=50), nullable=True),
        sa.Column("prompt_version", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_knowledge_turns")),
        sa.ForeignKeyConstraint(
            ["thread_id"],
            ["knowledge_threads.id"],
            name=op.f("fk_knowledge_turns_thread_id_knowledge_threads"),
            ondelete="CASCADE",
        ),
        sa.UniqueConstraint("thread_id", "position", name=op.f("uq_knowledge_turns_thread_id")),
        sa.CheckConstraint("status IN ('ok', 'failed')", name=op.f("ck_knowledge_turns_status")),
    )
    op.create_index(op.f("ix_knowledge_turns_thread_id"), "knowledge_turns", ["thread_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_knowledge_turns_thread_id"), table_name="knowledge_turns")
    op.drop_table("knowledge_turns")
    op.drop_index(op.f("ix_knowledge_threads_user_id"), table_name="knowledge_threads")
    op.drop_index("ix_knowledge_threads_org_user_updated", table_name="knowledge_threads")
    op.drop_table("knowledge_threads")
