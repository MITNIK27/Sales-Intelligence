"""Google Drive links as a source of documents

Revision ID: e2b7d4a9c351
Revises: d9a4e6b2c815
Create Date: 2026-12-17

Phase 11 (1/4). Two new tables: `drive_sources` (a link a person added, or one found inside a
sheet, with its business unit and whether the service account can open it) and `drive_files` (each
file a link led to, what was done with it, and what Drive said last changed, so an unchanged file
is not read again). `documents` gains `source` (upload or drive, every old row is an upload),
`source_url`, `source_modified_at` and `business_unit`, the last three empty for old rows. Additive
only; the downgrade drops them.
"""

import sqlalchemy as sa
from alembic import op
from sqlalchemy.dialects import postgresql

revision = "e2b7d4a9c351"
down_revision = "d9a4e6b2c815"
branch_labels = None
depends_on = None

_UNITS = "('storage', 'servicenow', 'salesforce', 'bfsi', 'aile')"
_KINDS = "('doc', 'slides', 'sheet', 'file', 'folder', 'unsupported')"
_ACCESS = "('pending', 'ok', 'not_shared', 'unsupported', 'error')"
_FILE_STATES = "('synced', 'skipped', 'failed', 'removed', 'excluded')"


def _stamps() -> list[sa.Column]:
    return [
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=True), nullable=False),
    ]


def upgrade() -> None:
    op.add_column(
        "documents",
        sa.Column("source", sa.String(length=10), nullable=False, server_default="upload"),
    )
    op.add_column("documents", sa.Column("source_url", sa.String(length=1000), nullable=True))
    op.add_column(
        "documents", sa.Column("source_modified_at", sa.DateTime(timezone=True), nullable=True)
    )
    op.add_column("documents", sa.Column("business_unit", sa.String(length=12), nullable=True))
    op.create_check_constraint(
        op.f("ck_documents_source"), "documents", "source IN ('upload', 'drive')"
    )
    op.create_check_constraint(
        op.f("ck_documents_business_unit"),
        "documents",
        f"business_unit IS NULL OR business_unit IN {_UNITS}",
    )

    op.create_table(
        "drive_sources",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("url", sa.String(length=1000), nullable=False),
        sa.Column("kind", sa.String(length=12), nullable=False),
        sa.Column("drive_id", sa.String(length=128), nullable=True),
        sa.Column("business_unit", sa.String(length=12), nullable=False),
        sa.Column("title", sa.String(length=255), nullable=True),
        sa.Column("enabled", sa.Boolean(), nullable=False, server_default="true"),
        sa.Column("access_state", sa.String(length=12), nullable=False),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("last_status", sa.String(length=500), nullable=True),
        sa.Column("depth", sa.Integer(), nullable=False, server_default="0"),
        sa.Column("found_via_id", sa.Uuid(), nullable=True),
        sa.Column("created_by", sa.Uuid(), nullable=True),
        *_stamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drive_sources")),
        sa.UniqueConstraint(
            "organization_id", "drive_id", name=op.f("uq_drive_sources_organization_id")
        ),
        sa.CheckConstraint(f"kind IN {_KINDS}", name=op.f("ck_drive_sources_kind")),
        sa.CheckConstraint(
            f"access_state IN {_ACCESS}", name=op.f("ck_drive_sources_access_state")
        ),
        sa.CheckConstraint(
            f"business_unit IN {_UNITS}", name=op.f("ck_drive_sources_business_unit")
        ),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_drive_sources_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["found_via_id"],
            ["drive_sources.id"],
            name=op.f("fk_drive_sources_found_via_id_drive_sources"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["created_by"], ["users.id"], name=op.f("fk_drive_sources_created_by_users")
        ),
    )
    op.create_index(op.f("ix_drive_sources_organization_id"), "drive_sources", ["organization_id"])
    op.create_index(op.f("ix_drive_sources_found_via_id"), "drive_sources", ["found_via_id"])
    op.create_index(op.f("ix_drive_sources_created_by"), "drive_sources", ["created_by"])
    op.create_index(
        "ix_drive_sources_organization_state",
        "drive_sources",
        ["organization_id", "access_state"],
    )

    op.create_table(
        "drive_files",
        sa.Column("id", sa.Uuid(), nullable=False),
        sa.Column("organization_id", sa.Uuid(), nullable=False),
        sa.Column("source_id", sa.Uuid(), nullable=False),
        sa.Column("drive_id", sa.String(length=128), nullable=False),
        sa.Column("name", sa.String(length=255), nullable=False),
        sa.Column("mime_type", sa.String(length=100), nullable=False),
        sa.Column("state", sa.String(length=10), nullable=False),
        sa.Column("reason", sa.String(length=500), nullable=True),
        sa.Column("modified_time", sa.DateTime(timezone=True), nullable=True),
        sa.Column("revision_key", sa.String(length=100), nullable=True),
        sa.Column("last_checked_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("document_id", sa.Uuid(), nullable=True),
        sa.Column("web_links", postgresql.JSONB(), nullable=True),
        sa.Column("extra", postgresql.JSONB(), nullable=True),
        *_stamps(),
        sa.PrimaryKeyConstraint("id", name=op.f("pk_drive_files")),
        sa.UniqueConstraint("source_id", "drive_id", name=op.f("uq_drive_files_source_id")),
        sa.CheckConstraint(f"state IN {_FILE_STATES}", name=op.f("ck_drive_files_state")),
        sa.ForeignKeyConstraint(
            ["organization_id"],
            ["organizations.id"],
            name=op.f("fk_drive_files_organization_id_organizations"),
        ),
        sa.ForeignKeyConstraint(
            ["source_id"],
            ["drive_sources.id"],
            name=op.f("fk_drive_files_source_id_drive_sources"),
            ondelete="CASCADE",
        ),
        sa.ForeignKeyConstraint(
            ["document_id"],
            ["documents.id"],
            name=op.f("fk_drive_files_document_id_documents"),
            ondelete="SET NULL",
        ),
    )
    op.create_index(op.f("ix_drive_files_organization_id"), "drive_files", ["organization_id"])
    op.create_index(op.f("ix_drive_files_source_id"), "drive_files", ["source_id"])
    op.create_index(op.f("ix_drive_files_document_id"), "drive_files", ["document_id"])


def downgrade() -> None:
    op.drop_table("drive_files")
    op.drop_table("drive_sources")
    op.drop_constraint(op.f("ck_documents_business_unit"), "documents", type_="check")
    op.drop_constraint(op.f("ck_documents_source"), "documents", type_="check")
    for column in ("business_unit", "source_modified_at", "source_url", "source"):
        op.drop_column("documents", column)
