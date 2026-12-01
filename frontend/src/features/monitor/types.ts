// What the Monitor endpoints return (backend/app/modules/monitor/schemas.py).

export type Severity = "red" | "amber";

export type MonitorAlert = {
  key: string;
  severity: Severity;
  title: string;
  detail: string;
  since: string | null;
};

export type WorkerState = "alive" | "dead" | "unknown";

export type MonitorOverview = {
  generated_at: string;
  api: {
    status: "ok";
    version: string;
    started_at: string;
    uptime_seconds: number;
  };
  database: {
    status: "ok" | "down";
    response_ms: number | null;
    error: string | null;
  };
  worker: {
    state: WorkerState;
    last_seen_at: string | null;
    started_at: string | null;
    mode: string | null;
    // Everything it is working on now: several jobs can run at once.
    current_jobs: {
      id: string;
      job_type: string;
      label: string;
      since: string | null;
    }[];
    current_job: {
      id: string;
      job_type: string;
      label: string;
      since: string | null;
    } | null;
  };
  queue: {
    pending: number;
    running: number;
    oldest_waiting_seconds: number | null;
    stalled: number;
  };
  weekly_check: {
    last_checked_at: string | null;
    next_due_at: string | null;
    last_failed_at: string | null;
  };
  ai: {
    provider: string;
    answered: number;
    refused: number;
    failed: number;
    last_error: string | null;
  }[];
  alerts: MonitorAlert[];
};

export type MonitorJob = {
  id: string;
  job_type: string;
  label: string;
  status: "pending" | "running" | "done" | "failed";
  created_at: string;
  started_at: string | null;
  finished_at: string | null;
  waited_seconds: number | null;
  took_seconds: number | null;
  progress_text: string | null;
  error: string | null;
  started_by: string | null;
};

export type MonitorErrors = {
  days: number;
  jobs: {
    job_type: string;
    label: string;
    message: string;
    count: number;
    last_at: string | null;
  }[];
  ai: {
    provider: string;
    reason: string;
    count: number;
    last_at: string | null;
  }[];
  logs: { source: string; errors: number; warnings: number; exists: boolean }[];
};

export type LogLevel =
  "DEBUG" | "INFO" | "WARNING" | "ERROR" | "CRITICAL" | "other";

export type LogTail = {
  source: string;
  exists: boolean;
  lines: { level: LogLevel; text: string }[];
  offset: number;
  size: number;
  too_big: boolean;
};
