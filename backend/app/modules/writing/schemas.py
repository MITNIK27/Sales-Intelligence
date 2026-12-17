import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field

from app.modules.writing.models import MAX_LINES, MIN_LINES

Scope = Literal["mine", "team"]
Tone = Literal["plain", "warm", "formal"]


class StyleFieldsIn(BaseModel):
    tone: Tone
    max_lines: int = Field(ge=MIN_LINES, le=MAX_LINES)
    greeting: str = Field(min_length=1, max_length=80)
    sign_off: str = Field(min_length=1, max_length=200)
    preferred_ask: str = Field(min_length=1, max_length=200)
    audience_roles: list[str] = Field(default_factory=list, max_length=8)


class StyleTextIn(BaseModel):
    description: str = Field(default="", max_length=4000)
    example_emails: list[str] = Field(default_factory=list, max_length=3)


class StyleProposeRequest(StyleFieldsIn, StyleTextIn):
    scope: Scope = "mine"
    # The person saw the names, emails or phone numbers found and chose to keep them.
    keep_personal_details: bool = False


class PersonalDetailOut(BaseModel):
    kind: str
    text: str


class StyleCheckOut(BaseModel):
    """What was found, and the same text with each detail replaced by a placeholder."""

    found: list[PersonalDetailOut]
    description: str
    example_emails: list[str]


class StyleFileOut(BaseModel):
    text: str


class TemplatePartsIn(BaseModel):
    opening: str | None = Field(default=None, max_length=300)
    body: str | None = Field(default=None, max_length=300)
    closing: str | None = Field(default=None, max_length=300)
    skeleton: str | None = Field(default=None, max_length=1500)


class StyleEditRequest(BaseModel):
    tone: Tone | None = None
    max_lines: int | None = Field(default=None, ge=MIN_LINES, le=MAX_LINES)
    greeting: str | None = Field(default=None, min_length=1, max_length=80)
    sign_off: str | None = Field(default=None, min_length=1, max_length=200)
    preferred_ask: str | None = Field(default=None, min_length=1, max_length=200)
    audience_roles: list[str] | None = Field(default=None, max_length=8)
    rules: list[str] | None = Field(default=None, max_length=8)
    phrases_use: list[str] | None = Field(default=None, max_length=8)
    phrases_avoid: list[str] | None = Field(default=None, max_length=8)
    templates: dict[str, TemplatePartsIn] | None = None

    def changes(self) -> dict[str, Any]:
        out = self.model_dump(exclude_none=True, exclude={"templates"})
        if self.templates is not None:
            out["templates"] = {
                draft_type: parts.model_dump(exclude_none=True)
                for draft_type, parts in self.templates.items()
            }
        return out


class StyleChangeRequest(BaseModel):
    request: str = Field(min_length=3, max_length=500)


class WritingProfileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    user_id: uuid.UUID | None
    version: int
    status: str
    description: str
    example_emails: list[str]
    tone: str
    max_lines: int
    greeting: str
    sign_off: str
    preferred_ask: str
    audience_roles: list[str]
    rules: list[str]
    phrases_use: list[str]
    phrases_avoid: list[str]
    templates: dict[str, Any]
    checks: list[str]
    edited: bool
    based_on_version: int | None
    change_request: str | None
    created_by_user_id: uuid.UUID | None
    approved_by_user_id: uuid.UUID | None
    approved_at: datetime | None
    model_used: str
    prompt_version: str | None
    created_at: datetime
    updated_at: datetime
    # Each template filled with a made-up company, so it reads as an email (no model call).
    samples: dict[str, str] = Field(default_factory=dict)


class WritingStylesOut(BaseModel):
    """Every version for this scope, newest first, and which style this person's drafts follow."""

    scope: Scope
    can_edit: bool
    versions: list[WritingProfileOut]
    # mine | team | built_in
    in_use: str
    in_use_id: uuid.UUID | None


# --- learning from edits (Phase 1, 4/4) -----------------------------------------------------------

Cadence = Literal["every_5", "weekly", "monthly", "manual"]


class LearningSettingsIn(BaseModel):
    learn_from_edits: bool
    cadence: Cadence = "every_5"
    # A separate consent, kept for a later decision; nothing uses it yet.
    share_for_training: bool = False


class LearnedRuleOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    text: str
    original_text: str
    status: str
    run_id: uuid.UUID
    decided_at: datetime | None
    created_at: datetime


class LearnedRuleEditRequest(BaseModel):
    text: str = Field(min_length=3, max_length=200)


class LearningRunOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    status: str
    trigger: str
    draft_ids: list[str]
    checks: list[str]
    error: str | None
    model_used: str
    created_at: datetime


class ExampleCandidateOut(BaseModel):
    draft_id: uuid.UUID
    subject: str | None
    body: str
    sent_at: datetime | None


class MonthOfEditsOut(BaseModel):
    month: str
    emails: int
    average_share: float


class LearningOut(BaseModel):
    """Everything the "Learn from my edits" part of the page shows, for the signed-in person."""

    learn_from_edits: bool
    cadence: Cadence
    share_for_training: bool
    last_run_at: datetime | None
    # A run is waiting or running now.
    waiting: bool
    # Emails sent (with the AI's text known) since learning was turned on or last ran.
    sent_since_last: int
    every_n_sent: int
    max_accepted: int
    rules: list[LearnedRuleOut]
    latest_run: LearningRunOut | None
    examples: list[ExampleCandidateOut]
    trend: list[MonthOfEditsOut]


class TeamLearnerOut(BaseModel):
    user_id: uuid.UUID
    name: str
    cadence: Cadence
    last_run_at: datetime | None


class StyleStarterOut(BaseModel):
    """The form filled from the built-in style, for a manager starting the team's default."""

    description: str
    tone: Tone
    max_lines: int
    greeting: str
    preferred_ask: str


class BuiltInStyleOut(BaseModel):
    """How emails are written today for anyone without an approved style (`writing/built_in.py`)."""

    max_lines: int
    greeting: str
    sign_off: str
    tone: str
    shape: list[str]
    rules: list[str]
    avoid: list[str]
    # Per draft type.
    closings: dict[str, str]
    # Per offering kind (service, product).
    next_step: dict[str, str]
    starter: StyleStarterOut
