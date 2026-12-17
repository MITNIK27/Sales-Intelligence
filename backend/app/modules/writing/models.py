import uuid
from datetime import datetime
from typing import Any

from sqlalchemy import (
    Boolean,
    CheckConstraint,
    DateTime,
    ForeignKey,
    Index,
    Integer,
    String,
    Text,
    text,
)
from sqlalchemy.orm import Mapped, mapped_column

from app.db.base import Base, TimestampMixin, UpdatedAtMixin, new_uuid
from app.db.types import JsonB

# proposed: the model wrote it (or a person restored or changed one) and it waits for a person.
# approved: a person approved it; the newest approved version is the one drafts use.
# discarded: a person set it aside, or a newer proposal replaced it before it was approved.
STATUS_PROPOSED = "proposed"
STATUS_APPROVED = "approved"
STATUS_DISCARDED = "discarded"
STATUSES = (STATUS_PROPOSED, STATUS_APPROVED, STATUS_DISCARDED)

TONE_PLAIN = "plain"
TONE_WARM = "warm"
TONE_FORMAL = "formal"
TONES = (TONE_PLAIN, TONE_WARM, TONE_FORMAL)

MIN_LINES = 4
MAX_LINES = 10

# The parts of an email a template may leave for the pitch to fill. Nothing else may sit in braces.
PLACEHOLDERS = ("first_name", "signal", "need", "offering", "proof", "ask", "sign_off")


def _in(column: str, values: tuple[str, ...]) -> str:
    return f"{column} IN ({', '.join(repr(v) for v in values)})"


class WritingProfile(Base, TimestampMixin, UpdatedAtMixin):
    """One version of how a person (or, with no `user_id`, the team) writes emails.

    What the person gave: `description` (their own words), `example_emails` (up to three of their
    own, personal details replaced or accepted before saving), and the fields they chose: `tone`,
    `max_lines`, `greeting`, `sign_off`, `preferred_ask`, `audience_roles`.

    What the model proposed from it (a person may edit any of it before approving, which sets
    `edited`): `rules` (short plain rules, e.g. "never opens with a question"), `phrases_use`,
    `phrases_avoid`, and `templates`: per email type (draft.models.DRAFT_TYPES) a dict
    {opening, body, closing, skeleton}, where the first three describe the email in plain words and
    `skeleton` is the shape with the PLACEHOLDERS in braces. `checks` lists, in plain words, what
    code found wrong in the proposal (a figure or claim not in what the person gave, an unknown
    placeholder); a person sees them before approving.

    Versions are numbered per person (or per team) and never deleted; an approved version does not
    change. Restoring an earlier version makes a new version from it."""

    __tablename__ = "writing_profiles"
    __table_args__ = (
        CheckConstraint(_in("status", STATUSES), name="status"),
        CheckConstraint(_in("tone", TONES), name="tone"),
        CheckConstraint(f"max_lines BETWEEN {MIN_LINES} AND {MAX_LINES}", name="max_lines"),
        # A version number is used once per person, and once for the team default.
        Index(
            "uq_writing_profiles_user_version",
            "organization_id",
            "user_id",
            "version",
            unique=True,
            postgresql_where=text("user_id IS NOT NULL"),
        ),
        Index(
            "uq_writing_profiles_team_version",
            "organization_id",
            "version",
            unique=True,
            postgresql_where=text("user_id IS NULL"),
        ),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    # Whose style this is; null is the team default.
    user_id: Mapped[uuid.UUID | None] = mapped_column(ForeignKey("users.id"), index=True)
    version: Mapped[int] = mapped_column(Integer)
    status: Mapped[str] = mapped_column(String(10), default=STATUS_PROPOSED)

    description: Mapped[str] = mapped_column(Text, default="")
    example_emails: Mapped[list[str]] = mapped_column(JsonB)
    tone: Mapped[str] = mapped_column(String(10))
    max_lines: Mapped[int] = mapped_column(Integer)
    greeting: Mapped[str] = mapped_column(String(80))
    sign_off: Mapped[str] = mapped_column(String(200))
    preferred_ask: Mapped[str] = mapped_column(String(200))
    audience_roles: Mapped[list[str]] = mapped_column(JsonB)

    rules: Mapped[list[str]] = mapped_column(JsonB)
    phrases_use: Mapped[list[str]] = mapped_column(JsonB)
    phrases_avoid: Mapped[list[str]] = mapped_column(JsonB)
    templates: Mapped[dict[str, Any]] = mapped_column(JsonB)
    checks: Mapped[list[str]] = mapped_column(JsonB)
    edited: Mapped[bool] = mapped_column(Boolean, default=False)

    # Where this version came from: the version it was changed or restored from, and the words a
    # person used to ask for the change.
    based_on_version: Mapped[int | None] = mapped_column(Integer)
    change_request: Mapped[str | None] = mapped_column(String(500))

    created_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_by_user_id: Mapped[uuid.UUID | None] = mapped_column(
        ForeignKey("users.id", ondelete="SET NULL"), index=True
    )
    approved_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    # The model and prompt that wrote the proposal; a restored copy keeps the original's.
    model_used: Mapped[str] = mapped_column(String(50))
    prompt_version: Mapped[str | None] = mapped_column(String(20))


# --- learning from edits (Phase 1, 4/4) -----------------------------------------------------------

# How often a person's edits are read, when they have turned learning on.
CADENCE_EVERY_5 = "every_5"  # after every five emails they send
CADENCE_WEEKLY = "weekly"
CADENCE_MONTHLY = "monthly"
CADENCE_MANUAL = "manual"  # only when they press "Learn now"
CADENCES = (CADENCE_EVERY_5, CADENCE_WEEKLY, CADENCE_MONTHLY, CADENCE_MANUAL)

RUN_DONE = "done"
RUN_NO_EDITS = "no_edits"  # nothing to learn from: no model was called
RUN_FAILED = "failed"
RUN_STATUSES = (RUN_DONE, RUN_NO_EDITS, RUN_FAILED)

RULE_PROPOSED = "proposed"
RULE_ACCEPTED = "accepted"
RULE_REMOVED = "removed"
RULE_STATUSES = (RULE_PROPOSED, RULE_ACCEPTED, RULE_REMOVED)

# At most this many learned rules are in use at once, so the style stays short and readable.
MAX_ACCEPTED_RULES = 8


class WritingLearningSettings(Base, TimestampMixin, UpdatedAtMixin):
    """One person's choices about their edits. Learning is off until they turn it on, and only they
    can; `share_for_training` is a separate consent, kept now for a later decision about training a
    team model on sent emails, and used by nothing yet."""

    __tablename__ = "writing_learning_settings"
    __table_args__ = (CheckConstraint(_in("cadence", CADENCES), name="cadence"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), unique=True)
    learn_from_edits: Mapped[bool] = mapped_column(Boolean, default=False)
    cadence: Mapped[str] = mapped_column(String(10), default=CADENCE_EVERY_5)
    share_for_training: Mapped[bool] = mapped_column(Boolean, default=False)
    # When learning was last turned on, and when it last ran (whatever the outcome): the next
    # scheduled run counts from the later of the two, so a failure is not retried every minute.
    enabled_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    last_run_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))


class StyleLearningRun(Base, TimestampMixin, UpdatedAtMixin):
    """One reading of a person's recent edits: which sent emails it read, what it proposed, and what
    code left out (`checks`, in plain words). `example_draft_ids` are sent emails the model thought
    show their writing best; the person may use them as examples for their style."""

    __tablename__ = "style_learning_runs"
    __table_args__ = (
        CheckConstraint(_in("status", RUN_STATUSES), name="status"),
        CheckConstraint(_in("trigger", CADENCES), name="trigger"),
    )

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    status: Mapped[str] = mapped_column(String(10))
    # What started it: the person's cadence, or "manual" for "Learn now".
    trigger: Mapped[str] = mapped_column(String(10))
    draft_ids: Mapped[list[str]] = mapped_column(JsonB)
    example_draft_ids: Mapped[list[str]] = mapped_column(JsonB)
    checks: Mapped[list[str]] = mapped_column(JsonB)
    error: Mapped[str | None] = mapped_column(String(500))
    # Empty model and version when no model was called (nothing to learn from).
    model_used: Mapped[str] = mapped_column(String(50), default="")
    prompt_version: Mapped[str | None] = mapped_column(String(20))


class LearnedStyleRule(Base, TimestampMixin, UpdatedAtMixin):
    """A rule the model proposed from a person's edits ("never opens with 'I hope'"). It reaches the
    email prompts only once the person accepts it (G4). `original_text` is the model's own words;
    `text` is what the person kept, edits included."""

    __tablename__ = "learned_style_rules"
    __table_args__ = (CheckConstraint(_in("status", RULE_STATUSES), name="status"),)

    id: Mapped[uuid.UUID] = mapped_column(primary_key=True, default=new_uuid)
    organization_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("organizations.id"), index=True)
    user_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("users.id"), index=True)
    run_id: Mapped[uuid.UUID] = mapped_column(ForeignKey("style_learning_runs.id"), index=True)
    text: Mapped[str] = mapped_column(String(200))
    original_text: Mapped[str] = mapped_column(String(200))
    status: Mapped[str] = mapped_column(String(10), default=RULE_PROPOSED)
    decided_at: Mapped[datetime | None] = mapped_column(DateTime(timezone=True))
    model_used: Mapped[str] = mapped_column(String(50))
    prompt_version: Mapped[str | None] = mapped_column(String(20))
