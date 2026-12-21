import argparse
import asyncio
import logging
import os
import sys
import time
import uuid
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import UTC, datetime
from pathlib import Path

from sqlalchemy import text
from sqlalchemy.ext.asyncio import AsyncConnection

from app.core.config import get_settings
from app.core.logging import configure_logging
from app.core.tenancy import DEFAULT_ORGANIZATION_ID
from app.db import models as _models  # noqa: F401 - registers all models with SQLAlchemy
from app.db import session as db_session
from app.db.session import SessionLocal, use_role
from app.modules.documents.cards import (
    JOB_TYPE_SUMMARISE_DOCUMENT,
    process_summarise_document_job,
    queue_missing_summaries,
)
from app.modules.documents.embedding import (
    JOB_TYPE_EMBED_DOCUMENT,
    process_embed_document_job,
    queue_missing_embeddings,
)
from app.modules.documents.ingest import process_ingest_document_job
from app.modules.documents.service import JOB_TYPE_INGEST_DOCUMENT, purge_stale_uploads
from app.modules.drive.service import (
    JOB_TYPE_SYNC_DRIVE,
    process_sync_drive_job,
    queue_sync_if_due,
)
from app.modules.enrichment.service import JOB_TYPE_SCRAPE_COMPANY, process_scrape_company_job
from app.modules.ingestion.market_discovery import (
    JOB_TYPE_MARKET_DISCOVERY,
    process_market_discovery_job,
)
from app.modules.ingestion.service import JOB_TYPE_INGEST_CSV, process_csv_ingestion_job
from app.modules.jobs.errors import error_for_log, friendly_error
from app.modules.jobs.heartbeat import write_heartbeat
from app.modules.jobs.lanes import conflict_keys, is_long
from app.modules.jobs.models import Job
from app.modules.jobs.service import (
    claim_next_job,
    mark_job_done,
    mark_job_failed,
    recover_orphaned_jobs,
    report_job_progress,
    requeue_stale_jobs,
)
from app.modules.offerings.review import enqueue_sync_if_due
from app.modules.offerings.service import JOB_TYPE_SYNC_OFFERINGS, process_sync_offerings_job
from app.modules.opportunity.jobs import (
    JOB_TYPE_ANALYSE_OPPORTUNITY,
    JOB_TYPE_ASSESS_OPPORTUNITY,
    JOB_TYPE_COMPANY_OFFERS,
    JOB_TYPE_RECOMMEND_OPPORTUNITY,
    JOB_TYPE_SUGGEST_AREAS,
    process_analyse_opportunity_job,
    process_assess_opportunity_job,
    process_company_offers_job,
    process_recommend_opportunity_job,
    process_suggest_areas_job,
)
from app.modules.orchestrator.service import (
    JOB_TYPE_AUTO_PIPELINE,
    JOB_TYPE_BULK_CONFIRM,
    run_auto_pipeline_job,
    run_bulk_confirm_job,
)
from app.modules.qualification.service import (
    JOB_TYPE_ADHOC_QUALIFY,
    JOB_TYPE_BULK_QUALIFY,
    run_adhoc_qualification_job,
    run_bulk_qualification_job,
)
from app.modules.seed.loader import apply_seed_packs
from app.modules.usage.context import usage_scope
from app.modules.verification.service import (
    JOB_TYPE_VERIFY_CONTACTS,
    process_verify_contacts_job,
)
from app.modules.writing.learning import (
    JOB_TYPE_LEARN_WRITING_STYLE,
    process_learn_writing_style_job,
    queue_due_learning,
)

logger = logging.getLogger(__name__)

# How often an idle worker looks at whether the weekly offerings check is due. The check itself
# is cheap (two small queries); the sync it may queue runs through the normal job path.
_SCHEDULE_CHECK_SECONDS = 3600.0

# job_type -> handler(session, job) -> result dict. Registered here rather than looked up
# dynamically so it's obvious, at a glance, what job types this worker knows how to run.
_HANDLERS = {
    JOB_TYPE_INGEST_CSV: process_csv_ingestion_job,
    JOB_TYPE_SCRAPE_COMPANY: process_scrape_company_job,
    JOB_TYPE_MARKET_DISCOVERY: process_market_discovery_job,
    JOB_TYPE_VERIFY_CONTACTS: process_verify_contacts_job,
    JOB_TYPE_BULK_QUALIFY: run_bulk_qualification_job,
    JOB_TYPE_ADHOC_QUALIFY: run_adhoc_qualification_job,
    JOB_TYPE_AUTO_PIPELINE: run_auto_pipeline_job,
    JOB_TYPE_BULK_CONFIRM: run_bulk_confirm_job,
    JOB_TYPE_SYNC_OFFERINGS: process_sync_offerings_job,
    JOB_TYPE_ASSESS_OPPORTUNITY: process_assess_opportunity_job,
    JOB_TYPE_ANALYSE_OPPORTUNITY: process_analyse_opportunity_job,
    JOB_TYPE_RECOMMEND_OPPORTUNITY: process_recommend_opportunity_job,
    JOB_TYPE_SUGGEST_AREAS: process_suggest_areas_job,
    JOB_TYPE_COMPANY_OFFERS: process_company_offers_job,
    JOB_TYPE_INGEST_DOCUMENT: process_ingest_document_job,
    JOB_TYPE_EMBED_DOCUMENT: process_embed_document_job,
    JOB_TYPE_SUMMARISE_DOCUMENT: process_summarise_document_job,
    JOB_TYPE_LEARN_WRITING_STYLE: process_learn_writing_style_job,
    JOB_TYPE_SYNC_DRIVE: process_sync_drive_job,
}


def _as_uuid(value: object) -> uuid.UUID | None:
    try:
        return uuid.UUID(str(value)) if value else None
    except ValueError:
        return None


async def _process_one_job(job: Job) -> None:
    async def progress_callback(done: int, total: int, **extra: object) -> None:
        await report_job_progress(job.id, {"done": done, "total": total, **extra})

    logger.info("job started: %s (%s)", job.id, job.job_type)
    async with SessionLocal() as session:
        handler = _HANDLERS.get(job.job_type)
        try:
            if handler is None:
                raise ValueError(f"no handler registered for job_type={job.job_type!r}")
            job_in_session = await session.get_one(Job, job.id)
            with usage_scope(
                organization_id=job.organization_id,
                job_id=job.id,
                task=job.job_type,
                run_id=_as_uuid((job.payload or {}).get("ingestion_run_id")),
                user_id=job.created_by,
            ):
                result = await handler(session, job_in_session, progress_callback)
            await mark_job_done(session, job_in_session, result)
            logger.info("job done: %s (%s)", job.id, job.job_type)
        except Exception as exc:  # noqa: BLE001 - isolate worker loop from any handler failure
            logger.warning("job failed: %s (%s) — %s", job.id, job.job_type, error_for_log(exc))
            logger.debug("job %s traceback", job.id, exc_info=True)
            await session.rollback()
            job_in_session = await session.get_one(Job, job.id)
            await mark_job_failed(session, job_in_session, friendly_error(exc))
        await session.commit()


async def _queue_scheduled_jobs() -> None:
    """Jobs that run on a timer rather than on a click. Never allowed to stop the worker."""
    try:
        async with SessionLocal() as session:
            interval = get_settings().offerings_sync_interval_days
            if await enqueue_sync_if_due(session, DEFAULT_ORGANIZATION_ID, interval):
                logger.info("weekly offerings check is due: sync queued")
            await session.commit()
    except Exception:  # noqa: BLE001 - a scheduling hiccup must not take the worker down
        logger.warning("could not check whether the offerings sync is due", exc_info=True)
    try:
        async with SessionLocal() as session:
            removed = await purge_stale_uploads(
                session, get_settings().documents_staging_retention_hours
            )
            await session.commit()
            if removed:
                logger.info("removed %d old staged document upload(s)", removed)
    except Exception:  # noqa: BLE001 - cleanup must not take the worker down either
        logger.warning("could not clear old staged document uploads", exc_info=True)
    try:
        async with SessionLocal() as session:
            queued = await queue_missing_embeddings(session)
            await session.commit()
            if queued:
                logger.info("queued meaning-search indexing for %d document(s)", queued)
    except Exception:  # noqa: BLE001 - indexing is a catch-up, never a reason to stop the worker
        logger.warning("could not queue meaning-search indexing", exc_info=True)
    try:
        async with SessionLocal() as session:
            queued = await queue_missing_summaries(session)
            await session.commit()
            if queued:
                logger.info("queued summaries and knowledge cards for %d document(s)", queued)
    except Exception:  # noqa: BLE001 - a catch-up, never a reason to stop the worker
        logger.warning("could not queue document summaries", exc_info=True)
    try:
        async with SessionLocal() as session:
            queued = await queue_due_learning(session)
            await session.commit()
            if queued:
                logger.info("queued learning from edits for %d person(s)", queued)
    except Exception:  # noqa: BLE001 - a person's weekly learning is never a reason to stop
        logger.warning("could not queue learning from edits", exc_info=True)
    try:
        async with SessionLocal() as session:
            if await queue_sync_if_due(session, DEFAULT_ORGANIZATION_ID):
                logger.info("the daily Google Drive check is due: queued")
            await session.commit()
    except Exception:  # noqa: BLE001 - reading Drive is never a reason to stop the worker
        logger.warning("could not check whether the Google Drive check is due", exc_info=True)


# One worker only (docs/architecture.md): the database enforces it. Any fixed number will do, as
# long as nothing else in this database uses the same one.
WORKER_LOCK_KEY = 7_340_118_262
HEARTBEAT_EVERY_SECONDS = 15.0
# The scheduled mode (`--budget-seconds`): a new process every minute, so it polls faster and the
# once-an-hour checks are rate limited by a timestamp file instead of by one process's clock.
SCHEDULED_POLL_SECONDS = 5.0
SCHEDULED_HOUSEKEEPING_SECONDS = 900.0
_HOUSEKEEPING_STAMP = "worker-housekeeping.stamp"
# A scheduled worker stops taking new jobs after this long, finishes what it is running and ends,
# so a fresh process takes over (the scheduler's own time limit is longer).
SCHEDULED_MAX_LIFETIME_SECONDS = 7200.0


class WorkerLock:
    """The single-worker rule, held by the database: a session-level advisory lock on a connection
    this process keeps open. It is released the moment the process dies, however it dies, so a
    crashed or frozen worker can never block the next one."""

    def __init__(self) -> None:
        self._connection: AsyncConnection | None = None

    async def acquire(self) -> bool:
        # AUTOCOMMIT: no transaction stays open on this connection for the life of the process.
        connection = await db_session.engine.connect()
        connection = await connection.execution_options(isolation_level="AUTOCOMMIT")
        row = await connection.execute(
            text("select pg_try_advisory_lock(:key)"), {"key": WORKER_LOCK_KEY}
        )
        if not row.scalar():
            await connection.close()
            return False
        self._connection = connection
        return True

    async def still_held(self) -> bool:
        """False when the connection has gone (the lock went with it)."""
        if self._connection is None:
            return False
        try:
            await self._connection.execute(text("select 1"))
        except Exception:  # noqa: BLE001 - any failure means the lock cannot be relied on
            return False
        return True

    async def release(self) -> None:
        if self._connection is None:
            return
        try:
            await self._connection.execute(
                text("select pg_advisory_unlock(:key)"), {"key": WORKER_LOCK_KEY}
            )
        except Exception:  # noqa: BLE001 - closing the connection releases it anyway
            pass
        finally:
            await self._connection.close()
            self._connection = None


@dataclass
class _Running:
    """A job this worker is running right now."""

    job_id: uuid.UUID
    job_type: str
    keys: frozenset[str]
    long: bool
    since: datetime


class _Pulse:
    """What the worker reports about itself while it runs."""

    def __init__(self, mode: str) -> None:
        self.mode = mode
        self.started_at = datetime.now(UTC)
        self.jobs: list[dict[str, str]] = []

    @property
    def job(self) -> dict[str, str] | None:
        """The first job, kept for readers that know only one job at a time."""
        return self.jobs[0] if self.jobs else None

    def details(self) -> dict[str, object]:
        return {"mode": self.mode, "job": self.job, "jobs": self.jobs}

    def set_running(self, running: Iterable[_Running]) -> None:
        self.jobs = [
            {"id": str(r.job_id), "type": r.job_type, "since": r.since.isoformat()}
            for r in sorted(running, key=lambda r: r.since)
        ]

    async def beat(self) -> None:
        await write_heartbeat(self.started_at, self.details(), os.getpid())


async def _keep_pulse(pulse: _Pulse, lock: WorkerLock) -> None:
    """Runs next to the job loop, so a long job cannot silence the heartbeat. If the lock
    connection is lost another worker could start: this one stops at once, and its job is picked
    up again by the next worker's recovery."""
    while True:
        await asyncio.sleep(HEARTBEAT_EVERY_SECONDS)
        if not await lock.still_held():
            logger.error("lost the database connection holding the worker lock; exiting")
            os._exit(3)
        await pulse.beat()


def _housekeeping_due(directory: str, every_seconds: float) -> bool:
    """For the scheduled mode: true at most once per `every_seconds`, remembered in a file so it
    holds across the new process started each minute. Any file trouble means "yes, run it": the
    checks are a few small queries."""
    stamp = Path(directory) / _HOUSEKEEPING_STAMP
    try:
        if stamp.exists() and time.time() - stamp.stat().st_mtime < every_seconds:
            return False
        stamp.parent.mkdir(parents=True, exist_ok=True)
        stamp.touch()
    except OSError:
        return True
    return True


async def _load_starter_data() -> None:
    """Loads starter data a new system has not had yet (role categories). Never a reason to stop:
    the application works without it, the data is simply added in the app."""
    try:
        async with SessionLocal() as session:
            applied = await apply_seed_packs(session)
        if applied:
            logger.info("loaded starter data: %s", applied)
    except Exception:  # noqa: BLE001 - starter data must never stop the worker
        logger.warning("could not load the starter data", exc_info=True)


async def _run_job(job: Job) -> None:
    """One job, start to finish, as its own task. `_process_one_job` already turns a failing handler
    into a failed job; this catches anything beyond that (a database hiccup while recording the
    failure) so one job can never take the worker down. A job left `running` that way is put back by
    the next worker's recovery."""
    try:
        await _process_one_job(job)
    except asyncio.CancelledError:
        raise
    except Exception:  # noqa: BLE001 - isolate every job from the worker and from the others
        logger.exception("job %s (%s) ended with an unexpected error", job.id, job.job_type)


async def run_worker(
    poll_interval_seconds: float = 10.0, budget_seconds: float | None = None
) -> int:
    """Runs jobs until stopped, several at once: a few slots, of which only some may be long jobs,
    so a long job never holds up the next quick one (see `jobs/lanes.py`).

    With `budget_seconds` (the scheduled mode) the worker stops once that long has passed and it is
    idle, so a scheduler can start the next run a minute later: a hung process is replaced, and a
    frozen window cannot exist. It keeps taking jobs while any is still running (a long job must not
    make the quick ones behind it wait for the next run), and after `SCHEDULED_MAX_LIFETIME_SECONDS`
    stops taking new ones, finishes what is running and ends, so a fresh process takes over.
    Returns 0 normally, and also when another worker already holds the lock."""
    scheduled = budget_seconds is not None
    mode = "scheduled" if scheduled else "loop"
    if scheduled:
        poll_interval_seconds = SCHEDULED_POLL_SECONDS
    settings = get_settings()
    max_jobs = max(1, settings.worker_max_concurrent_jobs)
    max_long = max(1, min(settings.worker_max_long_jobs, max_jobs))
    lock = WorkerLock()
    if not await lock.acquire():
        logger.warning("another worker is already running; this one is exiting")
        return 0

    logger.info(
        "job worker starting (%s), up to %d jobs at once (%d long), poll_interval=%.1fs",
        mode,
        max_jobs,
        max_long,
        poll_interval_seconds,
    )
    pulse = _Pulse(mode)
    pulse_task = asyncio.create_task(_keep_pulse(pulse, lock))
    running: dict[asyncio.Task[None], _Running] = {}
    try:
        await pulse.beat()
        async with SessionLocal() as session:
            recovered = await recover_orphaned_jobs(session)
            await session.commit()
        if recovered:
            logger.warning(
                "put %d unfinished job(s) from an earlier worker back in the queue", recovered
            )
        await _load_starter_data()

        began = time.monotonic()
        deadline = began + budget_seconds if budget_seconds is not None else None
        lifetime_end = began + SCHEDULED_MAX_LIFETIME_SECONDS if scheduled else None
        next_schedule_check = 0.0
        while True:
            now = time.monotonic()
            for task in [t for t in running if t.done()]:
                finished = running.pop(task)
                logger.debug("job %s (%s) finished", finished.job_id, finished.job_type)
            claiming = lifetime_end is None or now < lifetime_end
            past_budget = deadline is not None and now >= deadline

            claimed = False
            if claiming:
                if scheduled:
                    due = _housekeeping_due(settings.log_dir, SCHEDULED_HOUSEKEEPING_SECONDS)
                else:
                    due = now >= next_schedule_check
                    if due:
                        next_schedule_check = now + _SCHEDULE_CHECK_SECONDS
                if due:
                    await _queue_scheduled_jobs()
                async with SessionLocal() as session:
                    requeued = await requeue_stale_jobs(
                        session, {r.job_id for r in running.values()}
                    )
                    await session.commit()
                    if requeued:
                        logger.warning("requeued %d stale job(s)", requeued)
                    while len(running) < max_jobs:
                        long_running = sum(1 for r in running.values() if r.long)
                        busy = frozenset(k for r in running.values() for k in r.keys)
                        job = await claim_next_job(
                            session, allow_long=long_running < max_long, busy_keys=busy
                        )
                        await session.commit()
                        if job is None:
                            break
                        info = _Running(
                            job_id=job.id,
                            job_type=job.job_type,
                            keys=conflict_keys(job.payload),
                            long=is_long(job.job_type),
                            since=datetime.now(UTC),
                        )
                        # Report before the job starts: it and the heartbeat both use the database.
                        pulse.set_running([*running.values(), info])
                        await pulse.beat()
                        running[asyncio.create_task(_run_job(job))] = info
                        claimed = True
            pulse.set_running(running.values())
            # Only now, after looking for work: past its budget (or its lifetime) an idle worker
            # ends, but never while a job is waiting only for a free slot.
            if not running and (past_budget or not claiming):
                await pulse.beat()
                break
            if claimed or not running:
                await pulse.beat()

            if running:
                await asyncio.wait(
                    set(running), timeout=poll_interval_seconds, return_when=asyncio.FIRST_COMPLETED
                )
            else:
                await asyncio.sleep(poll_interval_seconds)
    finally:
        pulse_task.cancel()
        for task in running:
            task.cancel()
        if running:
            await asyncio.gather(*running, return_exceptions=True)
        pulse.set_running([])
        await lock.release()
    return 0


def _parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="The Sales Intelligence background worker.")
    parser.add_argument(
        "--budget-seconds",
        type=float,
        default=None,
        help="scheduled mode: stop taking new jobs after this many seconds and exit (for a "
        "scheduler that starts the worker every minute). Without it the worker runs until stopped.",
    )
    return parser.parse_args(argv)


if __name__ == "__main__":
    args = _parse_args(sys.argv[1:])
    configure_logging("worker")
    use_role("worker")  # worker timeouts and name in pg_stat_activity, before the first query
    sys.exit(asyncio.run(run_worker(budget_seconds=args.budget_seconds)))
