"""Proposing, changing, approving and restoring writing styles (Phase 1, 3/4).

A person (or a manager, for the team default) tells us how they write; one model call proposes
rules and templates; code checks them; the person edits, asks for a change in words, approves or
sets it aside. Only an approved version is used, and drafts take the writer's own approved style,
then the team default, then the built-in style (`effective_style`)."""

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.draft.claims import claims_in
from app.modules.draft.models import DRAFT_TYPES
from app.modules.llm.structured import FallbackStructuredLLM, LLMError, StructuredLLM
from app.modules.opportunity.assessment import model_names
from app.modules.usage.context import current_user_id
from app.modules.writing.models import (
    MAX_LINES,
    MIN_LINES,
    PLACEHOLDERS,
    STATUS_APPROVED,
    STATUS_DISCARDED,
    STATUS_PROPOSED,
    TONES,
    WritingProfile,
)
from app.modules.writing.personal import Found, find_personal_details
from app.modules.writing.prompts import (
    MAX_PHRASES,
    MAX_RULES,
    STYLE_PROMPT_VERSION,
    StyleOut,
    build_style_prompt,
)

MAX_DESCRIPTION_CHARS = 4000
MAX_EXAMPLES = 3
MAX_EXAMPLE_CHARS = 4000
MAX_ITEM_CHARS = 200
MAX_TEMPLATE_PART_CHARS = 300
MAX_SKELETON_CHARS = 1500

SOURCE_MINE = "mine"
SOURCE_TEAM = "team"

TEMPLATE_PARTS = ("opening", "body", "closing", "skeleton")
_BRACES = re.compile(r"\{([^{}]*)\}")

# Plain names for the email types, in the words the page uses.
EMAIL_LABEL = {
    "first_touch": "the first email",
    "follow_up": "follow-up 1",
    "follow_up_2": "follow-up 2",
    "follow_up_3": "follow-up 3",
}

# A made-up company, so a template can be shown as an email without calling a model.
SAMPLE_VALUES = {
    "first_name": "Priya",
    "signal": "I saw that Northwind is moving its three warehouses onto one planning system "
    "this year.",
    "need": "Moves like that often stall when the old data has to come across.",
    "offering": "We help teams move that data and keep both systems running until the switch.",
    "proof": "We did this for a logistics firm of a similar size last spring.",
    "ask": "Would a 20-minute call next week be useful?",
}


class WritingProfileNotFoundError(Exception):
    """No such version, or it belongs to someone else."""


class WritingProfileLockedError(Exception):
    """An approved or discarded version does not change; make a new one from it."""


class PersonalDetailsFoundError(Exception):
    """Names, emails or phone numbers were found and the person has not said to keep them."""

    def __init__(self, found: list[Found]) -> None:
        super().__init__("personal details found in the text")
        self.found = found


class StyleNotWrittenError(Exception):
    """The model could not write the style just now."""


@dataclass
class StyleInputs:
    description: str
    example_emails: list[str]
    tone: str
    max_lines: int
    greeting: str
    sign_off: str
    preferred_ask: str
    audience_roles: list[str]

    def fields(self) -> dict[str, Any]:
        return {
            "tone": self.tone,
            "max_lines": self.max_lines,
            "greeting": self.greeting,
            "sign_off": self.sign_off,
            "preferred_ask": self.preferred_ask,
            "audience_roles": self.audience_roles,
        }


def _clean(text: str, limit: int) -> str:
    return " ".join(text.split())[:limit]


def _clean_list(items: list[str], most: int) -> list[str]:
    out: list[str] = []
    for item in items:
        cleaned = _clean(item, MAX_ITEM_CHARS)
        if cleaned and cleaned.lower() not in {o.lower() for o in out}:
            out.append(cleaned)
    return out[:most]


def clean_inputs(inputs: StyleInputs) -> StyleInputs:
    if inputs.tone not in TONES:
        raise ValueError(f"tone must be one of {TONES}")
    if not MIN_LINES <= inputs.max_lines <= MAX_LINES:
        raise ValueError(f"max_lines must be between {MIN_LINES} and {MAX_LINES}")
    examples = [e.strip()[:MAX_EXAMPLE_CHARS] for e in inputs.example_emails if e.strip()]
    return StyleInputs(
        description=inputs.description.strip()[:MAX_DESCRIPTION_CHARS],
        example_emails=examples[:MAX_EXAMPLES],
        tone=inputs.tone,
        max_lines=inputs.max_lines,
        greeting=_clean(inputs.greeting, 80),
        sign_off=inputs.sign_off.strip()[:200],
        preferred_ask=_clean(inputs.preferred_ask, 200),
        audience_roles=_clean_list(inputs.audience_roles, 8),
    )


def personal_details_in(inputs: StyleInputs) -> list[Found]:
    found: list[Found] = []
    for text in [inputs.description, *inputs.example_emails]:
        for item in find_personal_details(text):
            if item not in found:
                found.append(item)
    return found


# --- checks on a proposal -------------------------------------------------------------------------


def body_lines(skeleton: str, greeting: str, sign_off: str) -> int:
    """Lines in the body of a template: non-empty lines after the subject and the greeting line,
    and before the sign-off (which may itself span lines, such as "Kind regards," and a name)."""
    lines = [line.strip() for line in skeleton.splitlines() if line.strip()]
    lines = [line for line in lines if not line.lower().startswith("subject:")]
    first_sign_off = (sign_off.strip().splitlines() or [""])[0].strip().lower()
    for index, line in enumerate(lines):
        if "{sign_off}" in line or (first_sign_off and line.lower() == first_sign_off):
            lines = lines[:index]
            break
    greeting_word = greeting.strip().lower()
    if lines and (
        "{first_name}" in lines[0] or (greeting_word and lines[0].lower().startswith(greeting_word))
    ):
        lines = lines[1:]
    return len(lines)


def check_style(
    rules: list[str],
    phrases_use: list[str],
    templates: dict[str, Any],
    max_lines: int,
    greeting: str = "",
    sign_off: str = "",
) -> list[str]:
    """What code finds wrong, in plain words. A template is a shape, so any figure or past-work
    claim in it, or in a rule or phrase, is named; so is a placeholder the pitch cannot fill, a
    missing email type, or a template longer than the person allowed."""
    problems: list[str] = []
    for draft_type in DRAFT_TYPES:
        template = templates.get(draft_type)
        label = EMAIL_LABEL.get(draft_type, draft_type)
        if not template or not str(template.get("skeleton", "")).strip():
            problems.append(f"There is no template for {label}.")
            continue
        skeleton = str(template["skeleton"])
        unknown = sorted({m for m in _BRACES.findall(skeleton) if m not in PLACEHOLDERS})
        if unknown:
            names = ", ".join("{" + u + "}" for u in unknown)
            problems.append(f"The template for {label} uses {names}, which a pitch cannot fill.")
        if body_lines(skeleton, greeting, sign_off) > max_lines:
            problems.append(f"The template for {label} is longer than {max_lines} lines.")
        text = " ".join(str(template.get(part, "")) for part in TEMPLATE_PARTS)
        for claim in claims_in(text):
            problems.append(
                f'The template for {label} says "{claim}". A template holds no facts; the pitch '
                "adds them."
            )
    for claim in claims_in(" ".join([*rules, *phrases_use])):
        problems.append(
            f'A rule or phrase says "{claim}". Rules describe how you write, not facts.'
        )
    return problems


def templates_from(answer: StyleOut) -> dict[str, Any]:
    templates: dict[str, Any] = {}
    for template in answer.templates:
        if template.draft_type not in DRAFT_TYPES or template.draft_type in templates:
            continue
        templates[template.draft_type] = {
            "opening": _clean(template.opening, MAX_TEMPLATE_PART_CHARS),
            "body": _clean(template.body, MAX_TEMPLATE_PART_CHARS),
            "closing": _clean(template.closing, MAX_TEMPLATE_PART_CHARS),
            "skeleton": template.skeleton.strip()[:MAX_SKELETON_CHARS],
        }
    return templates


def render_sample(profile: WritingProfile, draft_type: str) -> str | None:
    """The template filled with a made-up company, so a person sees it as an email. No model."""
    template = (profile.templates or {}).get(draft_type)
    if not template:
        return None
    values = {**SAMPLE_VALUES, "sign_off": profile.sign_off}
    return _BRACES.sub(lambda m: values.get(m.group(1), m.group(0)), str(template["skeleton"]))


# --- reading --------------------------------------------------------------------------------------


def _scope(stmt: Any, organization_id: uuid.UUID, user_id: uuid.UUID | None) -> Any:
    stmt = stmt.where(WritingProfile.organization_id == organization_id)
    if user_id is None:
        return stmt.where(WritingProfile.user_id.is_(None))
    return stmt.where(WritingProfile.user_id == user_id)


async def list_profiles(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> list[WritingProfile]:
    """Every version for a person (or, with no user, the team), newest first."""
    stmt = _scope(select(WritingProfile), organization_id, user_id).order_by(
        WritingProfile.version.desc()
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_profile(
    session: AsyncSession, organization_id: uuid.UUID, profile_id: uuid.UUID
) -> WritingProfile:
    profile = await session.get(WritingProfile, profile_id)
    if profile is None or profile.organization_id != organization_id:
        raise WritingProfileNotFoundError(f"writing style {profile_id} not found")
    return profile


async def approved_profile(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> WritingProfile | None:
    stmt = (
        _scope(select(WritingProfile), organization_id, user_id)
        .where(WritingProfile.status == STATUS_APPROVED)
        .order_by(WritingProfile.version.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalars().first()


async def effective_style(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> tuple[WritingProfile | None, str | None]:
    """The style a draft for this person follows, and where it came from: their own approved style,
    else the team default, else none (the built-in style)."""
    if user_id is not None:
        mine = await approved_profile(session, organization_id, user_id)
        if mine is not None:
            return mine, SOURCE_MINE
    team = await approved_profile(session, organization_id, None)
    if team is not None:
        return team, SOURCE_TEAM
    return None, None


# --- writing --------------------------------------------------------------------------------------


async def _next_version(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> int:
    stmt = _scope(select(func.max(WritingProfile.version)), organization_id, user_id)
    return int((await session.execute(stmt)).scalar() or 0) + 1


async def _set_aside_proposals(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> None:
    """A new proposal replaces any earlier one still waiting, so one waits at a time."""
    stmt = _scope(select(WritingProfile), organization_id, user_id).where(
        WritingProfile.status == STATUS_PROPOSED
    )
    for waiting in (await session.execute(stmt)).scalars():
        waiting.status = STATUS_DISCARDED


def _model_used(llm: StructuredLLM) -> str:
    if isinstance(llm, FallbackStructuredLLM) and llm.last_model:
        return llm.last_model[:50]
    return model_names(llm)


async def _ask_model(
    llm: StructuredLLM,
    inputs: StyleInputs,
    current: dict[str, Any] | None = None,
    request: str | None = None,
) -> StyleOut:
    prompt = build_style_prompt(
        description=inputs.description,
        example_emails=inputs.example_emails,
        fields=inputs.fields(),
        current=current,
        request=request,
    )
    try:
        return await llm.generate(prompt, StyleOut)
    except LLMError as exc:
        raise StyleNotWrittenError(f"the style could not be written just now: {exc}") from exc


def _new_version(
    organization_id: uuid.UUID,
    user_id: uuid.UUID | None,
    version: int,
    inputs: StyleInputs,
    answer: StyleOut,
    model_used: str,
    based_on_version: int | None = None,
    change_request: str | None = None,
) -> WritingProfile:
    rules = _clean_list(answer.rules, MAX_RULES)
    phrases_use = _clean_list(answer.phrases_use, MAX_PHRASES)
    templates = templates_from(answer)
    return WritingProfile(
        organization_id=organization_id,
        user_id=user_id,
        version=version,
        status=STATUS_PROPOSED,
        description=inputs.description,
        example_emails=inputs.example_emails,
        tone=inputs.tone,
        max_lines=inputs.max_lines,
        greeting=inputs.greeting,
        sign_off=inputs.sign_off,
        preferred_ask=inputs.preferred_ask,
        audience_roles=inputs.audience_roles,
        rules=rules,
        phrases_use=phrases_use,
        phrases_avoid=_clean_list(answer.phrases_avoid, MAX_PHRASES),
        templates=templates,
        checks=check_style(
            rules, phrases_use, templates, inputs.max_lines, inputs.greeting, inputs.sign_off
        ),
        edited=False,
        based_on_version=based_on_version,
        change_request=change_request,
        created_by_user_id=current_user_id(),
        model_used=model_used,
        prompt_version=STYLE_PROMPT_VERSION,
    )


async def propose_style(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID | None,
    inputs: StyleInputs,
    llm: StructuredLLM,
    keep_personal_details: bool = False,
) -> WritingProfile:
    """One model call turns what the person gave into a proposed style. If names, emails or phone
    numbers are in the text and the person has not said to keep them, nothing is sent and
    `PersonalDetailsFoundError` lists them, so the screen can offer to replace them first."""
    inputs = clean_inputs(inputs)
    found = personal_details_in(inputs)
    if found and not keep_personal_details:
        raise PersonalDetailsFoundError(found)
    answer = await _ask_model(llm, inputs)
    await _set_aside_proposals(session, organization_id, user_id)
    profile = _new_version(
        organization_id,
        user_id,
        await _next_version(session, organization_id, user_id),
        inputs,
        answer,
        _model_used(llm),
    )
    session.add(profile)
    await session.flush()
    return profile


def _inputs_of(profile: WritingProfile) -> StyleInputs:
    return StyleInputs(
        description=profile.description,
        example_emails=list(profile.example_emails or []),
        tone=profile.tone,
        max_lines=profile.max_lines,
        greeting=profile.greeting,
        sign_off=profile.sign_off,
        preferred_ask=profile.preferred_ask,
        audience_roles=list(profile.audience_roles or []),
    )


async def change_style(
    session: AsyncSession,
    organization_id: uuid.UUID,
    profile_id: uuid.UUID,
    request: str,
    llm: StructuredLLM,
) -> WritingProfile:
    """A person asks, in their own words, for a change to a version ("shorter openings", "never
    mention a call in follow-up 3"). The model changes only that, as a new proposed version."""
    base = await get_profile(session, organization_id, profile_id)
    request = " ".join(request.split())[:500]
    current = {
        "rules": base.rules,
        "phrases_use": base.phrases_use,
        "phrases_avoid": base.phrases_avoid,
        "templates": base.templates,
    }
    inputs = _inputs_of(base)
    answer = await _ask_model(llm, inputs, current=current, request=request)
    await _set_aside_proposals(session, organization_id, base.user_id)
    profile = _new_version(
        organization_id,
        base.user_id,
        await _next_version(session, organization_id, base.user_id),
        inputs,
        answer,
        _model_used(llm),
        based_on_version=base.version,
        change_request=request,
    )
    session.add(profile)
    await session.flush()
    return profile


def _editable(profile: WritingProfile) -> None:
    if profile.status != STATUS_PROPOSED:
        raise WritingProfileLockedError(
            f"version {profile.version} was already {profile.status}; change it to make a new one"
        )


async def edit_style(
    session: AsyncSession,
    organization_id: uuid.UUID,
    profile_id: uuid.UUID,
    changes: dict[str, Any],
) -> WritingProfile:
    """A person edits a proposal before approving it: the chosen fields, the rules and phrases, or
    any part of a template. The checks run again; the version is marked edited."""
    profile = await get_profile(session, organization_id, profile_id)
    _editable(profile)
    if "tone" in changes and changes["tone"] not in TONES:
        raise ValueError(f"tone must be one of {TONES}")
    if "max_lines" in changes and not MIN_LINES <= int(changes["max_lines"]) <= MAX_LINES:
        raise ValueError(f"max_lines must be between {MIN_LINES} and {MAX_LINES}")
    if "tone" in changes:
        profile.tone = changes["tone"]
    if "max_lines" in changes:
        profile.max_lines = int(changes["max_lines"])
    if "greeting" in changes:
        profile.greeting = _clean(str(changes["greeting"]), 80)
    if "preferred_ask" in changes:
        profile.preferred_ask = _clean(str(changes["preferred_ask"]), 200)
    if "sign_off" in changes:
        profile.sign_off = str(changes["sign_off"]).strip()[:200]
    if "audience_roles" in changes:
        profile.audience_roles = _clean_list(changes["audience_roles"], 8)
    if "rules" in changes:
        profile.rules = _clean_list(changes["rules"], MAX_RULES)
    if "phrases_use" in changes:
        profile.phrases_use = _clean_list(changes["phrases_use"], MAX_PHRASES)
    if "phrases_avoid" in changes:
        profile.phrases_avoid = _clean_list(changes["phrases_avoid"], MAX_PHRASES)
    if "templates" in changes:
        templates = dict(profile.templates or {})
        for draft_type, parts in (changes["templates"] or {}).items():
            if draft_type not in DRAFT_TYPES:
                raise ValueError(f"unknown email type {draft_type}")
            merged = dict(templates.get(draft_type) or {})
            for part, value in parts.items():
                if part not in TEMPLATE_PARTS:
                    raise ValueError(f"unknown template part {part}")
                limit = MAX_SKELETON_CHARS if part == "skeleton" else MAX_TEMPLATE_PART_CHARS
                merged[part] = (
                    str(value).strip()[:limit] if part == "skeleton" else _clean(str(value), limit)
                )
            templates[draft_type] = merged
        profile.templates = templates
    profile.checks = check_style(
        profile.rules,
        profile.phrases_use,
        profile.templates,
        profile.max_lines,
        profile.greeting,
        profile.sign_off,
    )
    profile.edited = True
    await session.flush()
    return profile


async def approve_style(
    session: AsyncSession, organization_id: uuid.UUID, profile_id: uuid.UUID
) -> WritingProfile:
    """A person approves a proposal; from now on it is the one used. Checks that still fail are
    shown on the page; approving with them is the person's call, like a draft's flags."""
    profile = await get_profile(session, organization_id, profile_id)
    _editable(profile)
    profile.status = STATUS_APPROVED
    profile.approved_by_user_id = current_user_id()
    profile.approved_at = datetime.now(UTC)
    await session.flush()
    return profile


async def discard_style(
    session: AsyncSession, organization_id: uuid.UUID, profile_id: uuid.UUID
) -> WritingProfile:
    profile = await get_profile(session, organization_id, profile_id)
    _editable(profile)
    profile.status = STATUS_DISCARDED
    await session.flush()
    return profile


async def restore_style(
    session: AsyncSession, organization_id: uuid.UUID, profile_id: uuid.UUID
) -> WritingProfile:
    """Use an earlier approved version again. It is copied as a new approved version, so the
    history keeps every version in order and who restored it."""
    old = await get_profile(session, organization_id, profile_id)
    if old.status != STATUS_APPROVED:
        raise WritingProfileLockedError("only a version that was approved can be restored")
    copy = WritingProfile(
        organization_id=organization_id,
        user_id=old.user_id,
        version=await _next_version(session, organization_id, old.user_id),
        status=STATUS_APPROVED,
        description=old.description,
        example_emails=list(old.example_emails or []),
        tone=old.tone,
        max_lines=old.max_lines,
        greeting=old.greeting,
        sign_off=old.sign_off,
        preferred_ask=old.preferred_ask,
        audience_roles=list(old.audience_roles or []),
        rules=list(old.rules or []),
        phrases_use=list(old.phrases_use or []),
        phrases_avoid=list(old.phrases_avoid or []),
        templates=dict(old.templates or {}),
        checks=list(old.checks or []),
        edited=old.edited,
        based_on_version=old.version,
        created_by_user_id=current_user_id(),
        approved_by_user_id=current_user_id(),
        approved_at=datetime.now(UTC),
        model_used=old.model_used,
        prompt_version=old.prompt_version,
    )
    await _set_aside_proposals(session, organization_id, old.user_id)
    session.add(copy)
    await session.flush()
    return copy
