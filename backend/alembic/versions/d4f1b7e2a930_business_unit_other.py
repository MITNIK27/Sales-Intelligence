"""business unit "other": material that belongs to none of the five units

Revision ID: d4f1b7e2a930
Revises: c3e9a5d7f182
Create Date: 2026-12-22

The owner asked for an "Other" area next to Storage, ServiceNow, Salesforce, BFSI and AI Led
Engineering, for Drive links and documents that fit none of them, and as a filter on the Our
Offerings search. Only the two CHECK constraints widen; no row changes.

The downgrade narrows them again. It refuses while any Drive link or document is still marked
"other" (a person must move them to another unit first), so no row's area is changed silently.
"""

from alembic import op
from sqlalchemy import text

revision = "d4f1b7e2a930"
down_revision = "c3e9a5d7f182"
branch_labels = None
depends_on = None

_OLD = "('storage', 'servicenow', 'salesforce', 'bfsi', 'aile')"
_NEW = "('storage', 'servicenow', 'salesforce', 'bfsi', 'aile', 'other')"


def _set(units: str) -> None:
    op.drop_constraint(op.f("ck_documents_business_unit"), "documents", type_="check")
    op.create_check_constraint(
        op.f("ck_documents_business_unit"),
        "documents",
        f"business_unit IS NULL OR business_unit IN {units}",
    )
    op.drop_constraint(op.f("ck_drive_sources_business_unit"), "drive_sources", type_="check")
    op.create_check_constraint(
        op.f("ck_drive_sources_business_unit"), "drive_sources", f"business_unit IN {units}"
    )


def upgrade() -> None:
    _set(_NEW)


def downgrade() -> None:
    bind = op.get_bind()
    in_use = bind.execute(
        text(
            "SELECT (SELECT count(*) FROM drive_sources WHERE business_unit = 'other') + "
            "(SELECT count(*) FROM documents WHERE business_unit = 'other')"
        )
    ).scalar_one()
    if in_use:
        raise RuntimeError(
            f'{in_use} Drive links or documents are marked "Other". Move them to another business '
            "unit first, then downgrade."
        )
    _set(_OLD)
