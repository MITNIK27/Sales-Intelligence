"""The search on Our Offerings (Phase 12): a person asks about a market, a technology or a kind of
customer, and gets an answer written only from our own material, with every claim cited.

One question is one turn of a conversation:
1. Find the knowledge cards and passages that best match it (the same hybrid search the rest of the
   app uses), limited to the chosen business units if any. A follow-up is searched together with
   the first question, so "what about life insurers?" keeps its subject.
2. List our approved offerings (all of them, or, when there are very many, those sharing words with
   the question first).
3. Ask Gemini once (G1: passages from our documents go to no other vendor; there is no fallback to
   another vendor and no fallback to an answer without them).
4. Check the answer in code (`checks.py`) and keep it with a copy of every source it cites.

When the answer cannot be written (Gemini not set up, unavailable, too slow, or nothing usable left
after checking), the turn is still kept, marked failed, with the passages that were found, so the
person sees what matched. Each person may ask `knowledge_search_daily_limit` questions a day."""

import asyncio
import logging
import re
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any

from sqlalchemy import func, or_, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.modules.documents import retrieval
from app.modules.documents.knowledge import KNOWLEDGE_VENDORS, Passage, pack
from app.modules.knowledge_search.checks import (
    KIND_CARD,
    KIND_OFFERING,
    KIND_PASSAGE,
    Checked,
    EmptyAnswerError,
    Source,
    check_answer,
    found_sources,
)
from app.modules.knowledge_search.models import (
    QUESTION_CHARS,
    TITLE_CHARS,
    TURN_FAILED,
    TURN_OK,
    KnowledgeThread,
    KnowledgeTurn,
)
from app.modules.knowledge_search.prompts import (
    PROMPT_VERSION,
    KnowledgeAnswerOut,
    build_knowledge_prompt,
)
from app.modules.llm.structured import FallbackStructuredLLM, LLMError, StructuredLLM
from app.modules.products.models import STATUS_ACTIVE, Product

logger = logging.getLogger(__name__)

ANSWER_TIMEOUT_SECONDS = 60
EARLIER_TURNS = 3
EARLIER_ANSWER_CHARS = 600
HISTORY_PAGE = 20
_OFFERING_TEXT_CHARS = 400
_WORD = re.compile(r"[a-z0-9]{3,}")


class SearchOffError(RuntimeError):
    """The search is switched off (a daily limit of 0)."""


class DailyLimitError(RuntimeError):
    pass


class ThreadNotFoundError(LookupError):
    pass


@dataclass
class Library:
    """What was found for one question: the labelled sources, the fenced blocks for the prompt, and
    any note about how the search went (for example "searching by words only")."""

    sources: dict[str, Source]
    knowledge_block: str
    offerings_text: str
    note: str | None = None


def clean_question(text: str) -> str:
    return retrieval.clean_question(text)[:QUESTION_CHARS]


def search_text(question: str, first_question: str | None) -> str:
    """What the library is searched with: a follow-up together with the question that started
    the conversation, so it keeps its subject."""
    if not first_question or first_question.strip().lower() == question.strip().lower():
        return question
    return f"{question} {first_question}"[: retrieval.MAX_QUESTION_CHARS]


def _words(text: str) -> set[str]:
    return set(_WORD.findall(text.lower()))


def _offering_words(product: Product) -> set[str]:
    profile = product.buyer_profile or {}
    extra = " ".join(
        str(x) for key in ("keywords", "problems", "area_tags") for x in profile.get(key) or []
    )
    return _words(f"{product.name} {product.description or ''} {extra}")


def choose_offerings(products: list[Product], question: str, limit: int) -> list[Product]:
    """All the offerings when they fit within `limit`; otherwise the ones sharing the most words
    with the question first (then by name), so a long list cannot crowd out the relevant ones."""
    if len(products) <= limit:
        return products
    asked = _words(question)
    ranked = sorted(products, key=lambda p: (-len(asked & _offering_words(p)), p.name.lower()))
    return ranked[: max(0, limit)]


def offering_line(label: str, product: Product) -> str:
    profile = product.buyer_profile or {}
    parts = [f"[{label}] {product.name} ({product.kind})"]
    description = " ".join((product.description or "").split())[:_OFFERING_TEXT_CHARS]
    if description:
        parts.append(f"  What it is: {description}")
    problems = [str(x) for x in profile.get("problems") or []][:5]
    if problems:
        parts.append(f"  Problems it solves: {'; '.join(problems)}")
    keywords = [str(x) for x in profile.get("keywords") or []][:8]
    if keywords:
        parts.append(f"  Keywords: {', '.join(keywords)}")
    return "\n".join(parts)


async def find_library(
    session: AsyncSession,
    organization_id: uuid.UUID,
    text: str,
    business_units: list[str],
    settings: Settings,
) -> Library:
    """The cards, passages and offerings to answer from, labelled K1... and O1...."""
    products = list(
        (
            await session.execute(
                select(Product)
                .where(Product.organization_id == organization_id, Product.status == STATUS_ACTIVE)
                .order_by(Product.name)
            )
        )
        .scalars()
        .all()
    )
    chosen = choose_offerings(products, text, settings.knowledge_search_max_offerings)
    if not settings.documents_enabled:
        return build_library(chosen, [], 0, "Documents are switched off.")

    query = await retrieval.embed_question(text)
    cards = await retrieval.search_cards(
        session,
        organization_id,
        text,
        limit=settings.knowledge_search_cards,
        query=query,
        business_units=business_units or None,
    )
    outcome = await retrieval.search(
        session,
        organization_id,
        text,
        limit=settings.knowledge_search_passages,
        query=query,
        business_units=business_units or None,
    )
    passages = [
        Passage(
            document_name=card.document_name,
            locator=card.locator,
            text=card.statement,
            chunk_id=str(card.chunk_id),
            document_id=str(card.document_id),
            version=card.version,
            card_id=str(card.card_id),
            quote=card.quote,
        )
        for card in cards
    ] + [
        Passage(
            document_name=hit.document_name,
            locator=hit.locator,
            text=hit.text,
            chunk_id=str(hit.chunk_id),
            document_id=str(hit.document_id),
            version=hit.version,
        )
        for hit in outcome.hits
    ]
    return build_library(
        chosen, passages, settings.knowledge_search_max_chars, query.note or outcome.note
    )


def build_library(
    offerings: list[Product], passages: list[Passage], max_chars: int, note: str | None = None
) -> Library:
    """Label the offerings O1... and pack the cards and passages K1... (best first, within
    `max_chars`), keeping each under its label for the checks. Each passage needs its own
    `card_id` or `chunk_id`. Shared with the eval, so it measures what the app sends."""
    sources: dict[str, Source] = {}
    lines: list[str] = []
    for i, product in enumerate(offerings, start=1):
        label = f"O{i}"
        lines.append(offering_line(label, product))
        sources[label] = Source(
            label=label,
            kind=KIND_OFFERING,
            title=product.name,
            text=product.description or "",
            product_id=str(product.id) if product.id else "",
        )
    by_key = {p.card_id or p.chunk_id: p for p in passages}
    knowledge = pack(passages, max_chars) if max_chars > 0 else pack([], 0)
    for ref in knowledge.refs:
        passage = by_key[ref.get("card_id") or ref["chunk_id"]]
        sources[ref["label"]] = Source(
            label=ref["label"],
            kind=KIND_CARD if passage.card_id else KIND_PASSAGE,
            title=passage.document_name,
            text=passage.text,
            locator=passage.locator,
            quote=passage.quote,
            document_id=passage.document_id,
            version=passage.version,
        )
    return Library(sources, knowledge.block, "\n\n".join(lines), note)


def earlier_text(turns: list[KnowledgeTurn]) -> str:
    """The last few answered turns, oldest first, as plain text for the prompt."""
    answered = [t for t in turns if t.status == TURN_OK][-EARLIER_TURNS:]
    parts: list[str] = []
    for turn in answered:
        given = turn.answer or {}
        answer = " ".join(f"{given.get('headline', '')} {given.get('answer', '')}".split())
        if len(answer) > EARLIER_ANSWER_CHARS:
            answer = answer[:EARLIER_ANSWER_CHARS].rsplit(" ", 1)[0] + " ..."
        parts.append(f"Question: {turn.question}\nAnswer: {answer}")
    return "\n\n".join(parts)


async def questions_today(
    session: AsyncSession, organization_id: uuid.UUID, user_id: uuid.UUID | None
) -> int:
    since = datetime.now(UTC) - timedelta(days=1)
    return (
        await session.scalar(
            select(func.count(KnowledgeTurn.id))
            .join(KnowledgeThread, KnowledgeThread.id == KnowledgeTurn.thread_id)
            .where(
                KnowledgeThread.organization_id == organization_id,
                KnowledgeThread.user_id == user_id
                if user_id is not None
                else KnowledgeThread.user_id.is_(None),
                KnowledgeTurn.created_at >= since,
            )
        )
        or 0
    )


@dataclass
class Written:
    """The checked answer, or why there is none."""

    checked: Checked | None
    error: str | None = None


async def write_answer(
    llm: StructuredLLM, question: str, library: Library, earlier: str = ""
) -> Written:
    """Ask Gemini once (G1) and check what it wrote. Shared with the eval."""
    chain = llm.restricted_to(KNOWLEDGE_VENDORS) if isinstance(llm, FallbackStructuredLLM) else llm
    if isinstance(chain, FallbackStructuredLLM) and chain.is_empty:
        return Written(None, "Gemini is not set up, so no answer can be written.")
    prompt = build_knowledge_prompt(
        question, library.offerings_text, library.knowledge_block, earlier
    )
    try:
        async with asyncio.timeout(ANSWER_TIMEOUT_SECONDS):
            raw = await chain.generate(prompt, KnowledgeAnswerOut)
    except TimeoutError:
        return Written(None, "Writing the answer took too long.")
    except LLMError as exc:
        logger.info("the search answer could not be written: %s", exc)
        return Written(None, "The answer could not be written just now.")
    try:
        checked = check_answer(raw, library.sources)
    except EmptyAnswerError:
        return Written(None, "The answer could not be written just now.")
    if checked.removed:
        logger.info("search answer: removed %s", "; ".join(checked.removed))
    return Written(checked)


async def ask(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID | None,
    llm: StructuredLLM,
    question: str,
    business_units: list[str],
    thread: KnowledgeThread | None = None,
) -> tuple[KnowledgeThread, KnowledgeTurn]:
    """Answer `question`, as a new conversation or (with `thread`) a follow-up in one. The caller
    commits."""
    settings = get_settings()
    if settings.knowledge_search_daily_limit <= 0:
        raise SearchOffError("The search is switched off.")
    question = clean_question(question)
    if await questions_today(session, organization_id, user_id) >= (
        settings.knowledge_search_daily_limit
    ):
        raise DailyLimitError(
            f"You have asked {settings.knowledge_search_daily_limit} questions in the last day, "
            "the most allowed. Try again later."
        )

    turns: list[KnowledgeTurn] = []
    if thread is None:
        thread = KnowledgeThread(
            organization_id=organization_id,
            user_id=user_id,
            title=question[:TITLE_CHARS],
            business_units=sorted(set(business_units)),
        )
        session.add(thread)
        await session.flush()
    else:
        turns = await _turns(session, thread.id)
        business_units = list(thread.business_units or [])

    first = turns[0].question if turns else None
    library = await find_library(
        session, organization_id, search_text(question, first), business_units, settings
    )
    written = await write_answer(llm, question, library, earlier_text(turns))
    turn = KnowledgeTurn(
        thread_id=thread.id,
        position=len(turns) + 1,
        question=question,
        prompt_version=PROMPT_VERSION,
        model_used=getattr(llm, "last_model", None),
    )
    note = {"note": library.note} if library.note else {}
    if written.checked is not None:
        turn.status = TURN_OK
        turn.answer = written.checked.answer | note
        turn.sources = written.checked.sources
    else:
        turn.status = TURN_FAILED
        turn.error = written.error
        turn.answer = note
        turn.sources = found_sources(library.sources)
    session.add(turn)
    thread.updated_at = datetime.now(UTC)
    await session.flush()
    return thread, turn


async def _turns(session: AsyncSession, thread_id: uuid.UUID) -> list[KnowledgeTurn]:
    return list(
        (
            await session.execute(
                select(KnowledgeTurn)
                .where(KnowledgeTurn.thread_id == thread_id)
                .order_by(KnowledgeTurn.position)
            )
        )
        .scalars()
        .all()
    )


async def get_thread(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID | None,
    thread_id: uuid.UUID,
) -> tuple[KnowledgeThread, list[KnowledgeTurn]]:
    """A conversation and its turns. Someone else's conversation is "not found", never shown."""
    thread = await session.get(KnowledgeThread, thread_id)
    if (
        thread is None
        or thread.organization_id != organization_id
        or thread.user_id is None
        or thread.user_id != user_id
    ):
        raise ThreadNotFoundError("That search was not found.")
    return thread, await _turns(session, thread.id)


def _like(text: str) -> str:
    escaped = text.replace("\\", "\\\\").replace("%", "\\%").replace("_", "\\_")
    return f"%{escaped}%"


async def list_threads(
    session: AsyncSession,
    organization_id: uuid.UUID,
    user_id: uuid.UUID | None,
    query: str | None = None,
    limit: int = HISTORY_PAGE,
    offset: int = 0,
) -> tuple[list[tuple[KnowledgeThread, int]], int]:
    """The person's own conversations, latest first, with how many questions each has. `query`
    matches any question asked in it."""
    if user_id is None:
        return [], 0
    where: list[Any] = [
        KnowledgeThread.organization_id == organization_id,
        KnowledgeThread.user_id == user_id,
    ]
    if query and query.strip():
        pattern = _like(" ".join(query.split()))
        asked = select(KnowledgeTurn.thread_id).where(
            KnowledgeTurn.question.ilike(pattern, escape="\\")
        )
        where.append(
            or_(KnowledgeThread.title.ilike(pattern, escape="\\"), KnowledgeThread.id.in_(asked))
        )
    total = await session.scalar(select(func.count(KnowledgeThread.id)).where(*where)) or 0
    counts = (
        select(KnowledgeTurn.thread_id, func.count(KnowledgeTurn.id).label("n"))
        .group_by(KnowledgeTurn.thread_id)
        .subquery()
    )
    rows = (
        await session.execute(
            select(KnowledgeThread, func.coalesce(counts.c.n, 0))
            .outerjoin(counts, counts.c.thread_id == KnowledgeThread.id)
            .where(*where)
            .order_by(KnowledgeThread.updated_at.desc(), KnowledgeThread.id)
            .limit(limit)
            .offset(offset)
        )
    ).all()
    return [(thread, int(n)) for thread, n in rows], int(total)
