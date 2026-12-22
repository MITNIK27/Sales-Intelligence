import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from sqlalchemy import ColumnElement, func, or_, select
from sqlalchemy.exc import IntegrityError
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy.orm import selectinload

from app.db.text_search import words_match
from app.modules.companies.models import Company
from app.modules.contacts.models import Contact
from app.modules.qualification.models import QualificationResult
from app.modules.review.service import (
    DECISION_CONFIRMED,
    DECISION_NOT_A_FIT,
    DECISION_RESTORED,
    NOT_A_FIT_REASONS,
    SUBJECT_COMPANY,
    company_snapshot,
    record_review_decision,
)

_PROTOCOL_RE = re.compile(r"^https?://")
_WWW_RE = re.compile(r"^www\.")
# Search-result links are sometimes malformed at the source (observed live: Serper returning
# `https://www.knightfintech.com</b` — a literal stray closing HTML tag baked into the link
# field). Matches only the leading run of valid domain characters so garbage appended after the
# real domain (by a broken path split, e.g. `</b` has no `/` before the `<`) gets dropped instead
# of silently becoming part of the stored domain.
_VALID_DOMAIN_PREFIX_RE = re.compile(r"^[a-z0-9.-]+")


def normalize_domain(raw: str | None) -> str | None:
    if not raw:
        return None
    value = raw.strip().lower()
    value = _PROTOCOL_RE.sub("", value)
    value = _WWW_RE.sub("", value)
    value = value.rstrip("/")
    value = value.split("/")[0]  # drop any path component
    match = _VALID_DOMAIN_PREFIX_RE.match(value)
    value = match.group(0).strip(".-") if match else ""
    return value or None


def normalize_name(raw: str | None) -> str | None:
    if not raw:
        return None
    return " ".join(raw.strip().split()).lower() or None


def is_denylisted_domain(domain: str, denylist: list[str]) -> bool:
    """True if `domain` equals or is a subdomain of any entry in `denylist` (e.g.
    `careers.linkedin.com` matches `linkedin.com`)."""
    return any(domain == entry or domain.endswith(f".{entry}") for entry in denylist)


def _clean_company_name(name: str | None) -> str | None:
    """A name that's actually a URL (someone typed the site into the wrong field) gets cleaned
    the same way a domain would, rather than stored raw — e.g. "https://www.sennder.com/" becomes
    "sennder.com", not left as literal URL text. A genuine name (no protocol/www prefix) is only
    trimmed, never lowercased or otherwise mangled."""
    if name is None:
        return None
    stripped = name.strip()
    if not stripped:
        return None
    if _PROTOCOL_RE.match(stripped) or _WWW_RE.match(stripped):
        return normalize_domain(stripped) or stripped
    return stripped


# "acme.com", "acme.com/about": no spaces, dot-separated labels, alphabetic ending.
_DOMAIN_SHAPED_RE = re.compile(r"^[a-z0-9-]+(\.[a-z0-9-]+)*\.[a-z]{2,}(/\S*)?$", re.IGNORECASE)


def split_company_input(raw: str) -> tuple[str | None, str | None]:
    """One field, two possible meanings: a person types either a company name or its website.
    Returns `(name, domain)` with exactly one of them set. A scheme, a `www.` prefix or a
    domain-shaped single word is a website; anything else (including "Acme Inc.", which has a
    space) is a name."""
    value = raw.strip()
    if not value:
        return None, None
    if _PROTOCOL_RE.match(value.lower()) or _WWW_RE.match(value.lower()):
        return None, normalize_domain(value)
    if _DOMAIN_SHAPED_RE.match(value):
        return None, normalize_domain(value)
    return value, None


async def _find_existing(
    session: AsyncSession,
    organization_id: uuid.UUID,
    normalized_domain: str | None,
    normalized_name: str | None,
) -> Company | None:
    """The company this domain (or, with no domain, this name) already belongs to."""
    if normalized_domain:
        stmt = select(Company).where(
            Company.organization_id == organization_id,
            func.lower(Company.domain) == normalized_domain,
        )
        return (await session.execute(stmt)).scalar_one_or_none()
    if normalized_name:
        # Only fall back to a name match when this row has no domain to key off of —
        # matching by name while a domain is present risks merging unrelated companies
        # that happen to share a display name.
        stmt = select(Company).where(
            Company.organization_id == organization_id,
            Company.domain.is_(None),
            func.lower(Company.name) == normalized_name,
        )
        return (await session.execute(stmt)).scalar_one_or_none()
    return None


async def get_or_create_company(
    session: AsyncSession,
    organization_id: uuid.UUID,
    name: str | None,
    domain: str | None,
    industry: str | None = None,
    employee_count_range: str | None = None,
    source_ingestion_run_id: uuid.UUID | None = None,
) -> tuple[Company, bool]:
    """Get-or-create with dedup by normalized domain, falling back to normalized name.
    Returns (company, created)."""
    name = _clean_company_name(name)
    normalized_domain = normalize_domain(domain)
    normalized_name = normalize_name(name)

    existing = await _find_existing(session, organization_id, normalized_domain, normalized_name)

    if existing is not None:
        # Fill in blanks from this row rather than creating a duplicate.
        if not existing.domain and normalized_domain:
            existing.domain = normalized_domain
        if not existing.industry and industry:
            existing.industry = industry
        if not existing.employee_count_range and employee_count_range:
            existing.employee_count_range = employee_count_range
        await session.flush()
        return existing, False

    company = Company(
        organization_id=organization_id,
        name=name or domain or "Unknown",
        domain=normalized_domain,
        industry=industry,
        employee_count_range=employee_count_range,
        source_ingestion_run_id=source_ingestion_run_id,
    )
    try:
        # In a savepoint: if another job created the same company a moment ago, only this insert is
        # undone, and the company that won is used. (The database refuses a second row for one
        # domain; with one job at a time that could not happen, with several it can.)
        async with session.begin_nested():
            session.add(company)
            await session.flush()
    except IntegrityError:
        winner = await _find_existing(session, organization_id, normalized_domain, normalized_name)
        if winner is None:
            raise
        return winner, False
    return company, True


async def search_company_index(
    session: AsyncSession,
    organization_id: uuid.UUID,
    industry_keywords: list[str],
    limit: int,
) -> list[Company]:
    """The "compounding index" step for Market Discovery: check companies this org has already
    discovered/enriched before paying for a live search API call. Plain keyword matching against
    `industry`/`description` — a real, working first step, not the embeddings/semantic-matching
    version discussed as a future enhancement (no pgvector/pg_trgm infra exists yet)."""
    if not industry_keywords or limit <= 0:
        return []

    keyword_conditions = [
        or_(
            Company.industry.ilike(f"%{keyword}%"),
            Company.description.ilike(f"%{keyword}%"),
        )
        for keyword in industry_keywords
    ]
    stmt = (
        select(Company)
        .where(
            Company.organization_id == organization_id,
            Company.dismissed_at.is_(None),  # a company a person rejected is never reused
            or_(*keyword_conditions),
        )
        .order_by(Company.last_enriched_at.desc().nulls_last())
        .limit(limit)
    )
    return list((await session.execute(stmt)).scalars().all())


async def active_company_ids(
    session: AsyncSession, organization_id: uuid.UUID, company_ids: list[uuid.UUID]
) -> list[uuid.UUID]:
    """`company_ids` without the companies a person marked not a fit, in the same order. An id
    that matches no company passes through, so a caller's own "not found" handling still
    applies. Every job that picks companies for automatic work goes through this."""
    if not company_ids:
        return []
    rows = await session.execute(
        select(Company.id).where(
            Company.organization_id == organization_id,
            Company.id.in_(company_ids),
            Company.dismissed_at.is_not(None),
        )
    )
    dismissed = set(rows.scalars())
    return [company_id for company_id in company_ids if company_id not in dismissed]


SORT_FIELDS = ("name", "created_at", "last_enriched_at", "enrichment_status", "qualification")
# Columns whose sort key can be NULL (never enriched / never qualified) — always sorted last
# regardless of direction, so "no value yet" doesn't visually dominate either end of the list.
_NULLABLE_SORT_FIELDS = ("last_enriched_at", "qualification")


def company_search_conditions(text: str | None) -> list[ColumnElement[bool]]:
    """What the search box on the Companies page asks for: every word must appear in the name,
    the website or the industry (any case). Empty text adds nothing."""
    return words_match(text, [Company.name, Company.domain, Company.industry])


async def list_companies(
    session: AsyncSession,
    organization_id: uuid.UUID,
    limit: int = 50,
    offset: int = 0,
    sort_by: str = "name",
    sort_dir: str = "asc",
    dismissed: str = "hide",
    search: str | None = None,
) -> tuple[list[tuple[Company, int, str | None]], int]:
    """Returns ([(company, contact_count, latest_qualification_verdict), ...], total_count).
    `dismissed` is "hide" (the default: companies a person marked not a fit are left out),
    "include" (both) or "only" (just those, so one can be restored). `search` keeps only the
    companies whose name, website or industry holds every word; the total counts only those."""
    conditions: list[ColumnElement[bool]] = [Company.organization_id == organization_id]
    if dismissed == "only":
        conditions.append(Company.dismissed_at.is_not(None))
    elif dismissed != "include":
        conditions.append(Company.dismissed_at.is_(None))
    conditions.extend(company_search_conditions(search))
    count_stmt = select(func.count()).select_from(Company).where(*conditions)
    total = (await session.execute(count_stmt)).scalar_one()

    # QualificationResult is append-only — only the newest row per company matters for display,
    # not a count, so this ranks rows per company and keeps rank 1, rather than aggregating like
    # the Contact count below. A plain `DISTINCT ON` would be simpler but is Postgres-only and
    # silently wrong (picks an arbitrary row) elsewhere — ROW_NUMBER() is portable standard SQL.
    # Joining a company to at most one row here means it can't fan out the contact count.
    ranked_qual = select(
        QualificationResult.company_id,
        QualificationResult.overall_verdict,
        func.row_number()
        .over(
            partition_by=QualificationResult.company_id,
            order_by=QualificationResult.created_at.desc(),
        )
        .label("rn"),
    ).subquery()
    latest_qual = (
        select(ranked_qual.c.company_id, ranked_qual.c.overall_verdict).where(ranked_qual.c.rn == 1)
    ).subquery()

    sortable_columns = {
        "name": Company.name,
        "created_at": Company.created_at,
        "last_enriched_at": Company.last_enriched_at,
        "enrichment_status": Company.enrichment_status,
        "qualification": latest_qual.c.overall_verdict,
    }
    column = sortable_columns[sort_by]
    order = column.desc() if sort_dir == "desc" else column.asc()
    if sort_by in _NULLABLE_SORT_FIELDS:
        order = order.nulls_last()

    stmt = (
        select(Company, func.count(Contact.id), latest_qual.c.overall_verdict)
        .outerjoin(Contact, Contact.company_id == Company.id)
        .outerjoin(latest_qual, latest_qual.c.company_id == Company.id)
        .where(*conditions)
        .group_by(Company.id, latest_qual.c.overall_verdict)
        .order_by(order, Company.id)  # stable tiebreaker for equal sort keys
        .limit(limit)
        .offset(offset)
    )
    rows = (await session.execute(stmt)).all()
    return [(row[0], row[1], row[2]) for row in rows], total


async def list_company_ids_by_source_run(
    session: AsyncSession, organization_id: uuid.UUID, source_ingestion_run_id: uuid.UUID
) -> list[uuid.UUID]:
    stmt = select(Company.id).where(
        Company.organization_id == organization_id,
        Company.source_ingestion_run_id == source_ingestion_run_id,
        Company.dismissed_at.is_(None),
    )
    return list((await session.execute(stmt)).scalars().all())


async def get_company_detail(
    session: AsyncSession, organization_id: uuid.UUID, company_id: uuid.UUID
) -> Company | None:
    stmt = (
        select(Company)
        .where(Company.organization_id == organization_id, Company.id == company_id)
        .options(selectinload(Company.contacts).selectinload(Contact.channels))
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def confirm_company(
    session: AsyncSession, organization_id: uuid.UUID, company_id: uuid.UUID
) -> Company | None:
    """Human-in-the-loop approval: the only place `Company.needs_review` is ever cleared. Exists
    to unblock role classification/drafting (`role_relevance.service.run_role_relevance_check`
    and `draft.service.generate_draft` both refuse to act on a needs_review company) after a rep
    has actually looked at a company the pipeline flagged (fuzzy domain match, market-discovery
    search hit, listicle-shaped name, etc.)."""
    company = await get_company_detail(session, organization_id, company_id)
    if company is None:
        return None
    if company.needs_review:  # confirming something never flagged is not a review decision
        record_review_decision(
            session,
            organization_id=organization_id,
            subject_type=SUBJECT_COMPANY,
            subject_id=company.id,
            company_id=company.id,
            decision=DECISION_CONFIRMED,
            was_flagged=True,
            flag_reason=company.needs_review_reason,
            snapshot=company_snapshot(company),
        )
    company.needs_review = False
    company.needs_review_reason = None
    await session.flush()
    return company


MAX_NOTE_CHARS = 500


class InvalidDismissalReasonError(ValueError):
    """The reason is not one of `NOT_A_FIT_REASONS`."""


@dataclass(frozen=True)
class CompanyHistory:
    """Work with a company that a dismissal would hide: logged outreach and sent drafts."""

    outreach_activities: int = 0
    sent_drafts: int = 0

    @property
    def any(self) -> bool:
        return bool(self.outreach_activities or self.sent_drafts)

    def describe(self) -> str:
        parts = []
        if self.outreach_activities:
            noun = "outreach activity" if self.outreach_activities == 1 else "outreach activities"
            parts.append(f"{self.outreach_activities} logged {noun}")
        if self.sent_drafts:
            noun = "sent draft" if self.sent_drafts == 1 else "sent drafts"
            parts.append(f"{self.sent_drafts} {noun}")
        return " and ".join(parts)


class CompanyHasHistoryError(Exception):
    """The company has logged outreach or sent drafts and the person has not confirmed that
    hiding it is intended. Raised by `dismiss_company`; the API turns it into a 409."""

    def __init__(self, company_name: str, history: CompanyHistory) -> None:
        self.history = history
        super().__init__(
            f"{company_name} has {history.describe()}. Marking it not a fit hides it and stops "
            "its follow-up reminders. Confirm to mark it not a fit anyway."
        )


async def company_outreach_history(
    session: AsyncSession, organization_id: uuid.UUID, company_ids: list[uuid.UUID]
) -> dict[uuid.UUID, CompanyHistory]:
    """Logged outreach and sent drafts for each company (zeros when there are none)."""
    # Late imports, like `contacts.service.delete_contact`: these modules import this one.
    from app.modules.draft.models import DRAFT_STATUS_SENT, Draft
    from app.modules.outreach.models import OutreachActivity

    if not company_ids:
        return {}
    outreach_rows = await session.execute(
        select(Contact.company_id, func.count(OutreachActivity.id))
        .join(Contact, Contact.id == OutreachActivity.contact_id)
        .where(
            OutreachActivity.organization_id == organization_id,
            Contact.company_id.in_(company_ids),
        )
        .group_by(Contact.company_id)
    )
    outreach = {company_id: count for company_id, count in outreach_rows.all()}
    sent_rows = await session.execute(
        select(Draft.company_id, func.count(Draft.id))
        .where(
            Draft.organization_id == organization_id,
            Draft.company_id.in_(company_ids),
            Draft.status == DRAFT_STATUS_SENT,
        )
        .group_by(Draft.company_id)
    )
    sent = {company_id: count for company_id, count in sent_rows.all()}
    return {
        company_id: CompanyHistory(outreach.get(company_id, 0), sent.get(company_id, 0))
        for company_id in company_ids
    }


async def dismissal_check(
    session: AsyncSession, organization_id: uuid.UUID, company_ids: list[uuid.UUID]
) -> list[tuple[uuid.UUID, str, CompanyHistory]]:
    """The companies among `company_ids` that have outreach or sent drafts, with their names, so
    a screen can ask before dismissing them. Companies with nothing to lose are not listed."""
    history = await company_outreach_history(session, organization_id, company_ids)
    flagged = [company_id for company_id, h in history.items() if h.any]
    if not flagged:
        return []
    name_rows = await session.execute(
        select(Company.id, Company.name).where(
            Company.organization_id == organization_id, Company.id.in_(flagged)
        )
    )
    names = {company_id: name for company_id, name in name_rows.all()}
    return [
        (company_id, names[company_id], history[company_id])
        for company_id in flagged
        if company_id in names
    ]


async def dismiss_company(
    session: AsyncSession,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    reason: str,
    note: str | None = None,
    acknowledge_history: bool = False,
) -> tuple[Company, bool] | None:
    """A person says this company is not a fit: it is hidden, left out of automatic work, and
    the decision is recorded with what the person was shown (docs/ai-governance.md, G4).
    Returns (company, changed), or None when there is no such company. Dismissing one that is
    already dismissed changes nothing and adds no second label. A company with logged outreach or
    sent drafts raises `CompanyHasHistoryError` unless `acknowledge_history` says the person
    has been told and still wants it hidden."""
    if reason not in NOT_A_FIT_REASONS:
        raise InvalidDismissalReasonError(f"reason must be one of {NOT_A_FIT_REASONS}")
    company = await get_company_detail(session, organization_id, company_id)
    if company is None:
        return None
    if company.dismissed_at is not None:
        return company, False
    if not acknowledge_history:
        history = (await company_outreach_history(session, organization_id, [company.id]))[
            company.id
        ]
        if history.any:
            raise CompanyHasHistoryError(company.name, history)
    clean_note = (note or "").strip()[:MAX_NOTE_CHARS] or None
    record_review_decision(
        session,
        organization_id=organization_id,
        subject_type=SUBJECT_COMPANY,
        subject_id=company.id,
        company_id=company.id,
        decision=DECISION_NOT_A_FIT,
        was_flagged=company.needs_review,
        flag_reason=company.needs_review_reason,
        snapshot=company_snapshot(company),
        reason_code=reason,
        note=clean_note,
    )
    company.dismissed_at = datetime.now(UTC)
    company.dismissed_reason = reason
    company.dismissed_note = clean_note
    await session.flush()
    return company, True


async def restore_company(
    session: AsyncSession, organization_id: uuid.UUID, company_id: uuid.UUID
) -> tuple[Company, bool] | None:
    """Undo a dismissal. The undo is recorded too, with the reason that was withdrawn, so a
    label that a person later changed their mind about can be told apart from one that stood.
    Returns (company, changed), or None when there is no such company."""
    company = await get_company_detail(session, organization_id, company_id)
    if company is None:
        return None
    if company.dismissed_at is None:
        return company, False
    record_review_decision(
        session,
        organization_id=organization_id,
        subject_type=SUBJECT_COMPANY,
        subject_id=company.id,
        company_id=company.id,
        decision=DECISION_RESTORED,
        was_flagged=company.needs_review,
        flag_reason=company.needs_review_reason,
        snapshot=company_snapshot(company),
        reason_code=company.dismissed_reason,
        note=company.dismissed_note,
    )
    company.dismissed_at = None
    company.dismissed_reason = None
    company.dismissed_note = None
    await session.flush()
    return company, True
