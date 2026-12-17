"""The pitch chain (Phase 1, 2/4): build it for a contact and offering, read it, swap a link for a
stored alternative, edit the ask, approve or discard it. Building calls one model (the need
sentences) and searches our documents for proof; nothing else here calls a model."""

import uuid

from fastapi import APIRouter, Depends, HTTPException, Query
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_ORGANIZATION_ID
from app.db.session import get_db
from app.modules.draft.service import (
    CompanyNotFoundError,
    ContactNotFoundError,
    NeedsReviewError,
    ProductNotFoundError,
)
from app.modules.llm.structured import build_structured_llm
from app.modules.pitch.schemas import (
    PitchChainApproveRequest,
    PitchChainAskRequest,
    PitchChainBuildRequest,
    PitchChainOut,
    PitchChainSwapRequest,
)
from app.modules.pitch.service import (
    AlternativeNotFoundError,
    PitchChainIncompleteError,
    PitchChainLockedError,
    PitchChainNotFoundError,
    approve_pitch_chain,
    build_pitch_chain,
    discard_pitch_chain,
    get_pitch_chain,
    list_pitch_chains,
    set_ask,
    swap_link,
)

company_router = APIRouter(prefix="/companies", tags=["pitch"])
router = APIRouter(prefix="/pitch-chains", tags=["pitch"])


@company_router.post("/{company_id}/pitch-chains", response_model=PitchChainOut, status_code=201)
async def build_pitch_chain_endpoint(
    company_id: uuid.UUID,
    body: PitchChainBuildRequest,
    session: AsyncSession = Depends(get_db),
) -> PitchChainOut:
    settings = get_settings()
    llm = build_structured_llm(settings, order=settings.opportunity_llm_order)
    try:
        chain = await build_pitch_chain(
            session,
            DEFAULT_ORGANIZATION_ID,
            company_id,
            body.contact_id,
            body.product_id,
            body.draft_type,
            llm,
            opportunity_id=body.opportunity_id,
        )
    except (CompanyNotFoundError, ContactNotFoundError, ProductNotFoundError) as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except NeedsReviewError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return PitchChainOut.model_validate(chain)


@company_router.get("/{company_id}/pitch-chains", response_model=list[PitchChainOut])
async def list_pitch_chains_endpoint(
    company_id: uuid.UUID,
    contact_id: uuid.UUID | None = Query(None),
    session: AsyncSession = Depends(get_db),
) -> list[PitchChainOut]:
    chains = await list_pitch_chains(session, DEFAULT_ORGANIZATION_ID, company_id, contact_id)
    return [PitchChainOut.model_validate(c) for c in chains]


@router.get("/{chain_id}", response_model=PitchChainOut)
async def get_pitch_chain_endpoint(
    chain_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> PitchChainOut:
    try:
        chain = await get_pitch_chain(session, DEFAULT_ORGANIZATION_ID, chain_id)
    except PitchChainNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    return PitchChainOut.model_validate(chain)


@router.post("/{chain_id}/swap", response_model=PitchChainOut)
async def swap_link_endpoint(
    chain_id: uuid.UUID, body: PitchChainSwapRequest, session: AsyncSession = Depends(get_db)
) -> PitchChainOut:
    try:
        chain = await swap_link(session, DEFAULT_ORGANIZATION_ID, chain_id, body.link, body.index)
    except PitchChainNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (PitchChainLockedError, AlternativeNotFoundError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return PitchChainOut.model_validate(chain)


@router.patch("/{chain_id}/ask", response_model=PitchChainOut)
async def set_ask_endpoint(
    chain_id: uuid.UUID, body: PitchChainAskRequest, session: AsyncSession = Depends(get_db)
) -> PitchChainOut:
    try:
        chain = await set_ask(session, DEFAULT_ORGANIZATION_ID, chain_id, body.text)
    except PitchChainNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except PitchChainLockedError as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return PitchChainOut.model_validate(chain)


@router.post("/{chain_id}/approve", response_model=PitchChainOut)
async def approve_pitch_chain_endpoint(
    chain_id: uuid.UUID,
    body: PitchChainApproveRequest,
    session: AsyncSession = Depends(get_db),
) -> PitchChainOut:
    try:
        chain = await approve_pitch_chain(
            session, DEFAULT_ORGANIZATION_ID, chain_id, accept_gaps=body.accept_gaps
        )
    except PitchChainNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    except (PitchChainLockedError, PitchChainIncompleteError) as exc:
        raise HTTPException(status_code=409, detail=str(exc)) from exc
    await session.commit()
    return PitchChainOut.model_validate(chain)


@router.post("/{chain_id}/discard", response_model=PitchChainOut)
async def discard_pitch_chain_endpoint(
    chain_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> PitchChainOut:
    try:
        chain = await discard_pitch_chain(session, DEFAULT_ORGANIZATION_ID, chain_id)
    except PitchChainNotFoundError as exc:
        raise HTTPException(status_code=404, detail=str(exc)) from exc
    await session.commit()
    return PitchChainOut.model_validate(chain)
