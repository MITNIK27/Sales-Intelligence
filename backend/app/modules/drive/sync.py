"""The Drive sync: read every enabled link, and put what it leads to into the documents library.

For each link: check the account can open it, list a folder's files (a few levels down), and for
each file compare what Drive says last changed with what was recorded last time. A new file becomes
a document, a changed one a new version of the same document (the old version stays searched until
the new one is ready), an unchanged one is left alone without being downloaded. A sheet's Drive
links become links of their own, one level deep. A file Drive no longer shows is marked removed and
its document kept: a pitch may rest on it, and a person decides.

Everything goes through the same path as an upload (`create_document`, `add_version`), so reading,
passages, cards and the rule that personal data reaches Gemini only are unchanged. Nothing here
calls a model, and nothing is ever written to Drive.

A folder keeps its shape: each file records the subfolder it sits in, and its document the folder
path ("Proposals / BFSI / 2026"), so the library can group it. Every file reached from one link a
person added (and the links found inside its sheets) shares one reading batch, so the worker reads
them one at a time (`documents.batches`). A check that stops early marks the new or changed files
it did not reach as waiting, rather than leaving them looking unchanged.

One bad link or file never stops the run: each file is read inside its own savepoint, and what went
wrong is recorded on it in words a person can act on. Two things stop it early, and what was read so
far is kept either way: a person pressing Stop (`should_stop`), and Google no longer accepting the
access the check reads with (a person's kept permission revoked, or the server's key withdrawn).

It commits as it goes (after each file, and as soon as a link's own row is saved), never holding a
long transaction open: a check can take minutes, and every row it had touched would stay locked, so
pausing or removing a link, or taking a file out, would wait behind it and time out. A link paused
while the check runs is left at once, after the file it is on."""

import logging
import uuid
from collections.abc import Awaitable, Callable
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from typing import Any

from sqlalchemy import select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.documents.batches import drive_batch, join_folder
from app.modules.documents.models import SOURCE_DRIVE, Document
from app.modules.documents.reading import DocumentReadError
from app.modules.documents.service import (
    DuplicateDocumentError,
    add_version,
    create_document,
)
from app.modules.drive.client import (
    AccessExpiredError,
    DriveClient,
    DriveError,
    ExportTooLargeError,
    NotSharedError,
    TooLargeError,
)
from app.modules.drive.files import (
    ACTION_EXPORT,
    ACTION_FOLDER,
    ACTION_SHEET,
    ACTION_SKIP,
    MIME_SLIDES,
    DriveFileInfo,
    ReadPlan,
    plan_for,
    with_extension,
)
from app.modules.drive.links import KIND_UNSUPPORTED, drive_links_in
from app.modules.drive.models import (
    ACCESS_ERROR,
    ACCESS_NOT_SHARED,
    ACCESS_OK,
    FILE_EXCLUDED,
    FILE_FAILED,
    FILE_REMOVED,
    FILE_SKIPPED,
    FILE_SYNCED,
    FILE_WAITING,
    DriveFile,
    DriveSource,
)
from app.modules.drive.sheets import links_in, render_markdown
from app.modules.drive.slides import render_markdown as deck_markdown

logger = logging.getLogger(__name__)

Progress = Callable[..., Awaitable[None]]
# Asked between files: has a person asked for this check to stop?
ShouldStop = Callable[[], Awaitable[bool]]

# A folder holding more than this many entries is listed only this far: a wrong link (a whole
# shared drive) must not turn into an endless listing.
_MAX_LISTED_PER_SOURCE = 2000
_REASON_CHARS = 500


@dataclass
class SyncCounts:
    links: int = 0
    not_shared: int = 0
    new: int = 0
    changed: int = 0
    unchanged: int = 0
    skipped: int = 0
    failed: int = 0
    removed: int = 0
    # Found (new, or changed in Drive) but not read because the check stopped first.
    waiting: int = 0
    links_found: int = 0
    # True when the run stopped at the per-run file limit; the rest waits for the next run.
    stopped_at_limit: bool = False
    # True when Google stopped accepting the access part-way; the rest waits for the next check.
    access_ran_out: bool = False
    # True when a person pressed Stop: what was read is kept, the rest waits for the next check.
    stopped: bool = False
    problems: list[str] = field(default_factory=list)


def _now() -> datetime:
    return datetime.now(UTC)


def _short(text: str) -> str:
    return text[:_REASON_CHARS]


async def _file_row(
    session: AsyncSession, source: DriveSource, info: DriveFileInfo, folder_path: str | None
) -> DriveFile:
    row = (
        await session.execute(
            select(DriveFile).where(DriveFile.source_id == source.id, DriveFile.drive_id == info.id)
        )
    ).scalar_one_or_none()
    if row is None:
        row = DriveFile(
            organization_id=source.organization_id,
            source_id=source.id,
            drive_id=info.id,
            name=info.name[:255],
            mime_type=info.mime_type[:100],
            state=FILE_SKIPPED,
        )
        session.add(row)
    row.name = info.name[:255]
    row.mime_type = info.mime_type[:100]
    row.folder_path = folder_path
    row.last_checked_at = _now()
    return row


# A file found in a folder, and the subfolder path it sits in below the link ("BFSI / 2026"),
# or None at the top.
Listed = tuple[DriveFileInfo, str | None]


def _part(name: str) -> str:
    """A folder's name as one part of a path: a slash inside a name must not split it."""
    return name.replace("/", "-").replace("\\", "-").strip() or "Untitled folder"


async def _list_tree(
    client: DriveClient, folder_id: str, max_depth: int
) -> tuple[list[Listed], bool]:
    """Every file in a folder and its subfolders, `max_depth` levels down, each with the subfolder
    path it sits in, and whether the listing is complete (a cut-off listing must not mark the files
    it did not reach as removed)."""
    found: list[Listed] = []
    complete = True
    paths: dict[str, str | None] = {folder_id: None}
    level = [folder_id]
    for depth in range(max_depth):
        below: list[str] = []
        for folder in level:
            here = paths[folder]
            for info in await client.list_folder(folder):
                if plan_for(info).action == ACTION_FOLDER:
                    if info.id not in paths:
                        paths[info.id] = join_folder(here, _part(info.name))
                        below.append(info.id)
                    continue
                found.append((info, here))
                if len(found) >= _MAX_LISTED_PER_SOURCE:
                    return found, False
        if below and depth == max_depth - 1:
            complete = False  # subfolders deeper than the limit were not read
        level = below
        if not level:
            break
    return found, complete


async def _resolve_shortcut(client: DriveClient, info: DriveFileInfo) -> DriveFileInfo:
    if info.shortcut_target_id:
        return await client.get_file(info.shortcut_target_id)
    return info


@dataclass
class Fetched:
    """What was read from Drive: the name the document reader sees (its extension decides how it
    is read), the bytes, the addresses found in a sheet, and a note for the screen."""

    filename: str
    data: bytes
    links: list[str] = field(default_factory=list)
    note: str | None = None


@dataclass
class Reading:
    """Where a file's document belongs: its folder path for the library ("Proposals / BFSI", the
    folder link's title and the subfolders below it; None for a single file), and the reading batch
    shared by everything reached from the same person's link."""

    folder: str | None
    batch_key: str


_DECK_AS_TEXT = (
    "Over Google's 10 MB export limit, so read as text and speaker notes: pictures are not "
    "included."
)


async def _deck_as_text(client: DriveClient, info: DriveFileInfo, max_bytes: int) -> Fetched:
    """A deck Google will not export: read through the Slides API, slide by slide."""
    _, slides = await client.read_slides(info.id)
    text = deck_markdown(slides)
    if not text:
        raise DocumentReadError("This deck has no text in it, so there is nothing to read.")
    data = text.encode("utf-8")
    if len(data) > max_bytes:
        raise TooLargeError("This deck's text is larger than the limit.")
    return Fetched(with_extension(info.name, ".md"), data, note=_DECK_AS_TEXT)


async def _content(
    client: DriveClient, info: DriveFileInfo, plan: ReadPlan, max_bytes: int
) -> Fetched:
    """The bytes the document reader gets, and the addresses found in a sheet."""
    filename = plan.filename or info.name
    if plan.action == ACTION_SHEET:
        _, tabs = await client.read_sheet(info.id)
        text = render_markdown(tabs)
        if not text:
            raise DocumentReadError("This sheet has nothing in it.")
        data = text.encode("utf-8")
        if len(data) > max_bytes:
            raise TooLargeError("This sheet is larger than the limit.")
        return Fetched(filename, data, links_in(tabs))
    if plan.action == ACTION_EXPORT and plan.export_mime:
        try:
            return Fetched(
                filename, await client.export(info.id, plan.export_mime, max_bytes=max_bytes)
            )
        except ExportTooLargeError:
            if info.mime_type != MIME_SLIDES:
                raise
            return await _deck_as_text(client, info, max_bytes)
    if info.size is not None and info.size > max_bytes:
        raise TooLargeError("This file is larger than the limit.")
    return Fetched(filename, await client.download(info.id, max_bytes=max_bytes))


async def _add_found_links(
    session: AsyncSession, source: DriveSource, urls: list[str], settings: Settings
) -> tuple[list[DriveSource], list[str]]:
    """Drive links in a sheet become links of their own (with the sheet's business unit), once
    each, `drive_follow_depth` levels from a person's own link. Other addresses are returned to be
    kept on the file as not read."""
    readable, other = drive_links_in(urls)
    added: list[DriveSource] = []
    if source.depth >= settings.drive_follow_depth:
        return added, other
    for link in readable:
        exists = await session.scalar(
            select(DriveSource.id).where(
                DriveSource.organization_id == source.organization_id,
                DriveSource.drive_id == link.drive_id,
            )
        )
        if exists is not None:
            continue
        child = DriveSource(
            organization_id=source.organization_id,
            url=_link_url(urls, link.drive_id),
            kind=link.kind,
            drive_id=link.drive_id,
            business_unit=source.business_unit,
            found_via_id=source.id,
            depth=source.depth + 1,
            created_by=source.created_by,
        )
        session.add(child)
        added.append(child)
    await session.flush()
    return added, other


def _link_url(urls: list[str], drive_id: str | None) -> str:
    for url in urls:
        if drive_id and drive_id in url:
            return url[:1000]
    return f"https://drive.google.com/open?id={drive_id}"


async def _store(
    session: AsyncSession,
    source: DriveSource,
    row: DriveFile,
    info: DriveFileInfo,
    filename: str,
    data: bytes,
    reading: "Reading",
) -> str:
    """Puts the bytes in the library: a new document, or a new version of the file's own document.
    Returns "new", "changed" or "unchanged" (the same bytes were already there)."""
    document = await session.get(Document, row.document_id) if row.document_id else None
    try:
        if document is None:
            detail = await create_document(
                session,
                source.organization_id,
                filename=filename,
                data=data,
                name=info.name,
                batch_key=reading.batch_key,
            )
            row.document_id = detail.id
            outcome = "new"
        else:
            await add_version(
                session,
                source.organization_id,
                document.id,
                filename=filename,
                data=data,
                batch_key=reading.batch_key,
            )
            outcome = "changed"
    except DuplicateDocumentError as exc:
        # Drive moved its date but the content is the same (a Google file opened and closed), or
        # the same file is already in the library (uploaded by hand, or reached by another link).
        row.document_id = row.document_id or exc.document_id
        row.reason = None if exc.document_id == row.document_id else _short(str(exc))
        return "unchanged"
    document = await session.get(Document, row.document_id)
    if document is not None:
        document.source = SOURCE_DRIVE
        document.source_url = (info.web_link or source.url)[:1000]
        document.source_modified_at = info.modified_time
        document.business_unit = source.business_unit
        document.folder = reading.folder
        if source.created_by is not None:
            document.uploaded_by = source.created_by
    return outcome


async def _sync_file(
    session: AsyncSession,
    client: DriveClient,
    source: DriveSource,
    info: DriveFileInfo,
    settings: Settings,
    counts: SyncCounts,
    queue: list[DriveSource],
    reading: Reading,
    folder_path: str | None,
) -> bool:
    """One file. Returns True when it was downloaded (it counts against the per-run limit)."""
    row = await _file_row(session, source, info, folder_path)
    if row.state == FILE_EXCLUDED:
        return False
    plan = plan_for(info)
    if plan.action == ACTION_SKIP or not plan.filename:
        row.state, row.reason = FILE_SKIPPED, plan.reason
        counts.skipped += 1
        return False
    if row.state == FILE_SYNCED and row.document_id and row.revision_key == info.version_key:
        counts.unchanged += 1
        return False

    max_bytes = settings.documents_max_upload_mb * 1024 * 1024
    try:
        async with session.begin_nested():
            fetched = await _content(client, info, plan, max_bytes)
            outcome = await _store(
                session, source, row, info, fetched.filename, fetched.data, reading
            )
            if fetched.links:
                added, other = await _add_found_links(session, source, fetched.links, settings)
                queue.extend(added)
                counts.links_found += len(added)
                row.web_links = other or None
    except AccessExpiredError:
        raise
    except TooLargeError as exc:
        row.state = FILE_SKIPPED
        row.reason = (
            _short(str(exc))
            if isinstance(exc, ExportTooLargeError)
            else f"Larger than the {settings.documents_max_upload_mb} MB limit."
        )
        counts.skipped += 1
        return True
    except (DocumentReadError, DriveError) as exc:
        row.state, row.reason = FILE_FAILED, _short(str(exc))
        counts.failed += 1
        return True
    except Exception as exc:  # noqa: BLE001 - one file never stops the run
        logger.warning("drive file %s could not be read", info.id, exc_info=True)
        row.state = FILE_FAILED
        row.reason = _short(f"Could not be read: {type(exc).__name__}")
        counts.failed += 1
        return True

    row.state = FILE_SYNCED
    row.revision_key = info.version_key[:100] or None
    row.modified_time = info.modified_time
    if outcome == "new":
        row.reason = fetched.note
        counts.new += 1
    elif outcome == "changed":
        row.reason = fetched.note
        counts.changed += 1
    else:
        counts.unchanged += 1
    return True


_WHY_WAITING = {
    "limit": "Found in the last check, not read yet: the check reached its limit for one run.",
    "stopped": "Found in the last check, not read yet: the check was stopped.",
    "paused": "Found in the last check, not read yet: the link was paused.",
}


async def _mark_waiting(
    session: AsyncSession,
    source: DriveSource,
    left: list[Listed],
    counts: SyncCounts,
    why: str,
) -> None:
    """The files a check listed but stopped before reading. A new file, or one Drive says changed
    since it was read, is marked waiting so nobody takes it for read; the rest keep their state.
    Nothing is downloaded and no shortcut is followed: the next check reads them."""
    for info, folder_path in left:
        row = await _file_row(session, source, info, folder_path)
        if row.state == FILE_EXCLUDED:
            continue
        plan = plan_for(info)
        if plan.action == ACTION_SKIP or not plan.filename:
            row.state, row.reason = FILE_SKIPPED, plan.reason
            continue
        if row.state == FILE_SYNCED and row.document_id and row.revision_key == info.version_key:
            continue
        row.state, row.reason = FILE_WAITING, _WHY_WAITING[why]
        counts.waiting += 1


async def _mark_missing_removed(
    session: AsyncSession, source: DriveSource, seen: set[str], counts: SyncCounts, why: str
) -> None:
    rows = (
        await session.execute(
            select(DriveFile).where(
                DriveFile.source_id == source.id,
                DriveFile.state.not_in((FILE_REMOVED, FILE_EXCLUDED)),
            )
        )
    ).scalars()
    for row in rows:
        if row.drive_id not in seen:
            row.state, row.reason = FILE_REMOVED, why
            counts.removed += 1


async def _sync_source(
    session: AsyncSession,
    client: DriveClient,
    source: DriveSource,
    settings: Settings,
    counts: SyncCounts,
    queue: list[DriveSource],
    budget: list[int],
    should_stop: ShouldStop | None,
    batch_key: str,
) -> None:
    # Paused since the check began (the list of links was read at the start): leave it alone.
    await session.refresh(source, ["enabled"])
    if not source.enabled:
        return
    source.last_checked_at = _now()
    await session.commit()  # the link's row is not held locked while its files are read
    if source.kind == KIND_UNSUPPORTED or not source.drive_id:
        return
    counts.links += 1
    try:
        info = await _resolve_shortcut(client, await client.get_file(source.drive_id))
    except AccessExpiredError:
        raise
    except NotSharedError as exc:
        source.access_state, source.last_status = ACCESS_NOT_SHARED, _short(str(exc))
        counts.not_shared += 1
        await _mark_missing_removed(
            session, source, set(), counts, "No longer shared with us, or the link has changed."
        )
        return
    except DriveError as exc:
        source.access_state, source.last_status = ACCESS_ERROR, _short(str(exc))
        counts.problems.append(f"{source.url}: {exc}")
        return

    source.access_state = ACCESS_OK
    source.title = info.name[:255]
    await session.commit()
    complete = True
    files: list[Listed]
    if plan_for(info).action == ACTION_FOLDER:
        try:
            files, complete = await _list_tree(client, info.id, settings.drive_max_folder_depth)
        except AccessExpiredError:
            raise
        except DriveError as exc:
            source.access_state, source.last_status = ACCESS_ERROR, _short(str(exc))
            return
        title = _part(info.name)
    else:
        files = [(info, None)]
        title = None

    seen: set[str] = set()
    for index, (file, folder_path) in enumerate(files):
        stopped_why: str | None = None
        if budget[0] <= 0:
            counts.stopped_at_limit = True
            stopped_why = "limit"
        elif should_stop is not None and await should_stop():
            counts.stopped = True
            stopped_why = "stopped"
        else:
            await session.refresh(source, ["enabled"])
            if not source.enabled:  # paused while the check was running
                stopped_why = "paused"
        if stopped_why is not None:
            complete = False
            await _mark_waiting(session, source, files[index:], counts, stopped_why)
            await session.commit()
            break
        try:
            resolved = await _resolve_shortcut(client, file)
        except AccessExpiredError:
            raise
        except DriveError:
            resolved = file  # a shortcut to something we cannot open: skipped with its reason
        seen.add(resolved.id)
        reading = Reading(folder=join_folder(title, folder_path), batch_key=batch_key)
        if await _sync_file(
            session, client, source, resolved, settings, counts, queue, reading, folder_path
        ):
            budget[0] -= 1
        await session.commit()  # this file is saved, and nothing stays locked for the next one
    if complete:
        await _mark_missing_removed(
            session, source, seen, counts, "No longer in this folder, or no longer shared with us."
        )
    source.last_status = _status_line(files, complete)


def _status_line(files: list[Listed], complete: bool) -> str:
    noun = "file" if len(files) == 1 else "files"
    line = f"{len(files)} {noun} found."
    return line if complete else f"{line} Not all of it was read in this run."


async def run_sync(
    session: AsyncSession,
    organization_id: uuid.UUID,
    client: DriveClient,
    settings: Settings,
    *,
    source_ids: list[uuid.UUID] | None = None,
    progress: Progress | None = None,
    should_stop: ShouldStop | None = None,
) -> SyncCounts:
    """Reads the enabled links (or only those named), the people's own links first, then what was
    found inside sheets. Commits as it goes (see the top of this file). `progress` hears
    (done, total, current=<link id>) as each link starts, and (done, total) as it ends."""
    stmt = select(DriveSource).where(
        DriveSource.organization_id == organization_id, DriveSource.enabled.is_(True)
    )
    if source_ids:
        stmt = stmt.where(DriveSource.id.in_(source_ids))
    queue = list(
        (await session.execute(stmt.order_by(DriveSource.depth, DriveSource.created_at))).scalars()
    )
    counts = SyncCounts()
    budget = [max(settings.drive_max_files_per_run, 0)]
    done = 0
    while queue:
        if should_stop is not None and await should_stop():
            counts.stopped = True
            break
        source = queue.pop(0)
        if progress is not None:
            # Which link is being read now, so the panel can say so on its row.
            await progress(done, done + len(queue) + 1, current=str(source.id))
        try:
            await _sync_source(
                session,
                client,
                source,
                settings,
                counts,
                queue,
                budget,
                should_stop,
                drive_batch(await _root_id(session, source)),
            )
        except AccessExpiredError as exc:
            counts.access_ran_out = True
            source.last_status = _short(str(exc))
            await session.commit()
            break
        await session.commit()
        if counts.stopped:
            break
        done += 1
        if progress is not None:
            await progress(done, done + len(queue))
    return counts


async def _root_id(session: AsyncSession, source: DriveSource) -> uuid.UUID:
    """The link a person added that this one was reached from (itself, for a person's own link)."""
    current, steps = source, 0
    while current.found_via_id is not None and steps < 20:
        parent = await session.get(DriveSource, current.found_via_id)
        if parent is None:
            break
        current, steps = parent, steps + 1
    return current.id


def counts_dict(counts: SyncCounts) -> dict[str, Any]:
    return asdict(counts)
