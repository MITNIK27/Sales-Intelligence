from datetime import datetime
from typing import Literal

from pydantic import BaseModel


class Alert(BaseModel):
    key: str
    severity: Literal["red", "amber"]
    title: str
    detail: str
    since: datetime | None = None


class ApiInfo(BaseModel):
    status: Literal["ok"] = "ok"
    version: str
    started_at: datetime
    uptime_seconds: int


class DatabaseInfo(BaseModel):
    status: Literal["ok", "down"]
    response_ms: int | None = None
    error: str | None = None


class CurrentJob(BaseModel):
    id: str
    job_type: str
    label: str
    since: datetime | None = None


class WorkerInfo(BaseModel):
    state: Literal["alive", "dead", "unknown"]
    last_seen_at: datetime | None = None
    started_at: datetime | None = None
    mode: str | None = None
    # Everything it is working on now (several jobs can run at once); `current_job` is the first.
    current_jobs: list[CurrentJob] = []
    current_job: CurrentJob | None = None


class QueueInfo(BaseModel):
    pending: int
    running: int
    oldest_waiting_seconds: int | None = None
    stalled: int


class WeeklyCheckInfo(BaseModel):
    last_checked_at: datetime | None = None
    next_due_at: datetime | None = None
    last_failed_at: datetime | None = None


class AiProviderInfo(BaseModel):
    provider: str
    answered: int
    refused: int
    failed: int
    last_error: str | None = None


class Overview(BaseModel):
    generated_at: datetime
    api: ApiInfo
    database: DatabaseInfo
    worker: WorkerInfo
    queue: QueueInfo
    weekly_check: WeeklyCheckInfo
    ai: list[AiProviderInfo]
    alerts: list[Alert]


class AlertList(BaseModel):
    alerts: list[Alert]


class JobRow(BaseModel):
    id: str
    job_type: str
    label: str
    status: str
    created_at: datetime
    started_at: datetime | None = None
    finished_at: datetime | None = None
    waited_seconds: int | None = None
    took_seconds: int | None = None
    progress_text: str | None = None
    error: str | None = None
    started_by: str | None = None


class JobList(BaseModel):
    items: list[JobRow]


class FailedJobGroup(BaseModel):
    job_type: str
    label: str
    message: str
    count: int
    last_at: datetime | None = None


class AiErrorGroup(BaseModel):
    provider: str
    reason: str
    count: int
    last_at: datetime | None = None


class LogCounts(BaseModel):
    source: str
    errors: int
    warnings: int
    exists: bool


class ErrorSummary(BaseModel):
    days: int
    jobs: list[FailedJobGroup]
    ai: list[AiErrorGroup]
    logs: list[LogCounts]


class LogLineOut(BaseModel):
    level: str
    text: str


class LogTail(BaseModel):
    source: str
    exists: bool
    lines: list[LogLineOut]
    offset: int
    size: int
    too_big: bool
