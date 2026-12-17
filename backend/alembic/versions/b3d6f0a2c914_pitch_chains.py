"""pitch chains: the reasoning behind an email, approved before the email is written

Revision ID: b3d6f0a2c914
Revises: a7e3c9d51f28
Create Date: 2026-12-10

Phase 1 (2/4). `pitch_chains` keeps, for one contact and offering, the signal (a sourced fact), the
likely need, the offering, the proof (a case study or result from our documents) and the ask, each
with its source and stored alternatives, the checks that failed, and who approved it. `drafts`
gains a nullable `pitch_chain_id`, so an email can be traced to the reasoning it was written from.
A new table and one nullable column; no existing value changes. The downgrade drops both.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "b3d6f0a2c914"
down_revision = "a7e3c9d51f28"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "pitch_chains",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("company_id", sa.Uuid(), nullable=False),
        sa.Column("contact_id", sa.Uuid(), nullable=False),
        sa.Column("product_id", sa.Uuid(), nullable=False),
        sa.Column("company_opportunity_id", sa.Uuid(), nullable=True),
        sa.Column("draft_type", sa.String(length=20), nullable=False),
        sa.Column("status", sa.String(length=12), nullable=False),
        sa.Column("links", postgresql.JSONB(), nullable=False),
        sa.Column("checks", postgresql.JSONB(), nullable=False),
        sa.Column("created_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("approved_by_user_id", sa.Uuid(), nullable=True),
        sa.Column("approved_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("model_used", sa.String(length=50), nullable=False),
        sa.Column("prompt_version", sa.String(length=20), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_pitch_chains")),
        sa.CheckConstraint(
            "status IN ('proposed', 'incomplete', 'approved', 'discarded')",
            name=op.f("ck_pitch_chains_status"),
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_pitch_chains_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["company_id"], ["companies.id"], name=op.f("fk_pitch_chains_company_id_companies")
        ),
        sa.ForeignKeyConstraint(
            ["contact_id"], ["contacts.id"], name=op.f("fk_pitch_chains_contact_id_contacts")
        ),
        sa.ForeignKeyConstraint(
            ["product_id"], ["products.id"], name=op.f("fk_pitch_chains_product_id_products")
        ),
        sa.ForeignKeyConstraint(
            ["company_opportunity_id"],
            ["company_opportunities.id"],
            name=op.f("fk_pitch_chains_company_opportunity_id_company_opportunities"),
        ),
        sa.ForeignKeyConstraint(
            ["created_by_user_id"],
            ["users.id"],
            name=op.f("fk_pitch_chains_created_by_user_id_users"),
            ondelete="SET NULL",
        ),
        sa.ForeignKeyConstraint(
            ["approved_by_user_id"],
            ["users.id"],
            name=op.f("fk_pitch_chains_approved_by_user_id_users"),
            ondelete="SET NULL",
        ),
    )
    for column in (
        "organization_id",
        "company_id",
        "contact_id",
        "product_id",
        "company_opportunity_id",
        "created_by_user_id",
        "approved_by_user_id",
    ):
        op.create_index(op.f(f"ix_pitch_chains_{column}"), "pitch_chains", [column])

    op.add_column("drafts", sa.Column("pitch_chain_id", sa.Uuid(), nullable=True))
    op.create_foreign_key(
        op.f("fk_drafts_pitch_chain_id_pitch_chains"),
        "drafts",
        "pitch_chains",
        ["pitch_chain_id"],
        ["id"],
    )
    op.create_index(op.f("ix_drafts_pitch_chain_id"), "drafts", ["pitch_chain_id"])


def downgrade() -> None:
    op.drop_index(op.f("ix_drafts_pitch_chain_id"), table_name="drafts")
    op.drop_constraint(op.f("fk_drafts_pitch_chain_id_pitch_chains"), "drafts", type_="foreignkey")
    op.drop_column("drafts", "pitch_chain_id")
    op.drop_table("pitch_chains")
