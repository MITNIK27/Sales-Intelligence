import uuid
from typing import Any

from sqlalchemy import CheckConstraint, ForeignKey, Index, Integer, String, Text, UniqueConstraint
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UpdatedAtMixin, new_uuid
from app.db.types import JsonB

TURN_OK = "ok"
TURN_FAILED = "failed"
TURN_STATUSES = (TURN_OK, TURN_FAILED)

TITLE_CHARS = 200
QUESTION_CHARS = 500


class KnowledgeThread(Base, TimestampMixin, UpdatedAtMixin):
    """One conversation on the Our Offerings search: a first question and its follow-ups. Each
    person sees only their own."""

    __tablename__ = "knowledge_threads"
    __table_args__ = (
        Index("ix_knowledge_threads_org_user_updated", "organization_id", "user_id", "updated_at"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"))
    user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    # The first question, cut short, for the list of earlier searches.
    title: Mapped[str] = mapped_column(String(TITLE_CHARS))
    # The business units the search was limited to; empty means all.
    business_units: Mapped[list[str]] = mapped_column(JsonB, default=list)


class KnowledgeTurn(Base, TimestampMixin):
    """One question in a conversation and the answer it got, as it was given: the checked answer
    and a copy of every source it cited, so reopening it later shows the same thing even after a
    document changes or is removed."""

    __tablename__ = "knowledge_turns"
    __table_args__ = (
        UniqueConstraint("thread_id", "position"),
        CheckConstraint(
            "status IN (" + ", ".join(repr(s) for s in TURN_STATUSES) + ")", name="status"
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    thread_id: Mapped[uuid.UUID] = mapped_column(
        ForeignKey("knowledge_threads.id", ondelete="CASCADE"), index=True
    )
    position: Mapped[int] = mapped_column(Integer)
    question: Mapped[str] = mapped_column(String(QUESTION_CHARS))
    status: Mapped[str] = mapped_column(String(10))
    # The checked answer (see schemas.Answer); empty when it could not be written.
    answer: Mapped[dict[str, Any]] = mapped_column(JsonB, default=dict)
    # Copies of the sources: the ones the answer cited, or the passages found when it failed.
    sources: Mapped[list[dict[str, Any]]] = mapped_column(JsonB, default=list)
    error: Mapped[str | None] = mapped_column(Text)
    model_used: Mapped[str | None] = mapped_column(String(50))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
