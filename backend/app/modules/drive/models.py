import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    String,
    Text,
    UniqueConstraint,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UpdatedAtMixin, new_uuid
from app.db.types import JsonB
from app.modules.drive.links import BUSINESS_UNITS, LINK_KINDS

# Could the access the last check used open the link? `pending` until the first check; `not_shared`
# covers a file that is not shared with that account and a wrong link (Google answers the same).
ACCESS_PENDING = "pending"
ACCESS_OK = "ok"
ACCESS_NOT_SHARED = "not_shared"
ACCESS_UNSUPPORTED = "unsupported"
ACCESS_ERROR = "error"
ACCESS_STATES = (ACCESS_PENDING, ACCESS_OK, ACCESS_NOT_SHARED, ACCESS_UNSUPPORTED, ACCESS_ERROR)

# What became of a file a link led to. `removed` files stay in the library (proof may rely on them);
# a person decides what to do with them. `excluded` is a person's decision: the file's document is
# taken out of the library and the sync leaves the file alone until someone lets it back in.
FILE_SYNCED = "synced"
FILE_SKIPPED = "skipped"
FILE_FAILED = "failed"
FILE_REMOVED = "removed"
FILE_EXCLUDED = "excluded"
FILE_STATES = (FILE_SYNCED, FILE_SKIPPED, FILE_FAILED, FILE_REMOVED, FILE_EXCLUDED)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class DriveSource(Base, TimestampMixin, UpdatedAtMixin):
    """One link a person added (a file, a folder or a sheet), or one found inside a sheet
    (`found_via_id`). It carries a business unit, which its documents inherit."""

    __tablename__ = "drive_sources"
    __table_args__ = (
        UniqueConstraint("organization_id", "drive_id"),
        CheckConstraint(_in("kind", LINK_KINDS), name="kind"),
        CheckConstraint(_in("access_state", ACCESS_STATES), name="access_state"),
        CheckConstraint(_in("business_unit", BUSINESS_UNITS), name="business_unit"),
        Index("ix_drive_sources_organization_state", "organization_id", "access_state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    url: Mapped[str] = mapped_column(String(1000))
    kind: Mapped[str] = mapped_column(String(12))
    # Null for an unsupported link (a Google Site has no Drive id).
    drive_id: Mapped[str | None] = mapped_column(String(128))
    business_unit: Mapped[str] = mapped_column(String(12))
    title: Mapped[str | None] = mapped_column(String(255))
    enabled: Mapped[bool] = mapped_column(Boolean, default=True, server_default="true")
    access_state: Mapped[str] = mapped_column(String(12), default=ACCESS_PENDING)
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_status: Mapped[str | None] = mapped_column(String(500))
    # How many levels below a person's own link this one was found (0 = added by a person).
    depth: Mapped[int] = mapped_column(default=0, server_default="0")
    found_via_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("drive_sources.id", ondelete="CASCADE"), index=True
    )
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)


class DriveFile(Base, TimestampMixin, UpdatedAtMixin):
    """One file a source led to, and what was done with it. `revision_key` is what Drive said
    changed last time it was read, so an unchanged file is not read again."""

    __tablename__ = "drive_files"
    __table_args__ = (
        UniqueConstraint("source_id", "drive_id"),
        CheckConstraint(_in("state", FILE_STATES), name="state"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    source_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("drive_sources.id", ondelete="CASCADE"), index=True
    )
    drive_id: Mapped[str] = mapped_column(String(128))
    name: Mapped[str] = mapped_column(String(255))
    mime_type: Mapped[str] = mapped_column(String(100))
    state: Mapped[str] = mapped_column(String(10))
    reason: Mapped[str | None] = mapped_column(String(500))
    modified_time: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    revision_key: Mapped[str | None] = mapped_column(String(100))
    last_checked_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    document_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("documents.id", ondelete="SET NULL"), index=True
    )
    # Addresses found in a sheet that were not Drive links: kept as text, listed as not read.
    web_links: Mapped[list[str] | None] = mapped_column(JsonB)
    extra: Mapped[dict[str, Any] | None] = mapped_column(JsonB)


class DriveAccessGrant(Base, TimestampMixin):
    """The read-only Google access a person gave when pressing "Check now" (DRIVE_ACCESS=user),
    waiting for the worker to start that check. It is never put in the job's payload (jobs are kept
    for good): the worker takes it out of this table as the check starts and keeps it in memory
    only. One left behind (the worker was down) is deleted once its check has ended or the
    access has run out, which Google ends after about an hour anyway."""

    __tablename__ = "drive_access_grants"
    __table_args__ = (UniqueConstraint("job_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    job_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("jobs.id", ondelete="CASCADE"))
    # Whose access it is, as Google said when the person gave it.
    account_email: Mapped[str] = mapped_column(String(255))
    access_token: Mapped[str] = mapped_column(Text)
    expires_at: Mapped[datetime] = mapped_column(DateTime(timezone=True), index=True)
    created_by: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)


class DriveConnection(Base, TimestampMixin, UpdatedAtMixin):
    """A person's lasting read-only Google permission for Drive, Sheets and Slides (DRIVE_ACCESS=
    user, ADR 0021). Given once in a Google window and kept, so checks never ask again; replaced
    when Google gives a new one, deleted when it stops working or the person is switched off.

    `permission` is encrypted with DRIVE_TOKEN_KEY (kept in .env, not here) and is only ever
    decrypted by the worker at the start of a check: it is never in a log, a job or an answer."""

    __tablename__ = "drive_connections"
    __table_args__ = (UniqueConstraint("user_id"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id", ondelete="CASCADE"))
    # The Google account it belongs to (the person's own, checked when given).
    account_email: Mapped[str] = mapped_column(String(255))
    permission: Mapped[str] = mapped_column(Text)
    scopes: Mapped[list[str]] = mapped_column(JsonB, default=list)
    last_used_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
