import uuid
from datetime import UTC, datetime, timedelta
from typing import Any, cast

from sqlalchemy import CursorResult, or_, select, update
from sqlalchemy.ext.asyncio import AsyncSession

from app.db.session import SessionLocal
from app.modules.jobs.lanes import KEY_FIELDS, LONG_JOB_TYPES, busy_values, conflict_keys, is_long
from app.modules.jobs.models import STATUS_DONE, STATUS_FAILED, STATUS_PENDING, STATUS_RUNNING, Job
from app.modules.usage.context import current_user_id

# A `running` job whose worker died (crash, kill, power loss) would otherwise sit stuck forever
# with nothing to notice or retry it. This is a coarse threshold, not a true heartbeat — a
# legitimately slow job running longer than this gets wrongly requeued. Acceptable for now given
# expected job durations; revisit if Phase 2 jobs routinely run this long.
STALE_JOB_THRESHOLD = timedelta(minutes=60)
_REQUEUED_NOTE = "[requeued: exceeded stale-running threshold, worker may have died]"


async def enqueue_job(
    session: AsyncSession, organization_id: uuid.UUID, job_type: str, payload: dict[str, Any]
) -> Job:
    job = Job(
        organization_id=organization_id,
        job_type=job_type,
        payload=payload,
        ingestion_run_id=_run_id(payload),
        created_by=current_user_id(),  # who asked; the worker runs the job as them
    )
    session.add(job)
    await session.flush()
    return job


def _run_id(payload: dict[str, Any]) -> uuid.UUID | None:
    try:
        value = payload.get("ingestion_run_id")
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


async def find_job_for_run(
    session: AsyncSession, organization_id: uuid.UUID, job_type: str, run_id: uuid.UUID
) -> Job | None:
    """The newest job of `job_type` working on `run_id` (an indexed column, filled from the payload
    when the job is queued)."""
    stmt = (
        select(Job)
        .where(
            Job.organization_id == organization_id,
            Job.job_type == job_type,
            Job.ingestion_run_id == run_id,
        )
        .order_by(Job.created_at.desc())
        .limit(1)
    )
    return (await session.execute(stmt)).scalar_one_or_none()


async def claim_next_pending_job(session: AsyncSession) -> Job | None:
    """Locks and claims the oldest pending job, if any. Caller is responsible for
    committing/closing the session to release the row lock."""
    stmt = (
        select(Job)
        .where(Job.status == STATUS_PENDING)
        .order_by(Job.created_at)
        .limit(1)
        .with_for_update(skip_locked=True)
    )
    result = await session.execute(stmt)
    job = result.scalar_one_or_none()
    if job is None:
        return None
    job.status = STATUS_RUNNING
    job.started_at = datetime.now(UTC)
    await session.flush()
    return job


async def claim_next_job(
    session: AsyncSession,
    allow_long: bool = True,
    busy_keys: frozenset[str] | set[str] = frozenset(),
    candidates: int = 60,
) -> Job | None:
    """Claims the oldest pending job that may start now, for a worker that runs several at once.

    A long job is skipped while no long slot is free (`allow_long` False), and a job about the same
    company or run as one already running (`busy_keys`) waits for it. Nothing is skipped for good:
    a skipped job stays pending and is taken as soon as it may run. Only one worker exists (the
    database lock), so no other process is claiming; the update still checks the job is pending.

    Jobs that may not start now are left out in the query itself, not only after it: a folder of
    hundreds of files waiting for their turn must not fill the `candidates` window and hide a
    quick job queued after them."""
    stmt = select(Job).where(Job.status == STATUS_PENDING)
    if not allow_long:
        stmt = stmt.where(Job.job_type.not_in(LONG_JOB_TYPES))
    for field, label in KEY_FIELDS:
        values = busy_values(busy_keys, label)
        if values:
            value = Job.payload[field].as_string()
            stmt = stmt.where(or_(value.is_(None), value.not_in(values)))
    pending = (
        (await session.execute(stmt.order_by(Job.created_at).limit(candidates))).scalars().all()
    )
    for job in pending:
        if not allow_long and is_long(job.job_type):
            continue
        if busy_keys and conflict_keys(job.payload) & set(busy_keys):
            continue
        claimed = cast(
            "CursorResult[Any]",
            await session.execute(
                update(Job)
                .where(Job.id == job.id, Job.status == STATUS_PENDING)
                .values(status=STATUS_RUNNING, started_at=datetime.now(UTC))
            ),
        )
        if claimed.rowcount:
            await session.refresh(job)
            return job
    return None


async def mark_job_done(session: AsyncSession, job: Job, result: dict[str, Any]) -> None:
    job.status = STATUS_DONE
    job.result = result
    job.finished_at = datetime.now(UTC)
    await session.flush()


async def mark_job_failed(session: AsyncSession, job: Job, error: str) -> None:
    job.status = STATUS_FAILED
    job.error = error
    job.finished_at = datetime.now(UTC)
    await session.flush()


async def get_job(session: AsyncSession, job_id: uuid.UUID) -> Job | None:
    return await session.get(Job, job_id)


async def report_job_progress(job_id: uuid.UUID, progress: dict[str, Any]) -> None:
    """Commits immediately in its own session, independent of the caller's still-open work
    transaction — so GET /jobs/{id} can observe progress while a job is still running, rather
    than only after the whole job's transaction eventually commits."""
    async with SessionLocal() as session:
        await session.execute(update(Job).where(Job.id == job_id).values(progress=progress))
        await session.commit()


def _requeue_or_fail(job: Job, reason: str) -> bool:
    """Puts a job whose worker is gone back in the queue, once. A job that is found stuck a second
    time is failed instead, so one that keeps dying (and spending model calls each time) is not
    rerun forever (G8). Returns True when it was requeued."""
    if job.error and _REQUEUED_NOTE in job.error:
        job.status = STATUS_FAILED
        job.finished_at = datetime.now(UTC)
        job.error = (
            "Stopped: this job stalled twice without finishing, so it was not restarted "
            "again. Start it again when the cause is fixed."
        )
        return False
    job.status = STATUS_PENDING
    job.started_at = None
    note = f"{_REQUEUED_NOTE} {reason}".strip() if reason else _REQUEUED_NOTE
    job.error = f"{job.error} {note}" if job.error else note
    return True


async def requeue_stale_jobs(
    session: AsyncSession, running_here: frozenset[uuid.UUID] | set[uuid.UUID] = frozenset()
) -> int:
    """Backstop: recovers jobs stuck `running` for longer than any job should take. A job this very
    worker is running (`running_here`) is never stale, however long it takes. Returns how many went
    back to the queue."""
    threshold = datetime.now(UTC) - STALE_JOB_THRESHOLD
    stmt = select(Job).where(Job.status == STATUS_RUNNING, Job.started_at < threshold)
    if running_here:
        stmt = stmt.where(Job.id.not_in(running_here))
    stale_jobs = (await session.execute(stmt)).scalars().all()
    requeued = sum(1 for job in stale_jobs if _requeue_or_fail(job, ""))
    await session.flush()
    return requeued


async def recover_orphaned_jobs(session: AsyncSession) -> int:
    """For a worker that has just started and holds the single-worker lock: nothing else is
    running, so every job still marked `running` belongs to a worker that died (a crash, a frozen
    window, a restart). Each goes back to the queue at once instead of waiting out the hour;
    one that was already recovered once is failed. Returns how many went back to the queue."""
    stmt = select(Job).where(Job.status == STATUS_RUNNING)
    orphans = (await session.execute(stmt)).scalars().all()
    requeued = sum(1 for job in orphans if _requeue_or_fail(job, "(found when the worker started)"))
    await session.flush()
    return requeued
