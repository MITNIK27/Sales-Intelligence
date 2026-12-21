"""Learning from a person's edits (Phase 1, 4/4).

Every email marked sent keeps the AI's text and the sent text, and code measures the change
(`writing/edits.py`); that record is kept for everyone. Learning from it is each person's choice:
off until they turn it on, at the cadence they pick. A run reads their last ten edited emails,
proposes up to eight short rules, and code leaves out any rule that names a person or company or
makes a claim. A rule reaches the email prompts only once the person accepts it."""

import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import and_, func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.draft.claims import claims_in
from app.modules.draft.models import Draft
from app.modules.jobs.models import STATUS_PENDING, STATUS_RUNNING, Job
from app.modules.jobs.service import enqueue_job
from app.modules.llm.structured import (
    FallbackStructuredLLM,
    LLMError,
    StructuredLLM,
    build_structured_llm,
)
from app.modules.opportunity.assessment import model_names
from app.modules.writing.learn_prompts import (
    LEARN_PROMPT_VERSION,
    MAX_EXAMPLES,
    MAX_NEW_RULES,
    EditPair,
    LearnOut,
    build_learn_prompt,
)
from app.modules.writing.models import (
    CADENCE_EVERY_5,
    CADENCE_MANUAL,
    CADENCE_MONTHLY,
    CADENCE_WEEKLY,
    CADENCES,
    MAX_ACCEPTED_RULES,
    RULE_ACCEPTED,
    RULE_PROPOSED,
    RULE_REMOVED,
    RUN_DONE,
    RUN_FAILED,
    RUN_NO_EDITS,
    LearnedStyleRule,
    StyleLearningRun,
    WritingLearningSettings,
)
from app.modules.writing.service import effective_style

JOB_TYPE_LEARN_WRITING_STYLE = "learn_writing_style"

# How many sent emails a run reads, and how many a person sends before "after every five" runs.
PAIRS_PER_RUN = 10
EVERY_N_SENT = 5
# A change smaller than this (a typo, a name) is not an edit worth learning from.
MIN_EDIT_SHARE = 0.02
MAX_RULE_CHARS = 200
_PERIOD = {CADENCE_WEEKLY: timedelta(days=7), CADENCE_MONTHLY: timedelta(days=30)}


class LearningOffError(Exception):
    """The person has not turned learning on."""


class LearningQueuedError(Exception):
    """A learning run for this person is already waiting or running."""


class LearnedRuleNotFoundError(Exception):
    pass


class LearnedRuleError(Exception):
    """The rule cannot be changed this way; the message says why, in plain words."""


# --- settings -------------------------------------------------------------------------------------


async def get_settings_for(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID
) -> WritingLearningSettings | None:
    stmt = select(WritingLearningSettings).where(
        WritingLearningSettings.organization_id == organization_id,
        WritingLearningSettings.user_id == user_id,
    )
    return (await session.execute(stmt)).scalars().first()


async def update_settings(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    *,
    learn_from_edits: bool,
    cadence: str,
    share_for_training: bool,
) -> WritingLearningSettings:
    """Only the person themselves calls this (the API passes the signed-in user)."""
    if cadence not in CADENCES:
        raise ValueError(f"unknown cadence {cadence!r}")
    settings = await get_settings_for(session, organization_id, user_id)
    if settings is None:
        settings = WritingLearningSettings(organization_id=organization_id, user_id=user_id)
        session.add(settings)
    if learn_from_edits and not settings.learn_from_edits:
        settings.enabled_at = datetime.now(UTC)
    settings.learn_from_edits = learn_from_edits
    settings.cadence = cadence
    settings.share_for_training = share_for_training
    await session.flush()
    return settings


# --- the record of edits --------------------------------------------------------------------------


def _sent_by(organization_id: uuid.UUID, user_id: uuid.UUID) -> list[Any]:
    return [
        Draft.organization_id == organization_id,
        Draft.sent_by_user_id == user_id,
        Draft.generated_body.is_not(None),
        Draft.sent_body.is_not(None),
    ]


async def sent_since(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, since: datetime | None
) -> int:
    """Emails this person sent, with the AI's text known, since a moment (or ever)."""
    conditions = _sent_by(organization_id, user_id)
    if since is not None:
        conditions.append(Draft.sent_at > since)
    stmt = select(func.count()).select_from(Draft).where(*conditions)
    return int((await session.execute(stmt)).scalar_one())


def _counted_from(settings: WritingLearningSettings) -> datetime | None:
    moments = [m for m in (settings.enabled_at, settings.last_run_at) if m is not None]
    return max(moments) if moments else None


def _requests(draft: Draft) -> tuple[str, ...]:
    asked = [str(r.get("instruction") or "") for r in draft.revisions or []]
    asked.append(draft.instruction or "")
    seen: list[str] = []
    for text in asked:
        text = " ".join(text.split())
        if text and text not in seen:
            seen.append(text)
    return tuple(seen)


async def edited_drafts(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID
) -> list[Draft]:
    """The person's most recent sent emails that they changed, or asked to have rewritten."""
    stmt = (
        select(Draft)
        .where(
            *_sent_by(organization_id, user_id),
            or_(Draft.edit_share > MIN_EDIT_SHARE, Draft.instruction.is_not(None)),
        )
        .order_by(Draft.sent_at.desc())
        .limit(PAIRS_PER_RUN)
    )
    return list((await session.execute(stmt)).scalars().all())


@dataclass(frozen=True)
class MonthOfEdits:
    month: str  # "2026-12"
    emails: int
    average_share: float


async def edit_trend(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, months: int = 12
) -> list[MonthOfEdits]:
    """Month by month, how much of each email the person changed on average, oldest first."""
    month = func.to_char(func.date_trunc("month", Draft.sent_at), "YYYY-MM")
    since = datetime.now(UTC) - timedelta(days=31 * months)
    stmt = (
        select(month, func.count(), func.avg(Draft.edit_share))
        .where(
            *_sent_by(organization_id, user_id),
            Draft.edit_share.is_not(None),
            Draft.sent_at >= since,
        )
        .group_by(month)
        .order_by(month)
    )
    rows = (await session.execute(stmt)).all()
    return [MonthOfEdits(m, int(n), round(float(avg or 0), 3)) for m, n, avg in rows]


# --- queuing a run --------------------------------------------------------------------------------


async def _run_waiting(session: AsyncSession, user_id: uuid.UUID) -> bool:
    stmt = select(Job.id).where(
        Job.job_type == JOB_TYPE_LEARN_WRITING_STYLE,
        Job.status.in_((STATUS_PENDING, STATUS_RUNNING)),
        Job.payload["user_id"].as_string() == str(user_id),
    )
    return (await session.execute(stmt.limit(1))).first() is not None


async def learning_waiting(session: AsyncSession, user_id: uuid.UUID) -> bool:
    return await _run_waiting(session, user_id)


async def _queue(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, trigger: str
) -> Job:
    return await enqueue_job(
        session,
        organization_id,
        JOB_TYPE_LEARN_WRITING_STYLE,
        {"user_id": str(user_id), "trigger": trigger},
    )


async def learn_now(session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID) -> Job:
    settings = await get_settings_for(session, organization_id, user_id)
    if settings is None or not settings.learn_from_edits:
        raise LearningOffError("Turn on learning from your edits first.")
    if await _run_waiting(session, user_id):
        raise LearningQueuedError("Your edits are already being read.")
    return await _queue(session, organization_id, user_id, CADENCE_MANUAL)


async def queue_after_send(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> bool:
    """Called when a person marks an email sent: with "after every five", the fifth email since the
    last run queues one."""
    if user_id is None:
        return False
    settings = await get_settings_for(session, organization_id, user_id)
    if settings is None or not settings.learn_from_edits or settings.cadence != CADENCE_EVERY_5:
        return False
    if await sent_since(session, organization_id, user_id, _counted_from(settings)) < EVERY_N_SENT:
        return False
    if await _run_waiting(session, user_id):
        return False
    await _queue(session, organization_id, user_id, CADENCE_EVERY_5)
    return True


async def queue_due_learning(session: AsyncSession, now: datetime | None = None) -> int:
    """For the worker's timer: weekly and monthly learners whose period has passed since learning
    was turned on or last ran, and who sent at least one email since."""
    now = now or datetime.now(UTC)
    stmt = select(WritingLearningSettings).where(
        WritingLearningSettings.learn_from_edits.is_(True),
        WritingLearningSettings.cadence.in_(tuple(_PERIOD)),
    )
    queued = 0
    for settings in (await session.execute(stmt)).scalars().all():
        start = _counted_from(settings)
        if start is not None and start + _PERIOD[settings.cadence] > now:
            continue
        org, user_id = settings.organization_id, settings.user_id
        if await sent_since(session, org, user_id, start) == 0:
            continue
        if await _run_waiting(session, user_id):
            continue
        await _queue(session, org, user_id, settings.cadence)
        queued += 1
    return queued


# --- a run ----------------------------------------------------------------------------------------


async def accepted_rules(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> list[str]:
    """The learned rules this person accepted, oldest first: these reach the email prompts."""
    if user_id is None:
        return []
    stmt = (
        select(LearnedStyleRule.text)
        .where(
            LearnedStyleRule.organization_id == organization_id,
            LearnedStyleRule.user_id == user_id,
            LearnedStyleRule.status == RULE_ACCEPTED,
        )
        .order_by(LearnedStyleRule.created_at)
    )
    return list((await session.execute(stmt)).scalars().all())


async def _open_rules(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID
) -> list[LearnedStyleRule]:
    stmt = select(LearnedStyleRule).where(
        LearnedStyleRule.organization_id == organization_id,
        LearnedStyleRule.user_id == user_id,
        LearnedStyleRule.status.in_((RULE_PROPOSED, RULE_ACCEPTED)),
    )
    return list((await session.execute(stmt)).scalars().all())


async def _names_in(session: AsyncSession, drafts: list[Draft]) -> list[str]:
    """The people and companies these emails were written to: a rule must name none of them."""
    contact_ids = {d.contact_id for d in drafts}
    company_ids = {d.company_id for d in drafts}
    people = (
        await session.execute(select(Contact.full_name).where(Contact.id.in_(contact_ids)))
    ).scalars()
    companies = (
        await session.execute(select(Company.name).where(Company.id.in_(company_ids)))
    ).scalars()
    names: set[str] = set()
    for full_name in people:
        names.update(part for part in (full_name or "").split() if len(part) > 2)
    names.update(name for name in companies if name)
    return sorted(names)


def check_rule(text: str, names: list[str]) -> str | None:
    """Why a rule cannot be used, in plain words, or None when it can."""
    if not text:
        return "it is empty"
    if len(text) > MAX_RULE_CHARS:
        return f"it is longer than {MAX_RULE_CHARS} characters"
    found = claims_in(text)
    if found:
        return f'it makes a claim ("{found[0]}"); a rule is about how you write, not what is true'
    for name in names:
        if re.search(rf"(?<!\w){re.escape(name)}(?!\w)", text, re.IGNORECASE):
            return f'it names "{name}", from one of the emails'
    return None


def filter_rules(
    proposed: list[str], known: list[str], names: list[str]
) -> tuple[list[str], list[str]]:
    """The model's rules that may be shown to the person, and, in plain words, the ones code left
    out. A rule already known (in their style or already proposed or accepted) is dropped quietly.
    Used by a run and by its evals, so both filter alike."""
    seen = {k.strip().lower() for k in known}
    kept: list[str] = []
    checks: list[str] = []
    for raw in proposed:
        text = " ".join(raw.split())
        if text.lower() in seen:
            continue
        problem = check_rule(text, names)
        if problem:
            checks.append(f'Left out "{text[:80]}": {problem}.')
            continue
        if len(kept) >= MAX_NEW_RULES:
            break
        seen.add(text.lower())
        kept.append(text)
    return kept, checks


def example_numbers(answer: LearnOut, pairs: int) -> list[int]:
    """The pair numbers the model chose as examples, if they exist, at most two."""
    return [n for n in dict.fromkeys(answer.example_numbers) if 1 <= n <= pairs][:MAX_EXAMPLES]


def _model_used(llm: StructuredLLM) -> str:
    if isinstance(llm, FallbackStructuredLLM) and llm.last_model:
        return llm.last_model[:50]
    return model_names(llm)


async def run_learning(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    trigger: str,
    llm: StructuredLLM,
    style_rules: list[str] | None = None,
) -> StyleLearningRun:
    """One reading of the person's recent edits. `style_rules` are the rules of the style they use,
    so the model does not propose those again. A failed model call is recorded, not raised, so the
    person sees it and the next run waits for their cadence."""
    drafts = await edited_drafts(session, organization_id, user_id)
    run = StyleLearningRun(
        id=uuid.uuid4(),  # set now: the proposed rules point at it before the flush
        organization_id=organization_id,
        user_id=user_id,
        trigger=trigger,
        draft_ids=[str(d.id) for d in drafts],
        example_draft_ids=[],
        checks=[],
    )
    # The run joins the session only once it has a status: the queries below flush the session, and
    # a row with no status is refused by the database.
    settings = await get_settings_for(session, organization_id, user_id)
    if settings is not None:
        settings.last_run_at = datetime.now(UTC)
    if not drafts:
        run.status = RUN_NO_EDITS
        session.add(run)
        await session.flush()
        return run

    existing = await _open_rules(session, organization_id, user_id)
    known = [*(style_rules or []), *(r.text for r in existing)]
    pairs = [EditPair(d.generated_body or "", d.sent_body or "", _requests(d)) for d in drafts]
    try:
        answer = await llm.generate(build_learn_prompt(pairs, known), LearnOut)
    except LLMError as exc:
        run.status = RUN_FAILED
        run.error = f"Could not read your edits just now: {exc}"[:500]
        session.add(run)
        await session.flush()
        return run

    run.status = RUN_DONE
    run.model_used = _model_used(llm)
    run.prompt_version = LEARN_PROMPT_VERSION
    kept, run.checks = filter_rules(answer.rules, known, await _names_in(session, drafts))
    session.add(run)
    await session.flush()  # the rules point at the run, and nothing tells the session to order them
    for text in kept:
        session.add(
            LearnedStyleRule(
                organization_id=organization_id,
                user_id=user_id,
                run_id=run.id,
                text=text,
                original_text=text,
                status=RULE_PROPOSED,
                model_used=run.model_used,
                prompt_version=LEARN_PROMPT_VERSION,
            )
        )
    run.example_draft_ids = [str(drafts[n - 1].id) for n in example_numbers(answer, len(drafts))]
    await session.flush()
    return run


# --- the person's decisions -----------------------------------------------------------------------


async def get_rule(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, rule_id: uuid.UUID
) -> LearnedStyleRule:
    rule = await session.get(LearnedStyleRule, rule_id)
    if rule is None or rule.organization_id != organization_id or rule.user_id != user_id:
        raise LearnedRuleNotFoundError(f"learned rule {rule_id} not found")
    return rule


async def accept_rule(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, rule_id: uuid.UUID
) -> LearnedStyleRule:
    rule = await get_rule(session, organization_id, user_id, rule_id)
    if rule.status != RULE_PROPOSED:
        raise LearnedRuleError("Only a proposed rule can be accepted.")
    if len(await accepted_rules(session, organization_id, user_id)) >= MAX_ACCEPTED_RULES:
        raise LearnedRuleError(
            f"You already use {MAX_ACCEPTED_RULES} learned rules. Remove one first."
        )
    rule.status = RULE_ACCEPTED
    rule.decided_at = datetime.now(UTC)
    await session.flush()
    return rule


async def remove_rule(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, rule_id: uuid.UUID
) -> LearnedStyleRule:
    rule = await get_rule(session, organization_id, user_id, rule_id)
    if rule.status == RULE_REMOVED:
        raise LearnedRuleError("That rule was already removed.")
    rule.status = RULE_REMOVED
    rule.decided_at = datetime.now(UTC)
    await session.flush()
    return rule


async def edit_rule(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    rule_id: uuid.UUID,
    text: str,
) -> LearnedStyleRule:
    """The person rewords a rule; it keeps its status. The same checks apply as to the model's."""
    rule = await get_rule(session, organization_id, user_id, rule_id)
    if rule.status == RULE_REMOVED:
        raise LearnedRuleError("A removed rule cannot be changed.")
    text = " ".join(text.split())
    problem = check_rule(text, [])
    if problem:
        raise LearnedRuleError(f"This rule cannot be used: {problem}.")
    rule.text = text
    await session.flush()
    return rule


# --- what the page shows --------------------------------------------------------------------------


async def list_rules(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID
) -> list[LearnedStyleRule]:
    """Proposed and accepted rules, newest first; removed ones are left out."""
    rules = await _open_rules(session, organization_id, user_id)
    return sorted(rules, key=lambda r: r.created_at, reverse=True)


async def latest_run(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID
) -> StyleLearningRun | None:
    stmt = (
        select(StyleLearningRun)
        .where(
            StyleLearningRun.organization_id == organization_id,
            StyleLearningRun.user_id == user_id,
        )
        .order_by(StyleLearningRun.created_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalars().first()


async def example_candidates(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID, run: StyleLearningRun
) -> list[Draft]:
    ids = [uuid.UUID(i) for i in run.example_draft_ids]
    if not ids:
        return []
    stmt = select(Draft).where(*_sent_by(organization_id, user_id), Draft.id.in_(ids))
    return list((await session.execute(stmt)).scalars().all())


@dataclass(frozen=True)
class TeamLearner:
    user_id: uuid.UUID
    name: str
    learn_from_edits: bool
    cadence: str
    last_run_at: datetime | None


async def team_learning(session: AsyncSession, organization_id: uuid.UUID) -> list[TeamLearner]:
    """For managers: who has learning on, and how often. They see it; they cannot change it."""
    stmt = (
        select(WritingLearningSettings, User)
        .join(User, User.id == WritingLearningSettings.user_id)
        .where(
            and_(
                WritingLearningSettings.organization_id == organization_id,
                WritingLearningSettings.learn_from_edits.is_(True),
            )
        )
        .order_by(User.email)
    )
    return [
        TeamLearner(
            user.id,
            user.display_name or user.email,
            s.learn_from_edits,
            s.cadence,
            s.last_run_at,
        )
        for s, user in (await session.execute(stmt)).all()
    ]


# --- the job --------------------------------------------------------------------------------------


def learn_llm() -> StructuredLLM:
    """Gemini only: sent emails hold prospects' names (G1)."""
    return build_structured_llm(get_settings(), order="gemini", personal_data=True)


async def process_learn_writing_style_job(
    session: AsyncSession, job: Job, progress: Any = None, llm: StructuredLLM | None = None
) -> dict[str, Any]:
    payload = job.payload or {}
    user_id = uuid.UUID(str(payload["user_id"]))
    trigger = str(payload.get("trigger") or CADENCE_MANUAL)
    profile, _source = await effective_style(session, job.organization_id, user_id)
    run = await run_learning(
        session,
        job.organization_id,
        user_id,
        trigger if trigger in CADENCES else CADENCE_MANUAL,
        llm or learn_llm(),
        style_rules=list(profile.rules) if profile is not None else [],
    )
    proposed = await session.execute(
        select(func.count()).select_from(LearnedStyleRule).where(LearnedStyleRule.run_id == run.id)
    )
    return {"run_id": str(run.id), "status": run.status, "rules_proposed": proposed.scalar_one()}
