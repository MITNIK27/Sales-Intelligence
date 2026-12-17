"""drafts: who made it, the AI's original text, and the text that was sent

Revision ID: a7e3c9d51f28
Revises: f1c8a4d6e2b3
Create Date: 2026-12-10

Phase 1 (1/4). Until now a draft's subject and body were overwritten by every edit, so neither the
model's original wording nor the exact text that went out was kept, and nothing said who made it.
Adds, all nullable:
- `created_by_user_id`: the signed-in person who generated it (null for older rows and for work
  nobody started, such as a scheduled run). Foreign key to users, SET NULL on delete, indexed.
- `generated_subject`, `generated_body`: the model's text, written once at generation and never
  changed by edits or rewrites.
- `sent_subject`, `sent_body`, `sent_at`: the text as it was when the rep logged it as sent.
Older rows keep nulls: what they originally said or sent cannot be known, so nothing is guessed.
Columns only; no existing value changes. The downgrade drops them.
"""

import sqlalchemy as sa
from alembic import op

revision = "a7e3c9d51f28"
down_revision = "f1c8a4d6e2b3"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.add_column("drafts", sa.Column("created_by_user_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_drafts_created_by_user_id_users"),
        "drafts",
        "users",
        ["created_by_user_id"],
        ["id"],
        ondelete="SET NULL",
    )
    op.create_index(op.f("ix_drafts_created_by_user_id"), "drafts", ["created_by_user_id"])
    op.add_column("drafts", sa.Column("generated_subject", sa.String(length=255), nullable=True))
    op.add_column("drafts", sa.Column("generated_body", sa.String(), nullable=True))
    op.add_column("drafts", sa.Column("sent_subject", sa.String(length=255), nullable=True))
    op.add_column("drafts", sa.Column("sent_body", sa.String(), nullable=True))
    op.add_column("drafts", sa.Column("sent_at", sa.DateTime(timezone=True), nullable=True))


def downgrade() -> None:
    op.drop_column("drafts", "sent_at")
    op.drop_column("drafts", "sent_body")
    op.drop_column("drafts", "sent_subject")
    op.drop_column("drafts", "generated_body")
    op.drop_column("drafts", "generated_subject")
    op.drop_index(op.f("ix_drafts_created_by_user_id"), table_name="drafts")
    op.drop_constraint(op.f("fk_drafts_created_by_user_id_users"), "drafts", type_="foreignkey")
    op.drop_column("drafts", "created_by_user_id")
