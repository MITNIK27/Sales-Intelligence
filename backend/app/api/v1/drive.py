"""Google Drive links as a source of documents (Phase 11). Everyone may see the list, add a link
and check a link they added; checking every link, stopping, pausing, removing and hiding files is
for managers and admins (`LEADS_ONLY`)."""

import uuid

from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.core.tenancy import DEFAULT_ORGANIZATION_ID
from app.db.session import get_db
from app.modules.auth.deps import require, signed_in
from app.modules.auth.models import User
from app.modules.auth.permissions import Action, allowed
from app.modules.documents import service as documents_service
from app.modules.documents.service import DocumentBusyError
from app.modules.drive import connection, service
from app.modules.drive.client import AccessRefusedError, DriveError
from app.modules.drive.links import BUSINESS_UNIT_LABEL
from app.modules.drive.schemas import (
    ConnectedOut,
    ConnectRequest,
    DriveFileOut,
    DriveSourceIn,
    DriveSourceOut,
    DriveSourceUpdate,
    DriveStatus,
    SourceRemoved,
    SyncStarted,
    SyncStopped,
)

router = APIRouter(
    prefix="/drive",
    tags=["drive"],
    dependencies=[Depends(require(Action.DOCUMENTS_ADD_DRIVE_LINK))],
)
LEADS_ONLY = [Depends(require(Action.DOCUMENTS_MANAGE_DRIVE))]


def _refusal(exc: Exception) -> HTTPException:
    if isinstance(exc, service.DriveSourceNotFoundError | service.DriveFileNotFoundError):
        return HTTPException(status_code=404, detail="Not found.")
    if isinstance(exc, DocumentBusyError | service.DriveBusyError):
        return HTTPException(status_code=409, detail=str(exc))
    if isinstance(exc, service.DuplicateSourceError):
        return HTTPException(
            status_code=409,
            detail={"message": str(exc), "source_id": str(exc.existing.id)},
        )
    return HTTPException(status_code=400, detail=str(exc))


_REFUSALS = (
    DocumentBusyError,
    service.DriveBusyError,
    service.DriveSourceNotFoundError,
    service.DriveFileNotFoundError,
    service.DuplicateSourceError,
    service.InvalidBusinessUnitError,
)


def _out(
    source: object, counts: dict[str, int], reading: dict[str, int] | None = None
) -> DriveSourceOut:
    out = DriveSourceOut.model_validate(source)
    out.files = counts
    out.reading = reading or {}
    return out


@router.get("/status", response_model=DriveStatus)
async def drive_status(
    user: User = Depends(signed_in), session: AsyncSession = Depends(get_db)
) -> DriveStatus:
    settings = get_settings()
    setup = service.setup_state(settings)
    user_access = setup.access == service.ACCESS_USER
    return DriveStatus(
        enabled=settings.drive_enabled,
        access=settings.drive_access,
        ready=setup.ready,
        account_email=setup.account_email,
        problem=setup.problem,
        business_units=BUSINESS_UNIT_LABEL,
        **await service.sync_status(session, DEFAULT_ORGANIZATION_ID),
        connected=user_access
        and user.id is not None
        and await connection.connected(session, user.id) is not None,
        google_client_id=(settings.google_oauth_client_id or None) if user_access else None,
    )


@router.post("/connection", response_model=ConnectedOut)
async def connect(
    body: ConnectRequest,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> ConnectedOut:
    """Keeps the read-only Google permission the person just allowed (DRIVE_ACCESS=user), so their
    checks never ask again. Refused unless it was given to this app, by their own account, for
    reading only."""
    settings = get_settings()
    setup = service.setup_state(settings)
    if not setup.ready or setup.access != service.ACCESS_USER or user.id is None:
        raise HTTPException(status_code=409, detail=setup.problem or "Not used on this server.")
    try:
        kept = await connection.connect(
            session,
            settings,
            organization_id=DEFAULT_ORGANIZATION_ID,
            user_id=user.id,
            signed_in_email=user.email,
            code=body.code,
        )
    except AccessRefusedError as exc:
        raise HTTPException(status_code=400, detail=str(exc)) from exc
    except DriveError as exc:
        raise HTTPException(status_code=503, detail=str(exc)) from exc
    await session.commit()
    return ConnectedOut(email=kept.email)


@router.get("/sources", response_model=list[DriveSourceOut])
async def list_sources(session: AsyncSession = Depends(get_db)) -> list[DriveSourceOut]:
    reading = await service.reading_counts(session, DEFAULT_ORGANIZATION_ID)
    return [
        _out(source, counts, reading.get(source.id))
        for source, counts in await service.list_sources(session, DEFAULT_ORGANIZATION_ID)
    ]


@router.post("/sources", response_model=DriveSourceOut, status_code=201)
async def add_source(
    body: DriveSourceIn, session: AsyncSession = Depends(get_db)
) -> DriveSourceOut:
    try:
        source = await service.add_source(
            session, DEFAULT_ORGANIZATION_ID, body.url, body.business_unit
        )
    except _REFUSALS as exc:
        raise _refusal(exc) from exc
    await session.commit()
    return _out(source, {})


@router.patch("/sources/{source_id}", response_model=DriveSourceOut, dependencies=LEADS_ONLY)
async def update_source(
    source_id: uuid.UUID, body: DriveSourceUpdate, session: AsyncSession = Depends(get_db)
) -> DriveSourceOut:
    try:
        source = await service.update_source(
            session,
            DEFAULT_ORGANIZATION_ID,
            source_id,
            business_unit=body.business_unit,
            enabled=body.enabled,
        )
    except _REFUSALS as exc:
        raise _refusal(exc) from exc
    await session.commit()
    return _out(source, {})


@router.delete("/sources/{source_id}", response_model=SourceRemoved, dependencies=LEADS_ONLY)
async def remove_source(
    source_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> SourceRemoved:
    try:
        removed = await service.remove_source(session, DEFAULT_ORGANIZATION_ID, source_id)
    except _REFUSALS as exc:
        raise _refusal(exc) from exc
    await session.commit()
    return SourceRemoved(documents_removed=removed)


@router.get("/sources/{source_id}/files", response_model=list[DriveFileOut])
async def list_files(
    source_id: uuid.UUID, session: AsyncSession = Depends(get_db)
) -> list[DriveFileOut]:
    try:
        rows = await service.list_files(session, DEFAULT_ORGANIZATION_ID, source_id)
    except _REFUSALS as exc:
        raise _refusal(exc) from exc
    states = await documents_service.reading_states(
        session, DEFAULT_ORGANIZATION_ID, [r.document_id for r in rows if r.document_id]
    )
    out: list[DriveFileOut] = []
    for row in rows:
        item = DriveFileOut.model_validate(row)
        if row.document_id in states:
            item.document_status, item.queue_position = states[row.document_id]
        out.append(item)
    return out


@router.post("/files/{file_id}/exclude", response_model=DriveFileOut, dependencies=LEADS_ONLY)
async def exclude_file(file_id: uuid.UUID, session: AsyncSession = Depends(get_db)) -> DriveFileOut:
    try:
        row = await service.exclude_file(session, DEFAULT_ORGANIZATION_ID, file_id)
    except _REFUSALS as exc:
        raise _refusal(exc) from exc
    await session.commit()
    return DriveFileOut.model_validate(row)


@router.post("/files/{file_id}/include", response_model=DriveFileOut, dependencies=LEADS_ONLY)
async def include_file(file_id: uuid.UUID, session: AsyncSession = Depends(get_db)) -> DriveFileOut:
    try:
        row = await service.include_file(session, DEFAULT_ORGANIZATION_ID, file_id)
    except _REFUSALS as exc:
        raise _refusal(exc) from exc
    await session.commit()
    return DriveFileOut.model_validate(row)


@router.post("/sync", response_model=SyncStarted, status_code=202)
async def start_sync(
    source_id: uuid.UUID | None = None,
    user: User = Depends(signed_in),
    session: AsyncSession = Depends(get_db),
) -> SyncStarted:
    """Checks every link now (or one). Refused while Drive is off or not set up, with the reason.
    With DRIVE_ACCESS=user it reads with the person's kept Google permission, which they give once
    (POST /drive/connection)."""
    if not allowed(user.role, Action.DOCUMENTS_MANAGE_DRIVE):
        # A rep checks only a link they added: read with their own Google access, a link they
        # cannot open would be marked "not shared" and its files as gone.
        if source_id is None:
            raise HTTPException(
                status_code=403, detail="Only managers and admins check every link."
            )
        try:
            source = await service.get_source(session, DEFAULT_ORGANIZATION_ID, source_id)
        except _REFUSALS as exc:
            raise _refusal(exc) from exc
        if source.created_by != user.id:
            raise HTTPException(status_code=403, detail="You can check the links you added.")
    setup = service.setup_state(get_settings())
    if not setup.ready:
        raise HTTPException(status_code=409, detail=setup.problem)
    reader = None
    if setup.access == service.ACCESS_USER:
        kept = await connection.connected(session, user.id) if user.id is not None else None
        if kept is None:
            raise HTTPException(
                status_code=409, detail="Allow read-only Google Drive first: press Check again."
            )
        reader = (user.id, kept.email)
    try:
        job = await service.start_sync(session, DEFAULT_ORGANIZATION_ID, source_id, reader=reader)
    except _REFUSALS as exc:
        raise _refusal(exc) from exc
    await session.commit()
    return SyncStarted(job_id=job.id)


@router.post("/sync/stop", response_model=SyncStopped, dependencies=LEADS_ONLY)
async def stop_sync(session: AsyncSession = Depends(get_db)) -> SyncStopped:
    """Stops the check that is waiting or running. A running one ends after the file it is on and
    keeps everything it has read; the rest is read by the next check."""
    outcome = await service.stop_sync(session, DEFAULT_ORGANIZATION_ID)
    await session.commit()
    return SyncStopped(outcome=outcome)
