"""What the Monitor tab shows, worked out from the database. Everything here only reads."""

import re
import time
from datetime import UTC, datetime, timedelta
from typing import Any, Literal

from sqlalchemy import func, select, text
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.modules.auth.models import User
from app.modules.jobs.heartbeat import WORKER_STALE_AFTER, read_worker_heartbeat
from app.modules.jobs.models import (
    STATUS_DONE,
    STATUS_FAILED,
    STATUS_PENDING,
    STATUS_RUNNING,
    Job,
)
from app.modules.monitor import logs as log_files
from app.modules.monitor.schemas import (
    AiErrorGroup,
    AiProviderInfo,
    ApiInfo,
    CurrentJob,
    DatabaseInfo,
    ErrorSummary,
    FailedJobGroup,
    JobRow,
    LogCounts,
    QueueInfo,
    WeeklyCheckInfo,
    WorkerInfo,
)
from app.modules.offerings.review import FAILED_SYNC_BACKOFF
from app.modules.usage.models import ApiUsage

# When this API process started (the module is imported as the API starts).
STARTED_AT = datetime.now(UTC)

# Words a job type is shown as, so nobody has to read `auto_pipeline`.
JOB_LABELS = {
    "sync_offerings": "Website check (offerings)",
    "market_discovery": "Market Discovery search",
    "auto_pipeline": "Market Discovery run",
    "scrape_company": "Company scrape",
    "verify_contacts": "Contact verification",
    "ingest_csv": "CSV upload",
    "bulk_qualify": "Bulk qualification",
    "adhoc_qualify": "Quick qualification",
    "bulk_confirm": "Bulk confirm",
    "assess_opportunity": "Opportunity assessment",
    "analyse_opportunity": "Opportunity research",
    "recommend_opportunity": "Recommendation",
    "suggest_areas": "Suggested areas",
    "company_offers": "Offerings for a company",
    "ingest_document": "Document processing",
    "embed_document": "Document indexing",
    "summarise_document": "Document summary",
}

# A pending job older than this, with nothing taking it, is a problem worth saying so about.
WAITING_TOO_LONG = timedelta(minutes=10)
RUNNING_TOO_LONG = timedelta(hours=1)

_NUMBERS = re.compile(r"\d[\d.,:]*")
_REFUSED = ("429", "rate limit", "quota", "resource_exhausted", "skipped", "too many")


def job_label(job_type: str) -> str:
    return JOB_LABELS.get(job_type, job_type.replace("_", " ").capitalize())


def _aware(moment: datetime | None) -> datetime | None:
    if moment is not None and moment.tzinfo is None:
        return moment.replace(tzinfo=UTC)
    return moment


def _seconds(start: datetime | None, end: datetime | None) -> int | None:
    start, end = _aware(start), _aware(end)
    if start is None or end is None:
        return None
    return max(0, int((end - start).total_seconds()))


def api_info(version: str, now: datetime | None = None) -> ApiInfo:
    moment = now or datetime.now(UTC)
    return ApiInfo(
        version=version, started_at=STARTED_AT, uptime_seconds=_seconds(STARTED_AT, moment) or 0
    )


async def database_info(session: AsyncSession) -> DatabaseInfo:
    began = time.perf_counter()
    try:
        await session.execute(text("select 1"))
    except Exception as exc:  # noqa: BLE001 - any failure is the answer
        return DatabaseInfo(status="down", error=type(exc).__name__)
    return DatabaseInfo(status="ok", response_ms=int((time.perf_counter() - began) * 1000))


async def worker_info(session: AsyncSession, now: datetime | None = None) -> WorkerInfo:
    moment = now or datetime.now(UTC)
    row = await read_worker_heartbeat(session)
    if row is None:
        return WorkerInfo(state="unknown")
    seen = _aware(row.last_seen_at)
    state: Literal["alive", "dead"] = (
        "alive" if seen is not None and moment - seen <= WORKER_STALE_AFTER else "dead"
    )
    details: dict[str, Any] = row.details or {}
    listed = details.get("jobs")
    entries = listed if isinstance(listed, list) else [details.get("job")]
    current: list[CurrentJob] = []
    for job in entries:
        if isinstance(job, dict) and job.get("id"):
            since = job.get("since")
            current.append(
                CurrentJob(
                    id=str(job["id"]),
                    job_type=str(job.get("type", "")),
                    label=job_label(str(job.get("type", ""))),
                    since=datetime.fromisoformat(since) if isinstance(since, str) else None,
                )
            )
    alive_jobs = current if state == "alive" else []
    return WorkerInfo(
        state=state,
        last_seen_at=seen,
        started_at=_aware(row.started_at),
        mode=str(details.get("mode")) if details.get("mode") else None,
        current_jobs=alive_jobs,
        current_job=alive_jobs[0] if alive_jobs else None,
    )


async def queue_info(
    session: AsyncSession, worker_state: str, now: datetime | None = None
) -> QueueInfo:
    moment = now or datetime.now(UTC)
    count_rows = (
        await session.execute(
            select(Job.status, func.count())
            .where(Job.status.in_((STATUS_PENDING, STATUS_RUNNING)))
            .group_by(Job.status)
        )
    ).all()
    counts: dict[str, int] = {row[0]: int(row[1]) for row in count_rows}
    oldest = (
        await session.execute(select(func.min(Job.created_at)).where(Job.status == STATUS_PENDING))
    ).scalar_one_or_none()
    running = int(counts.get(STATUS_RUNNING, 0))
    return QueueInfo(
        pending=int(counts.get(STATUS_PENDING, 0)),
        running=running,
        oldest_waiting_seconds=_seconds(oldest, moment),
        # Running with nobody working on it: only known when the worker is known to be gone.
        stalled=running if worker_state == "dead" else 0,
    )


async def weekly_check_info(session: AsyncSession, now: datetime | None = None) -> WeeklyCheckInfo:
    moment = now or datetime.now(UTC)
    interval = timedelta(days=get_settings().offerings_sync_interval_days)

    async def latest(status: str) -> datetime | None:
        return (
            await session.execute(
                select(func.max(Job.finished_at)).where(
                    Job.job_type == "sync_offerings", Job.status == status
                )
            )
        ).scalar_one_or_none()

    done, failed = _aware(await latest(STATUS_DONE)), _aware(await latest(STATUS_FAILED))
    due = done + interval if done is not None else moment
    if failed is not None and failed + FAILED_SYNC_BACKOFF > due:
        due = failed + FAILED_SYNC_BACKOFF
    return WeeklyCheckInfo(last_checked_at=done, next_due_at=due, last_failed_at=failed)


def _reason(error: str | None) -> str:
    """An error with its numbers and times taken out, so the same failure counts as one."""
    return _NUMBERS.sub("N", (error or "no message")[:240]).strip()


def _is_refused(error: str | None) -> bool:
    lowered = (error or "").lower()
    return any(word in lowered for word in _REFUSED)


async def ai_health(
    session: AsyncSession, minutes: int = 60, now: datetime | None = None
) -> list[AiProviderInfo]:
    since = (now or datetime.now(UTC)) - timedelta(minutes=minutes)
    rows = (
        await session.execute(
            select(ApiUsage.provider, ApiUsage.status, ApiUsage.error, ApiUsage.created_at)
            .where(ApiUsage.created_at >= since)
            .order_by(ApiUsage.created_at)
        )
    ).all()
    summary: dict[str, dict[str, Any]] = {}
    for provider, status, error, _created in rows:
        entry = summary.setdefault(
            provider, {"answered": 0, "refused": 0, "failed": 0, "last_error": None}
        )
        if status == "ok":
            entry["answered"] += 1
        elif _is_refused(error):
            entry["refused"] += 1
            entry["last_error"] = _reason(error)
        else:
            entry["failed"] += 1
            entry["last_error"] = _reason(error)
    return [AiProviderInfo(provider=p, **v) for p, v in sorted(summary.items())]


def _progress_text(job: Job) -> str | None:
    if job.status == STATUS_DONE:
        return "Done"  # not the last stage it passed through
    progress = job.progress or {}
    detail = progress.get("detail")
    if isinstance(detail, str) and detail:
        return detail
    done, total = progress.get("done"), progress.get("total")
    if isinstance(done, int) and isinstance(total, int) and total > 0:
        return f"{done} of {total}"
    return None


async def recent_jobs(
    session: AsyncSession, limit: int = 50, status: str | None = None
) -> list[JobRow]:
    stmt = (
        select(Job, User.display_name)
        .outerjoin(User, User.id == Job.created_by)
        .order_by(Job.created_at.desc())
        .limit(max(1, min(limit, 200)))
    )
    if status:
        stmt = stmt.where(Job.status == status)
    out: list[JobRow] = []
    for job, name in (await session.execute(stmt)).all():
        out.append(
            JobRow(
                id=str(job.id),
                job_type=job.job_type,
                label=job_label(job.job_type),
                status=job.status,
                created_at=_aware(job.created_at) or datetime.now(UTC),
                started_at=_aware(job.started_at),
                finished_at=_aware(job.finished_at),
                waited_seconds=_seconds(job.created_at, job.started_at),
                took_seconds=_seconds(job.started_at, job.finished_at),
                progress_text=_progress_text(job),
                error=(job.error or None) if job.status != STATUS_DONE else None,
                started_by=name,
            )
        )
    return out


async def error_summary(
    session: AsyncSession, directory: str, days: int = 7, now: datetime | None = None
) -> ErrorSummary:
    since = (now or datetime.now(UTC)) - timedelta(days=days)
    failed_jobs = (
        await session.execute(
            select(Job.job_type, Job.error, Job.finished_at, Job.created_at).where(
                Job.status == STATUS_FAILED, Job.created_at >= since
            )
        )
    ).all()
    groups: dict[tuple[str, str], list[datetime]] = {}
    for job_type, error, finished, created in failed_jobs:
        key = (job_type, _reason(error))
        when = _aware(finished or created)
        groups.setdefault(key, []).append(when if when is not None else since)
    job_groups = [
        FailedJobGroup(
            job_type=jt, label=job_label(jt), message=msg, count=len(times), last_at=max(times)
        )
        for (jt, msg), times in groups.items()
    ]
    job_groups.sort(key=lambda g: (-g.count, g.job_type))

    ai_rows = (
        await session.execute(
            select(ApiUsage.provider, ApiUsage.error, ApiUsage.created_at).where(
                ApiUsage.status == "error", ApiUsage.created_at >= since
            )
        )
    ).all()
    ai_groups: dict[tuple[str, str], list[datetime]] = {}
    for provider, error, created in ai_rows:
        ai_groups.setdefault((provider, _reason(error)), []).append(_aware(created))  # type: ignore[arg-type]
    ai = [
        AiErrorGroup(provider=p, reason=r, count=len(times), last_at=max(times))
        for (p, r), times in ai_groups.items()
    ]
    ai.sort(key=lambda g: (-g.count, g.provider))

    counts: list[LogCounts] = []
    for source in log_files.LOG_FILES:
        path = log_files.log_path(directory, source)
        assert path is not None
        tail = log_files.read_tail(path)
        counts.append(
            LogCounts(
                source=source,
                exists=tail.exists,
                errors=sum(1 for line in tail.lines if line.level in ("ERROR", "CRITICAL")),
                warnings=sum(1 for line in tail.lines if line.level == "WARNING"),
            )
        )
    return ErrorSummary(days=days, jobs=job_groups[:25], ai=ai[:25], logs=counts)
