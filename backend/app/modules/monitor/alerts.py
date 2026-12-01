"""The conditions an administrator is told about, worked out the same way for the banner in the app
(live, on request) and for the email check that runs on its own."""

from datetime import UTC, datetime, timedelta

from sqlalchemy import func, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.jobs.models import STATUS_FAILED, STATUS_RUNNING, Job
from app.modules.monitor.schemas import Alert
from app.modules.monitor.status import (
    RUNNING_TOO_LONG,
    WAITING_TOO_LONG,
    job_label,
    queue_info,
    worker_info,
)

FAILURES_WINDOW = timedelta(minutes=15)
FAILURES_THRESHOLD = 5


def _minutes(seconds: int | None) -> str:
    minutes = max(1, round((seconds or 0) / 60))
    if minutes < 90:
        return f"{minutes} min"
    return f"{round(minutes / 60)} h"


async def evaluate_alerts(session: AsyncSession, now: datetime | None = None) -> list[Alert]:
    """Every problem there is right now, most serious first. Empty means all is well."""
    moment = now or datetime.now(UTC)
    worker = await worker_info(session, moment)
    queue = await queue_info(session, worker.state, moment)
    alerts: list[Alert] = []

    if worker.state == "dead":
        silent = (
            int((moment - worker.last_seen_at).total_seconds()) if worker.last_seen_at else None
        )
        alerts.append(
            Alert(
                key="worker_down",
                severity="red",
                title="The background worker is not running",
                detail=(
                    f"It has not been seen for {_minutes(silent)}. Research, drafts and website "
                    "checks wait until it is back. Check the scheduled task on the server."
                ),
                since=worker.last_seen_at,
            )
        )
    elif (
        queue.oldest_waiting_seconds is not None
        and queue.oldest_waiting_seconds > WAITING_TOO_LONG.total_seconds()
    ):
        alerts.append(
            Alert(
                key="queue_stuck",
                severity="amber",
                title="Jobs are waiting and nothing is picking them up",
                detail=(
                    f"The oldest has waited {_minutes(queue.oldest_waiting_seconds)}"
                    + (
                        ". The worker has never reported in."
                        if worker.state == "unknown"
                        else ", although the worker reports in. A long job may be in front of it."
                    )
                ),
                since=moment - timedelta(seconds=queue.oldest_waiting_seconds),
            )
        )

    long_running = (
        await session.execute(
            select(Job.job_type, Job.started_at)
            .where(
                Job.status == STATUS_RUNNING,
                Job.started_at < moment - RUNNING_TOO_LONG,
            )
            .order_by(Job.started_at)
            .limit(1)
        )
    ).first()
    if long_running is not None and worker.state != "dead":
        alerts.append(
            Alert(
                key="job_long",
                severity="amber",
                title="A job has been running for over an hour",
                detail=f"{job_label(long_running[0])} may be stuck. See the Jobs tab.",
                since=long_running[1],
            )
        )

    failed = (
        await session.execute(
            select(func.count()).where(
                Job.status == STATUS_FAILED, Job.finished_at >= moment - FAILURES_WINDOW
            )
        )
    ).scalar_one()
    if failed >= FAILURES_THRESHOLD:
        alerts.append(
            Alert(
                key="jobs_failing",
                severity="amber",
                title="Many jobs have failed in the last 15 minutes",
                detail=f"{failed} jobs failed. See the Errors tab for why.",
                since=moment - FAILURES_WINDOW,
            )
        )
    alerts.sort(key=lambda a: (a.severity != "red", a.key))
    return alerts
