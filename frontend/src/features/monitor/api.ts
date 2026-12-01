import { apiGet } from "@/api/client";
import type {
  LogTail,
  MonitorAlert,
  MonitorErrors,
  MonitorJob,
  MonitorOverview,
} from "@/features/monitor/types";

// Short limits: the Monitor must say "the API is not answering" quickly, not hang like the thing
// it is watching.
const QUICK_MS = 12000;

export const fetchOverview = () =>
  apiGet<MonitorOverview>("/monitor/overview", QUICK_MS);

export const fetchAlerts = () =>
  apiGet<{ alerts: MonitorAlert[] }>("/monitor/alerts", QUICK_MS).then(
    (r) => r.alerts,
  );

export const fetchJobs = (status: string | null) =>
  apiGet<{ items: MonitorJob[] }>(
    `/monitor/jobs?limit=60${status ? `&status=${status}` : ""}`,
    QUICK_MS,
  ).then((r) => r.items);

export const fetchErrors = (days = 7) =>
  apiGet<MonitorErrors>(`/monitor/errors?days=${days}`, QUICK_MS);

export function fetchLogs(params: {
  source: string;
  after: number | null;
  level: string | null;
  query: string;
}) {
  const search = new URLSearchParams({ source: params.source });
  if (params.after !== null) search.set("after", String(params.after));
  if (params.level) search.set("level", params.level);
  if (params.query) search.set("q", params.query);
  return apiGet<LogTail>(`/monitor/logs?${search.toString()}`, QUICK_MS);
}
