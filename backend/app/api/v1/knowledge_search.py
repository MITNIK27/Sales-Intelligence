"""The search on Our Offerings (Phase 12): ask a question, ask follow-ups, see your own earlier
searches. Every route needs `knowledge.search`; a person only ever sees their own conversations."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_ORGANIZATION_ID
from app.db.session import get_db
from app.modules.auth.deps import require
from app.modules.auth.models import User
from app.modules.auth.permissions import Action
from app.modules.documents.retrieval import EmptyQuestionError
from app.modules.knowledge_search.models import KnowledgeThread, KnowledgeTurn
from app.modules.knowledge_search.schemas import (
    AskRequest,
    FollowUpRequest,
    SourceOut,
    ThreadList,
    ThreadOut,
    ThreadSummaryOut,
    TurnOut,
)
from app.modules.knowledge_search.service import (
    HISTORY_PAGE,
    DailyLimitError,
    SearchOffError,
    ThreadNotFoundError,
    ask,
    get_thread,
    list_threads,
    questions_today,
)
from app.modules.llm.structured import StructuredLLM, build_structured_llm
from app.modules.usage.context import usage_scope

router = APIRouter(prefix="/knowledge-search", tags=["knowledge-search"])

_SEARCH = require(Action.KNOWLEDGE_SEARCH)


def get_llm() -> StructuredLLM:
    """Gemini only: the prompt carries passages from our documents (G1). Tests replace this."""
    return build_structured_llm(get_settings(), order="gemini")


def _turn_out(turn: KnowledgeTurn) -> TurnOut:
    return TurnOut(
        id=turn.id,
        position=turn.position,
        question=turn.question,
        status=turn.status,
        error=turn.error,
        answer=turn.answer or {},
        sources=[SourceOut(**s) for s in turn.sources or []],
        created_at=turn.created_at,
    )


async def _thread_out(
    session: AsyncSession, user: User, thread: KnowledgeThread, turns: list[KnowledgeTurn]
) -> ThreadOut:
    used = await questions_today(session, DEFAULT_ORGANIZATION_ID, user.id)
    return ThreadOut(
        id=thread.id,
        title=thread.title,
        business_units=list(thread.business_units or []),
        created_at=thread.created_at,
        updated_at=thread.updated_at,
        turns=[_turn_out(t) for t in turns],
        questions_left=max(0, get_settings().knowledge_search_daily_limit - used),
    )


async def _answer(
    session: AsyncSession,
    user: User,
    llm: StructuredLLM,
    question: str,
    business_units: list[str],
    thread: KnowledgeThread | None,
) -> ThreadOut:
    try:
        with usage_scope(organization_id=DEFAULT_ORGANIZATION_ID, task="knowledge_search"):
            thread, _ = await ask(
                session, DEFAULT_ORGANIZATION_ID, user.id, llm, question, business_units, thread
            )
    except EmptyQuestionError as exc:
        raise HTTPException(status_code=422, detail=str(exc)) from exc
    except SearchOffError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    except DailyLimitError as exc:
        raise HTTPException(status_code=429, detail=str(exc)) from exc
    await session.commit()
    thread, turns = await get_thread(session, DEFAULT_ORGANIZATION_ID, user.id, thread.id)
    return await _thread_out(session, user, thread, turns)


@router.post("", response_model=ThreadOut)
async def ask_endpoint(
    body: AskRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(_SEARCH),
    llm: StructuredLLM = Depends(get_llm),
) -> ThreadOut:
    """Start a conversation with a first question; the answer comes back in it."""
    return await _answer(session, user, llm, body.question, body.business_units, None)


# The history route comes before "/{thread_id}", which would otherwise claim "/history".


@router.get("/history", response_model=ThreadList)
async def history_endpoint(
    q: str | None = Query(default=None, max_length=200),
    limit: int = Query(default=HISTORY_PAGE, ge=1, le=100),
    offset: int = Query(default=0, ge=0),
    session: AsyncSession = Depends(get_db),
    user: User = Depends(_SEARCH),
) -> ThreadList:
    """This person's own conversations, latest first."""
    rows, total = await list_threads(session, DEFAULT_ORGANIZATION_ID, user.id, q, limit, offset)
    return ThreadList(
        items=[
            ThreadSummaryOut(
                id=thread.id,
                title=thread.title,
                business_units=list(thread.business_units or []),
                questions=count,
                created_at=thread.created_at,
                updated_at=thread.updated_at,
            )
            for thread, count in rows
        ],
        total=total,
    )


@router.get("/{thread_id}", response_model=ThreadOut)
async def thread_endpoint(
    thread_id: uuid.UUID,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(_SEARCH),
) -> ThreadOut:
    """One earlier conversation, every answer as it was given."""
    try:
        thread, turns = await get_thread(session, DEFAULT_ORGANIZATION_ID, user.id, thread_id)
    except ThreadNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return await _thread_out(session, user, thread, turns)


@router.post("/{thread_id}/turns", response_model=ThreadOut)
async def follow_up_endpoint(
    thread_id: uuid.UUID,
    body: FollowUpRequest,
    session: AsyncSession = Depends(get_db),
    user: User = Depends(_SEARCH),
    llm: StructuredLLM = Depends(get_llm),
) -> ThreadOut:
    """Ask a follow-up in one of your conversations."""
    try:
        thread, _ = await get_thread(session, DEFAULT_ORGANIZATION_ID, user.id, thread_id)
    except ThreadNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return await _answer(session, user, llm, body.question, [], thread)
