"""The Monitor tab's data. Administrators only: the logs can hold company and contact names."""

from datetime import UTC, datetime
from typing import Literal

from fastapi import APIRouter, Depends, HTTPException, Query, Request
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import get_settings
from app.db.session import get_db
from app.modules.auth.deps import require
from app.modules.auth.permissions import Action
from app.modules.monitor import logs as log_files
from app.modules.monitor import status as monitor_status
from app.modules.monitor.alerts import evaluate_alerts
from app.modules.monitor.schemas import (
    AlertList,
    ErrorSummary,
    JobList,
    LogLineOut,
    LogTail,
    Overview,
)

router = APIRouter(
    prefix="/monitor",
    tags=["monitor"],
    dependencies=[Depends(require(Action.SYSTEM_VIEW))],
)


@router.get("/overview", response_model=Overview)
async def overview(request: Request, session: AsyncSession = Depends(get_db)) -> Overview:
    now = datetime.now(UTC)
    worker = await monitor_status.worker_info(session, now)
    return Overview(
        generated_at=now,
        api=monitor_status.api_info(request.app.version, now),
        database=await monitor_status.database_info(session),
        worker=worker,
        queue=await monitor_status.queue_info(session, worker.state, now),
        weekly_check=await monitor_status.weekly_check_info(session, now),
        ai=await monitor_status.ai_health(session, 60, now),
        alerts=await evaluate_alerts(session, now),
    )


@router.get("/alerts", response_model=AlertList)
async def alerts(session: AsyncSession = Depends(get_db)) -> AlertList:
    return AlertList(alerts=await evaluate_alerts(session))


@router.get("/jobs", response_model=JobList)
async def jobs(
    limit: int = Query(50, ge=1, le=200),
    status: Literal["pending", "running", "done", "failed"] | None = None,
    session: AsyncSession = Depends(get_db),
) -> JobList:
    return JobList(items=await monitor_status.recent_jobs(session, limit, status))


@router.get("/errors", response_model=ErrorSummary)
async def errors(
    days: int = Query(7, ge=1, le=30), session: AsyncSession = Depends(get_db)
) -> ErrorSummary:
    return await monitor_status.error_summary(session, get_settings().log_dir, days)


@router.get("/logs", response_model=LogTail)
async def logs(
    source: str = Query("api"),
    after: int | None = Query(None, ge=0),
    level: Literal["DEBUG", "INFO", "WARNING", "ERROR"] | None = None,
    q: str | None = Query(None, max_length=100),
    limit: int = Query(log_files.MAX_LINES, ge=1, le=log_files.MAX_LINES),
) -> LogTail:
    path = log_files.log_path(get_settings().log_dir, source)
    if path is None:
        raise HTTPException(status_code=404, detail="no such log")
    tail = log_files.read_tail(path, after=after, max_lines=limit)
    lines = log_files.filter_lines(tail.lines, level, q)
    return LogTail(
        source=source,
        exists=tail.exists,
        lines=[LogLineOut(level=line.level, text=line.text) for line in lines],
        offset=tail.offset,
        size=tail.size,
        too_big=tail.too_big,
    )
