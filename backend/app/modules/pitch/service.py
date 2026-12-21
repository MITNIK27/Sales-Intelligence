"""Building, checking and approving pitch chains.

Every link except the need sentence is chosen by code from facts the system already verified:
- Signal: the Company Brief's verified findings for the opportunity, then the company's news and
  hiring signals, then the qualification points that passed with a quote. Up to four candidates
  are kept; the first one the model could tie to a need is chosen, the rest are alternatives.
- Need: one sentence per candidate signal, from one model call. It is "verified" when the offering
  fit judgment cites the same piece of evidence as the signal (same content hash), otherwise
  "inferred". This is the rule the Brief's map used on screen, now decided here.
- Offering: the offering the rep chose, with its fit band and reasoning when it was judged.
- Proof: case-study and result cards from our documents about that offering.
- Ask: one next step, from the person's part in the decision, the offering kind and which email
  in the sequence this is.
A failed check makes the chain "incomplete" and names what is missing. Nothing here writes an
email: a person approves the chain first (G4)."""

import uuid
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import and_, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.companies.service import get_company_detail
from app.modules.documents.models import CARD_CASE_STUDY, CARD_RESULT
from app.modules.documents.retrieval import CardHit, search_cards
from app.modules.draft.models import (
    DRAFT_TYPE_FOLLOW_UP_2,
    DRAFT_TYPE_FOLLOW_UP_3,
    Draft,
)
from app.modules.draft.service import (
    CompanyNotFoundError,
    ContactNotFoundError,
    NeedsReviewError,
    ProductNotFoundError,
)
from app.modules.enrichment.service import list_company_signals
from app.modules.llm.structured import LLMError, StructuredLLM
from app.modules.opportunity.assessment import model_names
from app.modules.opportunity.evidence import item_from_record
from app.modules.opportunity.fit import latest_matches
from app.modules.opportunity.models import (
    ROLE_DECISION_MAKER,
    ROLE_INFLUENCER,
    ROLE_NOT_RELEVANT,
    ROLE_USER,
    CompanyOpportunity,
)
from app.modules.opportunity.models import STATUS_ACTIVE as OPPORTUNITY_ACTIVE
from app.modules.opportunity.relevance import resolve_relevance
from app.modules.opportunity.service import latest_assessment, list_opportunities
from app.modules.pitch.models import (
    STATUS_APPROVED,
    STATUS_DISCARDED,
    STATUS_INCOMPLETE,
    STATUS_PROPOSED,
    PitchChain,
)
from app.modules.pitch.prompts import (
    MAX_NEED_CHARS,
    NEED_PROMPT_VERSION,
    NeedsOut,
    build_need_prompt,
    needs_by_label,
)
from app.modules.products.models import KIND_PRODUCT, STATUS_ACTIVE, Product
from app.modules.products.service import get_product
from app.modules.qualification.models import QualificationResult
from app.modules.usage.context import current_user_id

MAX_SIGNALS = 4
MAX_PROOF = 4
MAX_ASK_CHARS = 300
PROOF_KINDS = (CARD_CASE_STUDY, CARD_RESULT)

SOURCE_BRIEF = "brief"
SOURCE_SIGNAL = "company_signal"
SOURCE_QUALIFICATION = "qualification"

# What a failed check says, in the words the panel shows.
CHECK_NO_SIGNAL = (
    "No sourced fact about this company was found. Run a Quick Check or the Company Brief first."
)
CHECK_SIGNAL_UNSOURCED = "The fact chosen has no quote to show where it came from."
CHECK_NO_NEED = "No likely need could be tied to the facts found for this offering."
CHECK_NEED_FAILED = "The likely need could not be written just now: {reason}"
CHECK_OFFERING_INACTIVE = "This offering is no longer active."
CHECK_NO_PROOF = "No case study or result for this offering was found in our documents."


class PitchChainNotFoundError(Exception):
    """The chain does not exist or belongs to another organization."""


class PitchChainLockedError(Exception):
    """The chain was already approved or discarded, so it cannot change."""


class PitchChainIncompleteError(Exception):
    """A chain with failed checks was approved without saying the gaps are accepted."""


class AlternativeNotFoundError(Exception):
    """The link has no alternative at that position."""


# --- the signal -----------------------------------------------------------------------------------


def _iso(value: object) -> str | None:
    if value is None:
        return None
    if isinstance(value, datetime):
        return value.isoformat()
    return str(value) or None


async def _signal_candidates(
    session: AsyncSession,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    opportunity_id: uuid.UUID | None,
) -> list[dict[str, Any]]:
    """Sourced facts about the company, best first, without repeats."""
    candidates: list[dict[str, Any]] = []
    if opportunity_id is not None:
        assessment = await latest_assessment(session, opportunity_id)
        for finding in (assessment.findings if assessment else None) or []:
            evidence = finding.get("evidence") or {}
            candidates.append(
                {
                    "text": str(finding.get("statement") or "").strip(),
                    "quote": str(evidence.get("quote") or "").strip() or None,
                    "url": evidence.get("url"),
                    "date": _iso(evidence.get("date") or evidence.get("fetched_at")),
                    "source_kind": SOURCE_BRIEF,
                    "source_label": "Company Brief research",
                    "content_hash": evidence.get("content_hash"),
                }
            )
    for record in await list_company_signals(session, organization_id, company_id):
        payload = record.raw_payload or {}
        text = str(payload.get("text") or "").strip()
        signal_type = payload.get("signal_type")
        candidates.append(
            {
                "text": text,
                "quote": text or None,  # the headline or posting title is the source text itself
                "url": payload.get("url"),
                "date": _iso(payload.get("date") or record.fetched_at),
                "source_kind": SOURCE_SIGNAL,
                "source_label": "Job posting" if signal_type == "job_posting" else "News",
                # Hashed the way the offering-fit evidence is, so a citation of it can be matched.
                "content_hash": item_from_record("", record).content_hash,
            }
        )
    latest = (
        (
            await session.execute(
                select(QualificationResult)
                .where(
                    QualificationResult.organization_id == organization_id,
                    QualificationResult.company_id == company_id,
                )
                .order_by(QualificationResult.created_at.desc())
                .limit(1)
            )
        )
        .scalars()
        .first()
    )
    for entry in (latest.criteria_results if latest else None) or []:
        # Only points that passed WITH a verified quote: an unverified "met" is not a fact.
        if entry.get("status") == "PASS" and entry.get("evidence_quote"):
            candidates.append(
                {
                    "text": str(entry.get("criterion_name") or "").strip(),
                    "quote": str(entry.get("evidence_quote")).strip(),
                    "url": None,
                    "date": _iso(latest.created_at) if latest else None,
                    "source_kind": SOURCE_QUALIFICATION,
                    "source_label": "Qualification check",
                    "content_hash": None,
                }
            )

    seen: set[str] = set()
    unique: list[dict[str, Any]] = []
    for candidate in candidates:
        key = " ".join(candidate["text"].lower().split())
        if not key or key in seen:
            continue
        seen.add(key)
        unique.append(candidate)
    return unique[:MAX_SIGNALS]


def _verified_hashes(match: Any) -> set[str]:
    """The evidence the offering-fit judgment cited, by content hash."""
    return {
        str(e.get("content_hash"))
        for e in ((match.evidence if match is not None else None) or [])
        if e.get("content_hash")
    }


async def _attach_needs(
    llm: StructuredLLM,
    company_name: str,
    industry: str | None,
    product: Product,
    candidates: list[dict[str, Any]],
    cited: set[str],
) -> tuple[str, str | None]:
    """Write the need sentence onto each candidate (None when there is none). Returns the model
    that answered and an error message if the call failed."""
    labelled = [(f"S{i}", c) for i, c in enumerate(candidates, start=1)]
    try:
        out = await llm.generate(
            build_need_prompt(
                company_name,
                industry,
                product,
                [(label, c["text"], c.get("quote")) for label, c in labelled],
            ),
            NeedsOut,
        )
    except LLMError as exc:
        for _, candidate in labelled:
            candidate["need"] = None
        return "none", str(exc)[:200]
    answers = needs_by_label(out, [(label, c["text"]) for label, c in labelled])
    for label, candidate in labelled:
        answer = answers.get(label)
        text = " ".join((answer.need if answer else "").split())[:MAX_NEED_CHARS]
        candidate["need"] = (
            {
                "text": text,
                "verified": bool(candidate.get("content_hash"))
                and candidate.get("content_hash") in cited,
                "problem": (answer.problem or "").strip()[:200] or None if answer else None,
            }
            if text
            else None
        )
    return model_names(llm), None


# --- the proof and the ask ------------------------------------------------------------------------


def _proof(hit: CardHit) -> dict[str, Any]:
    return {
        "card_id": str(hit.card_id),
        "document_id": str(hit.document_id),
        "document_name": hit.document_name,
        "version": hit.version,
        "uploaded_at": _iso(hit.uploaded_at),
        "source": hit.source,
        "source_url": hit.source_url,
        "source_modified_at": _iso(hit.source_modified_at),
        "locator": hit.locator,
        "kind": hit.kind,
        "statement": hit.statement,
        "quote": hit.quote,
        "client": hit.client,
        "industry": hit.industry,
        "about_offering": hit.about_offering,
    }


async def _proof_candidates(
    session: AsyncSession, organization_id: uuid.UUID, product: Product, question: str
) -> list[dict[str, Any]]:
    hits = await search_cards(
        session,
        organization_id,
        question,
        product_ids=[product.id],
        limit=MAX_PROOF * 2,
        kinds=PROOF_KINDS,
    )
    # Cards about this offering first; general documents after; same order otherwise.
    hits.sort(key=lambda h: not h.about_offering)
    return [_proof(h) for h in hits[:MAX_PROOF]]


def ask_for(role: str | None, offering_kind: str, draft_type: str) -> str:
    """One next step, in plain words, from the person's part in the decision, what kind of offering
    it is (a product can be shown; a service is talked through) and where in the sequence this
    email is. A person can edit it."""
    step = "a short walkthrough" if offering_kind == KIND_PRODUCT else "a 20-minute conversation"
    if draft_type == DRAFT_TYPE_FOLLOW_UP_3:
        return (
            "Close politely and leave the door open; if this is not theirs to look at, ask who "
            "would be the right person."
        )
    if role == ROLE_NOT_RELEVANT:
        return "Ask who on their team would be the right person to talk to about this."
    ask = {
        ROLE_DECISION_MAKER: f"Offer {step} to see whether this is worth a closer look.",
        ROLE_INFLUENCER: f"Offer {step} to compare notes on how they handle this today.",
        ROLE_USER: f"Offer {step} on how this affects their day-to-day work.",
    }.get(role or "", f"Offer {step}.")
    if draft_type == DRAFT_TYPE_FOLLOW_UP_2:
        ask += " If it is not theirs to look at, ask who would be."
    return ask


async def _role_in_deal(
    session: AsyncSession,
    opportunity_id: uuid.UUID | None,
    product_id: uuid.UUID,
    contact_id: uuid.UUID,
) -> str | None:
    if opportunity_id is None:
        return None
    for scope in (product_id, None):
        resolved = (await resolve_relevance(session, opportunity_id, scope)).get(contact_id)
        if resolved is not None:
            return resolved.role
    return None


# --- checks ---------------------------------------------------------------------------------------


def check_links(links: dict[str, Any], offering_active: bool, need_error: str | None) -> list[str]:
    """Every check that fails, in plain words. Empty means the chain is complete."""
    failed: list[str] = []
    signal = links["signal"]["chosen"]
    if signal is None:
        failed.append(CHECK_NO_SIGNAL)
    else:
        if not signal.get("quote"):
            failed.append(CHECK_SIGNAL_UNSOURCED)
        if links["need"] is None:
            failed.append(
                CHECK_NEED_FAILED.format(reason=need_error) if need_error else CHECK_NO_NEED
            )
    if not offering_active:
        failed.append(CHECK_OFFERING_INACTIVE)
    if links["proof"]["chosen"] is None:
        failed.append(CHECK_NO_PROOF)
    return failed


def _status_for(checks: list[str]) -> str:
    return STATUS_INCOMPLETE if checks else STATUS_PROPOSED


# --- building -------------------------------------------------------------------------------------


async def build_pitch_chain(
    session: AsyncSession,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    contact_id: uuid.UUID,
    product_id: uuid.UUID,
    draft_type: str,
    llm: StructuredLLM,
    opportunity_id: uuid.UUID | None = None,
) -> PitchChain:
    company = await get_company_detail(session, organization_id, company_id)
    if company is None:
        raise CompanyNotFoundError(f"company {company_id} not found")
    contact = next((c for c in company.contacts if c.id == contact_id), None)
    if contact is None:
        raise ContactNotFoundError(f"contact {contact_id} not found on this company")
    if company.needs_review:
        raise NeedsReviewError(f"company {company_id} needs review before a pitch")
    if company.dismissed_at is not None:
        raise NeedsReviewError(f"company {company_id} was marked not a fit; restore it first")
    if contact.needs_review:
        raise NeedsReviewError(f"contact {contact_id} needs review before a pitch")
    product = await get_product(session, organization_id, product_id)
    if product is None:
        raise ProductNotFoundError(f"product {product_id} not found")
    if opportunity_id is not None:
        opportunity = await session.get(CompanyOpportunity, opportunity_id)
        if opportunity is None or opportunity.company_id != company_id:
            raise CompanyNotFoundError(f"opportunity {opportunity_id} not found on this company")

    match = (
        (await latest_matches(session, opportunity_id)).get(product.id)
        if opportunity_id is not None
        else None
    )
    candidates = await _signal_candidates(session, organization_id, company_id, opportunity_id)
    model_used, need_error = "none", None
    if candidates:
        model_used, need_error = await _attach_needs(
            llm, company.name, company.industry, product, candidates, _verified_hashes(match)
        )
        # Facts the model could tie to a need come first; the order is otherwise kept.
        candidates.sort(key=lambda c: c.get("need") is None)
    signal = candidates[0] if candidates else None
    need = signal.get("need") if signal else None

    question = f"{product.name}. {need['text'] if need else (signal['text'] if signal else '')}"
    proofs = await _proof_candidates(session, organization_id, product, question)
    role = await _role_in_deal(session, opportunity_id, product.id, contact_id)

    links: dict[str, Any] = {
        "signal": {"chosen": signal, "alternatives": candidates[1:]},
        "need": need,
        "offering": {
            "product_id": str(product.id),
            "name": product.name,
            "kind": product.kind,
            "band": match.band if match else None,
            "score": match.score if match else None,
            "reasoning": match.reasoning if match else None,
        },
        "proof": {"chosen": proofs[0] if proofs else None, "alternatives": proofs[1:]},
        "ask": {"text": ask_for(role, product.kind, draft_type), "role": role, "edited": False},
    }
    checks = check_links(links, product.status == STATUS_ACTIVE, need_error)
    chain = PitchChain(
        organization_id=organization_id,
        company_id=company_id,
        contact_id=contact_id,
        product_id=product.id,
        company_opportunity_id=opportunity_id,
        draft_type=draft_type,
        status=_status_for(checks),
        links=links,
        checks=checks,
        created_by_user_id=current_user_id(),
        model_used=model_used[:50],
        prompt_version=NEED_PROMPT_VERSION if model_used != "none" else None,
    )
    session.add(chain)
    await session.flush()
    return chain


# --- reading and changing -------------------------------------------------------------------------


async def get_pitch_chain(
    session: AsyncSession, organization_id: uuid.UUID, chain_id: uuid.UUID
) -> PitchChain:
    chain = await session.get(PitchChain, chain_id)
    if chain is None or chain.organization_id != organization_id:
        raise PitchChainNotFoundError(f"pitch chain {chain_id} not found")
    return chain


async def list_pitch_chains(
    session: AsyncSession,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    contact_id: uuid.UUID | None = None,
) -> list[PitchChain]:
    conditions = [
        PitchChain.organization_id == organization_id,
        PitchChain.company_id == company_id,
    ]
    if contact_id is not None:
        conditions.append(PitchChain.contact_id == contact_id)
    stmt = select(PitchChain).where(*conditions).order_by(PitchChain.created_at.desc())
    return list((await session.execute(stmt)).scalars().all())


async def open_pitch_chains(
    session: AsyncSession, organization_id: uuid.UUID, company_ids: list[uuid.UUID]
) -> dict[uuid.UUID, PitchChain]:
    """The newest pitch per contact that still waits for a person: proposed or incomplete, or
    approved with no email written from it yet. Pitches set aside or already used are not open."""
    if not company_ids:
        return {}
    used = select(Draft.pitch_chain_id).where(Draft.pitch_chain_id.is_not(None))
    stmt = (
        select(PitchChain)
        .where(
            PitchChain.organization_id == organization_id,
            PitchChain.company_id.in_(company_ids),
            or_(
                PitchChain.status.in_((STATUS_PROPOSED, STATUS_INCOMPLETE)),
                and_(PitchChain.status == STATUS_APPROVED, PitchChain.id.not_in(used)),
            ),
        )
        .order_by(PitchChain.created_at.asc())
    )
    newest: dict[uuid.UUID, PitchChain] = {}
    for chain in (await session.execute(stmt)).scalars():
        newest[chain.contact_id] = chain
    return newest


async def choose_offering(
    session: AsyncSession,
    organization_id: uuid.UUID,
    company_id: uuid.UUID,
    product_ids: list[uuid.UUID],
) -> tuple[uuid.UUID, uuid.UUID | None]:
    """(offering, Brief) for a pitch built without a person choosing, as the automatic run and
    company confirm do. The offering is the best-scoring judged fit among `product_ids` on any of
    the company's active Briefs, with that Brief. Without a judged fit (the fit judgment is queued,
    not awaited), the first offering given, on the company's general Brief when there is one, so
    its findings can still be the signal. A person can build again with another offering."""
    if not product_ids:
        raise ProductNotFoundError("no offering was given")
    opportunities = [
        o
        for o in await list_opportunities(session, organization_id, company_id)
        if o.status == OPPORTUNITY_ACTIVE
    ]
    best: tuple[int, uuid.UUID, uuid.UUID] | None = None
    for opportunity in opportunities:
        matches = await latest_matches(session, opportunity.id)
        for product_id in product_ids:
            match = matches.get(product_id)
            if match is not None and (best is None or match.score > best[0]):
                best = (match.score, opportunity.id, product_id)
    if best is not None:
        return best[2], best[1]
    return product_ids[0], (opportunities[0].id if opportunities else None)


def _editable(chain: PitchChain) -> None:
    if chain.status in (STATUS_APPROVED, STATUS_DISCARDED):
        raise PitchChainLockedError(f"this pitch was already {chain.status}")


async def _offering_active(session: AsyncSession, chain: PitchChain) -> bool:
    product = await session.get(Product, chain.product_id)
    return product is not None and product.status == STATUS_ACTIVE


async def _recheck(session: AsyncSession, chain: PitchChain, links: dict[str, Any]) -> None:
    chain.links = links
    chain.checks = check_links(links, await _offering_active(session, chain), None)
    chain.status = _status_for(chain.checks)
    await session.flush()


async def swap_link(
    session: AsyncSession,
    organization_id: uuid.UUID,
    chain_id: uuid.UUID,
    link: str,
    index: int,
) -> PitchChain:
    """Use the alternative at `index` for the signal or the proof. The one it replaces takes that
    alternative's place, so the list keeps its order and every alternative stays reachable from the
    screen. Swapping the signal swaps its need too, because each need belongs to its signal. No
    model is called."""
    chain = await get_pitch_chain(session, organization_id, chain_id)
    _editable(chain)
    links = dict(chain.links)
    current = dict(links[link])
    alternatives = list(current["alternatives"])
    if not 0 <= index < len(alternatives):
        raise AlternativeNotFoundError(f"there is no alternative {index + 1} for the {link}")
    chosen = alternatives[index]
    if current["chosen"] is not None:
        alternatives[index] = current["chosen"]
    else:
        alternatives.pop(index)
    links[link] = {"chosen": chosen, "alternatives": alternatives}
    if link == "signal":
        links["need"] = chosen.get("need")
    await _recheck(session, chain, links)
    return chain


async def set_ask(
    session: AsyncSession, organization_id: uuid.UUID, chain_id: uuid.UUID, text: str
) -> PitchChain:
    chain = await get_pitch_chain(session, organization_id, chain_id)
    _editable(chain)
    links = dict(chain.links)
    links["ask"] = {**links["ask"], "text": " ".join(text.split())[:MAX_ASK_CHARS], "edited": True}
    await _recheck(session, chain, links)
    return chain


async def approve_pitch_chain(
    session: AsyncSession,
    organization_id: uuid.UUID,
    chain_id: uuid.UUID,
    accept_gaps: bool = False,
) -> PitchChain:
    """A person approves the reasoning. A chain with failed checks is approved only when the person
    says the gaps are accepted (for example, writing without proof); the email then says so."""
    chain = await get_pitch_chain(session, organization_id, chain_id)
    _editable(chain)
    if chain.checks and not accept_gaps:
        raise PitchChainIncompleteError("this pitch is missing: " + " ".join(chain.checks))
    chain.status = STATUS_APPROVED
    chain.approved_by_user_id = current_user_id()
    chain.approved_at = datetime.now(UTC)
    await session.flush()
    return chain


async def discard_pitch_chain(
    session: AsyncSession, organization_id: uuid.UUID, chain_id: uuid.UUID
) -> PitchChain:
    chain = await get_pitch_chain(session, organization_id, chain_id)
    if chain.status == STATUS_DISCARDED:
        return chain
    chain.status = STATUS_DISCARDED
    await session.flush()
    return chain
