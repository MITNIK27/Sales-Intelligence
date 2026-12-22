"""folders and reading batches: keep the folder a document came from, read a folder one file at a time

Revision ID: c3e9a5d7f182
Revises: a7d3f9c1b254
Create Date: 2026-12-22

Phase 13. A folder (a Drive folder link, or a folder chosen from a computer) used to become a flat
list of documents, and every file was queued to be read at once.

- `documents.folder`: the folder a document came from ("Case studies / BFSI"), so the library can
  group it. Empty for a single file.
- `document_versions.batch_key`: the import a version came with (one Drive link, or one press of
  Read). The worker never reads two files of the same batch at once.
- `drive_files.folder_path`: where a file sits below the folder link.
- `drive_files.state` may also be "waiting": a check found the file (new, or changed in Drive) but
  stopped before reading it.

Expand only: three nullable columns and a wider CHECK; no row is changed. The downgrade turns any
"waiting" file into "skipped" (the next check reads it again either way) before narrowing the CHECK,
then drops the columns.
"""

import sqlalchemy as sa
from alembic import op

revision = "c3e9a5d7f182"
down_revision = "a7d3f9c1b254"
branch_labels = None
depends_on = None

_OLD_STATES = "state IN ('synced', 'skipped', 'failed', 'removed', 'excluded')"
_NEW_STATES = "state IN ('synced', 'skipped', 'failed', 'removed', 'excluded', 'waiting')"


def upgrade() -> None:
    op.add_column("documents", sa.Column("folder", sa.String(length=500), nullable=True))
    op.add_column("document_versions", sa.Column("batch_key", sa.String(length=64), nullable=True))
    op.add_column("drive_files", sa.Column("folder_path", sa.String(length=500), nullable=True))
    op.drop_constraint(op.f("ck_drive_files_state"), "drive_files", type_="check")
    op.create_check_constraint(op.f("ck_drive_files_state"), "drive_files", _NEW_STATES)


def downgrade() -> None:
    op.execute(
        "UPDATE drive_files SET state = 'skipped', "
        "reason = 'Found, not read yet. The next check reads it.' WHERE state = 'waiting'"
    )
    op.drop_constraint(op.f("ck_drive_files_state"), "drive_files", type_="check")
    op.create_check_constraint(op.f("ck_drive_files_state"), "drive_files", _OLD_STATES)
    op.drop_column("drive_files", "folder_path")
    op.drop_column("document_versions", "batch_key")
    op.drop_column("documents", "folder")
