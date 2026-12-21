"""Drive links as people manage them: add, change, remove, take a file out or let it back in, and
start a check. Also the job the worker runs and the daily schedule.

Whose Google access reads the links is one setting, `drive_access` (ADR 0021), and the sync does not
care which:
- "user": each person allows read-only Drive once, in Google's window; the lasting permission is
  kept encrypted (`connection.py`) and every check they start reads with it, without asking again.
  There is no automatic daily check. (Checks queued before this, with an hour's access in
  `drive_access_grants`, are still read with that.)
- "service_account": the server's own Google account; checked every `drive_check_hours`."""

import uuid
from collections.abc import Iterator
from contextlib import contextmanager
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import delete, func, or_, select
from sqlalchemy.exc import DBAPIError
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings, get_settings
from app.modules.documents.models import SOURCE_DRIVE, Document
from app.modules.documents.service import delete_document, is_lock_timeout
from app.modules.drive import connection
from app.modules.drive.client import (
    DriveClient,
    GoogleDriveClient,
    NotConfiguredError,
    load_service_account,
)
from app.modules.drive.links import BUSINESS_UNITS, KIND_UNSUPPORTED, parse_link
from app.modules.drive.models import (
    ACCESS_PENDING,
    ACCESS_UNSUPPORTED,
    FILE_EXCLUDED,
    FILE_SKIPPED,
    DriveAccessGrant,
    DriveFile,
    DriveSource,
)
from app.modules.drive.sync import Progress, counts_dict, run_sync
from app.modules.jobs.heartbeat import worker_state
from app.modules.jobs.models import STATUS_DONE, STATUS_FAILED, STATUS_PENDING, STATUS_RUNNING, Job
from app.modules.jobs.service import enqueue_job
from app.modules.usage.context import current_user_id

JOB_TYPE_SYNC_DRIVE = "sync_drive"
# Set in the running job's payload by `stop_sync`; the check looks for it between files.
STOP_REQUESTED = "stop_requested"

ACCESS_USER = "user"
ACCESS_SERVICE_ACCOUNT = "service_account"

# A failed automatic check is not retried every hour on its own (as the offerings sync).
FAILED_SYNC_BACKOFF = timedelta(hours=6)


class DriveSourceNotFoundError(LookupError):
    """No such link (or it belongs to another organisation)."""


class DriveFileNotFoundError(LookupError):
    """No such file under that link."""


class DuplicateSourceError(ValueError):
    """The link points to something already on the list."""

    def __init__(self, existing: DriveSource) -> None:
        self.existing = existing
        super().__init__("This file or folder is already on the list.")


class InvalidBusinessUnitError(ValueError):
    """Not one of the five business units."""


class DriveBusyError(Exception):
    """A check is working on exactly this row right now, so the database would not let it change in
    time. Nothing was changed; trying again in a few seconds works."""

    def __init__(self) -> None:
        super().__init__("A check is working on this right now. Try again in a few seconds.")


@contextmanager
def _unless_busy() -> Iterator[None]:
    """Turns a database lock timeout into `DriveBusyError`; any other database error is raised as
    it is. The caller's transaction is not committed, so nothing is half changed."""
    try:
        yield
    except DBAPIError as exc:
        if not is_lock_timeout(exc):
            raise
        raise DriveBusyError from exc


# --- signing in -------------------------------------------------------------------------------


@dataclass(frozen=True)
class DriveSetup:
    """How this server reads Drive, for the status line. `account_email` is the address links are
    shared with (service account only; with a person's own access it is whoever checks)."""

    access: str
    ready: bool
    account_email: str | None
    problem: str | None


def make_client(settings: Settings) -> DriveClient | None:
    """The service account's client, or None when no key is set up on this server. Raises
    `NotConfiguredError` for one that is set up wrongly (a broken key)."""
    info = load_service_account(
        settings.drive_service_account_json, settings.drive_service_account_file
    )
    return GoogleDriveClient.for_service_account(info) if info is not None else None


def setup_state(settings: Settings) -> DriveSetup:
    access = settings.drive_access
    if not settings.drive_enabled:
        return DriveSetup(access, False, None, "Google Drive is switched off on this server.")
    if access == ACCESS_USER:
        # Without the app's ID, its secret and the key the kept permissions are encrypted with,
        # the server can neither tell our app's access from another's nor keep it safely.
        problem = connection.setup_problem(settings)
        if problem is not None:
            return DriveSetup(access, False, None, f"Drive is not set up yet: {problem}")
        return DriveSetup(access, True, None, None)
    try:
        client = make_client(settings)
    except NotConfiguredError as exc:
        return DriveSetup(access, False, None, str(exc))
    if client is None:
        return DriveSetup(access, False, None, "No Google account is set up on this server yet.")
    return DriveSetup(access, True, client.account_email, None)


# --- the list of links ------------------------------------------------------------------------


def _check_unit(business_unit: str) -> str:
    if business_unit not in BUSINESS_UNITS:
        raise InvalidBusinessUnitError("Choose one of the five business units.")
    return business_unit


async def get_source(
    session: AsyncSession, organization_id: uuid.UUID, source_id: uuid.UUID
) -> DriveSource:
    source = await session.get(DriveSource, source_id)
    if source is None or source.organization_id != organization_id:
        raise DriveSourceNotFoundError(f"drive link {source_id} not found")
    return source


async def add_source(
    session: AsyncSession, organization_id: uuid.UUID, url: str, business_unit: str
) -> DriveSource:
    """Adds a link. One that Drive cannot read (a Google Site, a web page) is still kept, marked
    unsupported with the reason, so the list shows what was asked for and why it is not read."""
    _check_unit(business_unit)
    parsed = parse_link(url)
    if parsed.drive_id is not None:
        existing = (
            await session.execute(
                select(DriveSource).where(
                    DriveSource.organization_id == organization_id,
                    DriveSource.drive_id == parsed.drive_id,
                )
            )
        ).scalar_one_or_none()
        if existing is not None:
            if existing.found_via_id is None:
                raise DuplicateSourceError(existing)
            # It was found inside a sheet; a person adding it makes it their own link.
            existing.found_via_id = None
            existing.depth = 0
            existing.business_unit = business_unit
            existing.created_by = current_user_id()
            await session.flush()
            return existing
    source = DriveSource(
        organization_id=organization_id,
        url=url.strip()[:1000],
        kind=parsed.kind,
        drive_id=parsed.drive_id,
        business_unit=business_unit,
        access_state=ACCESS_PENDING if parsed.supported else ACCESS_UNSUPPORTED,
        last_status=parsed.reason,
        created_by=current_user_id(),
    )
    session.add(source)
    await session.flush()
    return source


async def update_source(
    session: AsyncSession,
    organization_id: uuid.UUID,
    source_id: uuid.UUID,
    *,
    business_unit: str | None = None,
    enabled: bool | None = None,
) -> DriveSource:
    source = await get_source(session, organization_id, source_id)
    if business_unit is not None:
        source.business_unit = _check_unit(business_unit)
        documents = await _documents_of(session, source.id)
        for document in documents:
            document.business_unit = source.business_unit
    if enabled is not None:
        source.enabled = enabled
    with _unless_busy():
        await session.flush()
    return source


async def _documents_of(session: AsyncSession, source_id: uuid.UUID) -> list[Document]:
    ids = select(DriveFile.document_id).where(
        DriveFile.source_id == source_id, DriveFile.document_id.is_not(None)
    )
    return list(
        (
            await session.execute(
                select(Document).where(Document.id.in_(ids), Document.source == SOURCE_DRIVE)
            )
        ).scalars()
    )


async def _source_tree(session: AsyncSession, source: DriveSource) -> list[uuid.UUID]:
    """The link and every link found inside it (and inside those)."""
    ids = [source.id]
    frontier = [source.id]
    while frontier:
        below = list(
            (
                await session.execute(
                    select(DriveSource.id).where(DriveSource.found_via_id.in_(frontier))
                )
            ).scalars()
        )
        ids.extend(below)
        frontier = below
    return ids


async def remove_source(
    session: AsyncSession, organization_id: uuid.UUID, source_id: uuid.UUID
) -> int:
    """Removes the link, the links found inside it, and the documents read from them that no other
    link still leads to. Returns how many documents left the library."""
    source = await get_source(session, organization_id, source_id)
    tree = await _source_tree(session, source)
    candidates = set(
        (
            await session.execute(
                select(DriveFile.document_id).where(
                    DriveFile.source_id.in_(tree), DriveFile.document_id.is_not(None)
                )
            )
        ).scalars()
    )
    still_used = set(
        (
            await session.execute(
                select(DriveFile.document_id).where(
                    DriveFile.source_id.not_in(tree),
                    DriveFile.document_id.in_(candidates),
                )
            )
        ).scalars()
    )
    removed = 0
    for document_id in candidates - still_used:
        if document_id is None:
            continue
        document = await session.get(Document, document_id)
        if document is not None and document.source == SOURCE_DRIVE:
            await delete_document(session, organization_id, document_id)
            removed += 1
    await session.delete(source)
    with _unless_busy():
        await session.flush()
    return removed


async def list_sources(
    session: AsyncSession, organization_id: uuid.UUID
) -> list[tuple[DriveSource, dict[str, int]]]:
    """Every link with how many of its files are in each state, people's own links first."""
    sources = list(
        (
            await session.execute(
                select(DriveSource)
                .where(DriveSource.organization_id == organization_id)
                .order_by(DriveSource.depth, DriveSource.created_at)
            )
        ).scalars()
    )
    rows = await session.execute(
        select(DriveFile.source_id, DriveFile.state, func.count())
        .where(DriveFile.organization_id == organization_id)
        .group_by(DriveFile.source_id, DriveFile.state)
    )
    counts: dict[uuid.UUID, dict[str, int]] = {}
    for source_id, state, number in rows:
        counts.setdefault(source_id, {})[state] = int(number)
    return [(source, counts.get(source.id, {})) for source in sources]


async def list_files(
    session: AsyncSession, organization_id: uuid.UUID, source_id: uuid.UUID
) -> list[DriveFile]:
    await get_source(session, organization_id, source_id)
    return list(
        (
            await session.execute(
                select(DriveFile)
                .where(DriveFile.source_id == source_id)
                .order_by(DriveFile.state, DriveFile.name)
            )
        ).scalars()
    )


async def _get_file(
    session: AsyncSession, organization_id: uuid.UUID, file_id: uuid.UUID
) -> DriveFile:
    row = await session.get(DriveFile, file_id)
    if row is None or row.organization_id != organization_id:
        raise DriveFileNotFoundError(f"drive file {file_id} not found")
    return row


async def exclude_file(
    session: AsyncSession, organization_id: uuid.UUID, file_id: uuid.UUID
) -> DriveFile:
    """A person takes a file out: its document leaves the library (unless another link still
    leads to it) and the sync leaves the file alone until someone lets it back in."""
    row = await _get_file(session, organization_id, file_id)
    document_id = row.document_id
    row.state = FILE_EXCLUDED
    row.reason = "Taken out of the library by a person."
    row.document_id = None
    row.revision_key = None
    with _unless_busy():
        await session.flush()
    if document_id is not None:
        others = await session.scalar(
            select(func.count())
            .select_from(DriveFile)
            .where(DriveFile.document_id == document_id, DriveFile.id != row.id)
        )
        document = await session.get(Document, document_id)
        if not others and document is not None and document.source == SOURCE_DRIVE:
            await delete_document(session, organization_id, document_id)
    await session.flush()
    return row


async def include_file(
    session: AsyncSession, organization_id: uuid.UUID, file_id: uuid.UUID
) -> DriveFile:
    """Lets an excluded file back in: the next check reads it again."""
    row = await _get_file(session, organization_id, file_id)
    if row.state == FILE_EXCLUDED:
        row.state = FILE_SKIPPED
        row.reason = "Waiting for the next check."
        with _unless_busy():
            await session.flush()
    return row


async def forget_document(
    session: AsyncSession, organization_id: uuid.UUID, document_id: uuid.UUID
) -> None:
    """A person deleted a document that came from Drive on the Documents page: the files that led
    to it are marked excluded, so the next check does not bring it straight back."""
    rows = (
        await session.execute(
            select(DriveFile).where(
                DriveFile.organization_id == organization_id,
                DriveFile.document_id == document_id,
            )
        )
    ).scalars()
    for row in rows:
        row.state = FILE_EXCLUDED
        row.reason = "Deleted from the library by a person."
        row.document_id = None
        row.revision_key = None
    await session.flush()


# --- checking ---------------------------------------------------------------------------------


async def _latest_job(
    session: AsyncSession, organization_id: uuid.UUID, *statuses: str
) -> Job | None:
    stmt = select(Job).where(
        Job.organization_id == organization_id, Job.job_type == JOB_TYPE_SYNC_DRIVE
    )
    if statuses:
        stmt = stmt.where(Job.status.in_(statuses))
    return (
        await session.execute(stmt.order_by(Job.created_at.desc()).limit(1))
    ).scalar_one_or_none()


async def purge_spent_grants(session: AsyncSession) -> int:
    """Deletes a person's Google access left behind: its check has ended, or it has run out."""
    ended = select(Job.id).where(Job.status.in_((STATUS_DONE, STATUS_FAILED)))
    result = await session.execute(
        delete(DriveAccessGrant).where(
            or_(
                DriveAccessGrant.expires_at <= datetime.now(UTC),
                DriveAccessGrant.job_id.in_(ended),
            )
        )
    )
    return int(getattr(result, "rowcount", 0) or 0)


async def start_sync(
    session: AsyncSession,
    organization_id: uuid.UUID,
    source_id: uuid.UUID | None = None,
    *,
    reader: tuple[uuid.UUID, str] | None = None,
) -> Job:
    """Queues a check of every link (or one), unless a check is already waiting or running: then
    that one is returned, so pressing the button twice never doubles the work (and the second
    access given is not kept). A check whose worker has gone is closed and replaced. `reader` is
    who checks and their Google account, with DRIVE_ACCESS=user: the job holds only who it is, and
    the worker reads with that person's kept permission."""
    if source_id is not None:
        await get_source(session, organization_id, source_id)
    await purge_spent_grants(session)
    active = await _latest_job(session, organization_id, STATUS_PENDING, STATUS_RUNNING)
    if active is not None:
        if not (active.status == STATUS_RUNNING and await worker_state(session) == "dead"):
            return active
        active.status = STATUS_FAILED
        active.finished_at = datetime.now(UTC)
        active.error = "This check did not finish, so a new one was started."
        await session.flush()
    payload: dict[str, Any] = {"source_ids": [str(source_id)] if source_id else None}
    if reader is not None:
        payload["reader_user_id"] = str(reader[0])
        payload["read_as"] = reader[1]
    job = await enqueue_job(session, organization_id, JOB_TYPE_SYNC_DRIVE, payload)
    return job


StopOutcome = Literal["none", "withdrawn", "stopping", "closed"]


async def stop_sync(session: AsyncSession, organization_id: uuid.UUID) -> StopOutcome:
    """A person stops the check that is waiting or running.
    - "withdrawn": it had not started; it is removed (a person's Google access goes with it).
    - "stopping": it is running; it ends after the file it is on, keeping everything read so far.
    - "closed": it was marked running but its worker is gone; it is closed.
    - "none": there was nothing to stop."""
    active = await _latest_job(session, organization_id, STATUS_PENDING, STATUS_RUNNING)
    if active is None:
        return "none"
    if active.status == STATUS_PENDING:
        # Only while it is still pending: if the worker claims it right now the delete matches
        # nothing, and it is stopped as a running check instead.
        result = await session.execute(
            delete(Job).where(Job.id == active.id, Job.status == STATUS_PENDING)
        )
        if getattr(result, "rowcount", 0):
            return "withdrawn"
        await session.refresh(active)
    if active.status != STATUS_RUNNING:
        return "none"
    if await worker_state(session) == "dead":
        active.status = STATUS_FAILED
        active.finished_at = datetime.now(UTC)
        active.error = "Stopped by a person. The worker was not running, so it had stalled."
        await session.flush()
        await purge_spent_grants(session)
        return "closed"
    active.payload = {**(active.payload or {}), STOP_REQUESTED: True}
    await session.flush()
    return "stopping"


async def sync_due(session: AsyncSession, organization_id: uuid.UUID, hours: int) -> bool:
    """True when there are links to read, no check is waiting or running, the last finished one is
    older than `hours` (or there has never been one), and no check failed in the last few hours."""
    if hours <= 0:
        return False
    has_links = await session.scalar(
        select(func.count())
        .select_from(DriveSource)
        .where(
            DriveSource.organization_id == organization_id,
            DriveSource.enabled.is_(True),
            DriveSource.kind != KIND_UNSUPPORTED,
        )
    )
    if not has_links:
        return False
    if await _latest_job(session, organization_id, STATUS_PENDING, STATUS_RUNNING) is not None:
        return False
    now = datetime.now(UTC)
    latest = await _latest_job(session, organization_id)
    if latest is not None and latest.status == STATUS_FAILED:
        failed_at = _aware(latest.finished_at or latest.created_at)
        if now - failed_at < FAILED_SYNC_BACKOFF:
            return False
    last = await _latest_job(session, organization_id, STATUS_DONE)
    if last is None or last.finished_at is None:
        return True
    return now - _aware(last.finished_at) >= timedelta(hours=hours)


def _aware(moment: datetime) -> datetime:
    return moment if moment.tzinfo else moment.replace(tzinfo=UTC)


async def queue_sync_if_due(session: AsyncSession, organization_id: uuid.UUID) -> bool:
    """The worker's housekeeping: clears a person's access left behind, and queues the daily check
    (service account only: a person's access is given for one check). Never queues anything while
    Drive is off or not set up."""
    await purge_spent_grants(session)
    settings = get_settings()
    setup = setup_state(settings)
    if not setup.ready or setup.access != ACCESS_SERVICE_ACCOUNT:
        return False
    if not await sync_due(session, organization_id, settings.drive_check_hours):
        return False
    await enqueue_job(session, organization_id, JOB_TYPE_SYNC_DRIVE, {"source_ids": None})
    return True


async def sync_status(session: AsyncSession, organization_id: uuid.UUID) -> dict[str, Any]:
    latest = await _latest_job(session, organization_id)
    last_done = await _latest_job(session, organization_id, STATUS_DONE)
    running = latest is not None and latest.status in (STATUS_PENDING, STATUS_RUNNING)
    return {
        "running": running,
        "stop_requested": bool(
            running and latest is not None and (latest.payload or {}).get(STOP_REQUESTED)
        ),
        "job_id": latest.id if running and latest is not None else None,
        "progress": latest.progress if running and latest is not None else None,
        "last_checked_at": last_done.finished_at if last_done is not None else None,
        "last_result": last_done.result if last_done is not None else None,
        "last_read_as": (last_done.payload or {}).get("read_as") if last_done is not None else None,
        "last_error": latest.error
        if latest is not None and latest.status == STATUS_FAILED
        else None,
    }


async def _take_grant(session: AsyncSession, job: Job) -> DriveClient:
    """The person's access for this check, out of the table at once (committed), so it is held in
    the worker's memory only from here on, whatever happens to the check."""
    grant = (
        await session.execute(select(DriveAccessGrant).where(DriveAccessGrant.job_id == job.id))
    ).scalar_one_or_none()
    if grant is None:
        raise NotConfiguredError(
            "This check has no Google access to read with. Press Check now again."
        )
    token, email, expires_at = grant.access_token, grant.account_email, _aware(grant.expires_at)
    await session.delete(grant)
    await session.commit()
    if expires_at <= datetime.now(UTC):
        raise NotConfiguredError(
            "The Google access for this check ran out before it started. Press Check now again."
        )
    return GoogleDriveClient.for_user(token, email)


async def process_sync_drive_job(
    session: AsyncSession, job: Job, progress: Progress | None = None
) -> dict[str, Any]:
    """The worker's handler. Fails with a plain reason when Drive is off or not set up, or when a
    person's access is missing or has run out."""
    settings = get_settings()
    if not settings.drive_enabled:
        raise NotConfiguredError("Google Drive is switched off on this server.")
    client: DriveClient | None
    reader_id = (job.payload or {}).get("reader_user_id")
    if settings.drive_access == ACCESS_USER and reader_id:
        client = await connection.client_for(session, settings, uuid.UUID(str(reader_id)))
        await session.commit()  # when it was last used, saved before the long read
    elif settings.drive_access == ACCESS_USER:
        client = await _take_grant(session, job)
    else:
        client = make_client(settings)
        if client is None:
            raise NotConfiguredError("No Google account is set up on this server yet.")
    raw_ids = (job.payload or {}).get("source_ids") or None
    source_ids = [uuid.UUID(str(value)) for value in raw_ids] if raw_ids else None

    async def stop_requested() -> bool:
        # A fresh read of the job: the person's request was committed by another connection.
        await session.refresh(job, ["payload"])
        return bool((job.payload or {}).get(STOP_REQUESTED))

    counts = await run_sync(
        session,
        job.organization_id,
        client,
        settings,
        source_ids=source_ids,
        progress=progress,
        should_stop=stop_requested,
    )
    if counts.access_ran_out and reader_id:
        # Google stopped accepting the kept permission part-way: forget it, so the next check asks.
        await connection.forget(session, uuid.UUID(str(reader_id)), cancel=False)
        await session.commit()
    return {**counts_dict(counts), "read_as": client.account_email}
