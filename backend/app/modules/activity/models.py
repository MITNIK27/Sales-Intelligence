import uuid
from typing import Any

from sqlalchemy import ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, new_uuid
from app.db.types import JsonB


class ActivityLog(Base, TimestampMixin):
    """Who changed what, for the things people maintain by hand (role categories first).
    Append-only, one short row per change, shown as a small history table.

    `entity_id` has no foreign key on purpose, like `review_decisions` and `document_audit`: the
    thing may be deleted (that is one of the changes) and its history must outlive it. `before` and
    `after` hold what it looked like, so a deletion can be undone. `user_id` is a real foreign key:
    people are disabled, never deleted, and a change made by the system itself has none."""

    __tablename__ = "activity_log"

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    entity_type: Mapped[str] = mapped_column(String(30), index=True)  # role_category
    entity_id: Mapped[uuid.UUID] = mapped_column(index=True)
    action: Mapped[str] = mapped_column(String(20))  # created | updated | deleted | restored
    summary: Mapped[str] = mapped_column(String(400))
    before: Mapped[dict[str, Any] | None] = mapped_column(JsonB)
    after: Mapped[dict[str, Any] | None] = mapped_column(JsonB)
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
