import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import CheckConstraint, DateTime, ForeignKey, String
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UpdatedAtMixin, new_uuid
from app.db.types import JsonB

# proposed: built, every check passed, waiting for a person. incomplete: built, a check failed
# (the missing link is named in `checks`). approved: a person approved it, so an email may be
# written from it. discarded: a person set it aside.
STATUS_PROPOSED = "proposed"
STATUS_INCOMPLETE = "incomplete"
STATUS_APPROVED = "approved"
STATUS_DISCARDED = "discarded"
STATUSES = (STATUS_PROPOSED, STATUS_INCOMPLETE, STATUS_APPROVED, STATUS_DISCARDED)

LINK_SIGNAL = "signal"
LINK_NEED = "need"
LINK_OFFERING = "offering"
LINK_PROOF = "proof"
LINK_ASK = "ask"
LINKS = (LINK_SIGNAL, LINK_NEED, LINK_OFFERING, LINK_PROOF, LINK_ASK)


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class PitchChain(Base, TimestampMixin, UpdatedAtMixin):
    """Why we are writing to this person, link by link, each with its source. Built by code (the
    need sentence by a model), changed only by a person swapping a link for one of its stored
    alternatives or editing the ask, and approved by a person before any email is written.

    `links` (see pitch/service.py):
    - signal: {chosen, alternatives}, each a fact {text, quote, url, date, source_kind,
      source_label, content_hash, need}, where need is that fact's {text, verified, problem} or
      null;
    - need: the chosen signal's need (a copy, so it reads on its own), or null;
    - offering: {product_id, name, kind, band, score, reasoning};
    - proof: {chosen, alternatives}, each a card {card_id, document_id, document_name, version,
      uploaded_at, locator, kind, statement, quote, client, industry, about_offering, and for a
      Drive document source, source_url, source_modified_at};
    - ask: {text, role, edited}.
    A missing chosen value is null. `checks` lists, in plain words, every check that failed (empty
    when all passed); a chain approved with checks still listed was approved with known gaps."""

    __tablename__ = "pitch_chains"
    __table_args__ = (CheckConstraint(_in("status", STATUSES), name="status"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    company_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("companies.id"), index=True)
    contact_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("contacts.id"), index=True)
    product_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("products.id"), index=True)
    company_opportunity_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("company_opportunities.id"), index=True
    )
    draft_type: Mapped[str] = mapped_column(String(20))  # draft.models.DRAFT_TYPES
    status: Mapped[str] = mapped_column(String(12), default=STATUS_PROPOSED)
    links: Mapped[dict[str, Any]] = mapped_column(JsonB)
    checks: Mapped[list[str]] = mapped_column(JsonB)
    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The model and prompt that wrote the need sentences ("none" when no model was called).
    model_used: Mapped[str] = mapped_column(String(50))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
