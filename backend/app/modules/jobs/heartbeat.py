"""Is the background worker alive? The worker records a pulse (`service_heartbeats`); everything
else reads it. A missing table or row means "unknown", never "dead": an older worker that does not
write a pulse, or a database that has not been migrated yet, must not look like an outage."""

import logging
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import select
from sqlalchemy.dialects.postgresql import insert as pg_insert
from sqlalchemy.exc import DBAPIError, ProgrammingError
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal
from app.modules.jobs.models import ServiceHeartbeat

logger = logging.getLogger(__name__)

WORKER_NAME = "worker"
# A pulse older than this means the worker is not running. A scheduled worker is a new process every
# minute, so a healthy gap is a few seconds; three minutes is a clear outage.
WORKER_STALE_AFTER = timedelta(minutes=3)

WorkerState = Literal["alive", "dead", "unknown"]

_unavailable_logged = False


async def write_heartbeat(started_at: datetime, details: dict[str, Any], pid: int | None) -> bool:
    """Records that the worker is alive right now. Returns False (and says why once) when it
    could not, so a missing table never stops the worker."""
    global _unavailable_logged
    now = datetime.now(UTC)
    values = {
        "name": WORKER_NAME,
        "last_seen_at": now,
        "started_at": started_at,
        "pid": pid,
        "details": details,
    }
    stmt = pg_insert(ServiceHeartbeat).values(**values)
    stmt = stmt.on_conflict_do_update(
        index_elements=[ServiceHeartbeat.name],
        set_={k: v for k, v in values.items() if k != "name"},
    )
    try:
        async with SessionLocal() as session:
            await session.execute(stmt)
            await session.commit()
    except (ProgrammingError, DBAPIError) as exc:
        if not _unavailable_logged:
            logger.warning(
                "could not record the worker's heartbeat (is the database migrated?): %s", exc
            )
            _unavailable_logged = True
        return False
    return True


async def read_worker_heartbeat(session: AsyncSession) -> ServiceHeartbeat | None:
    """The worker's row, or None when there is none or the table does not exist yet. Runs in a
    savepoint, so a missing table does not spoil the caller's transaction."""
    try:
        async with session.begin_nested():
            return (
                await session.execute(
                    select(ServiceHeartbeat).where(ServiceHeartbeat.name == WORKER_NAME)
                )
            ).scalar_one_or_none()
    except (ProgrammingError, DBAPIError):
        return None


async def worker_state(session: AsyncSession, now: datetime | None = None) -> WorkerState:
    row = await read_worker_heartbeat(session)
    if row is None:
        return "unknown"
    seen = row.last_seen_at
    if seen.tzinfo is None:
        seen = seen.replace(tzinfo=UTC)
    age = (now or datetime.now(UTC)) - seen
    return "alive" if age <= WORKER_STALE_AFTER else "dead"
