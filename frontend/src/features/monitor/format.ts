import { formatNumber, plural, timeAgo } from "@/lib/format";
import type {
  LogLevel,
  MonitorOverview,
  MonitorAlert,
} from "@/features/monitor/types";

// How a status is drawn: a green, amber or red chip, in words, never colour alone.
export type Tone = "good" | "warn" | "bad" | "idle";

export const TONE_CLASS: Record<Tone, string> = {
  good: "bg-chip-success-bg text-chip-success-fg",
  warn: "bg-chip-warning-bg text-chip-warning-fg",
  bad: "bg-chip-rejected-bg text-chip-rejected-fg",
  idle: "bg-muted text-muted-foreground",
};

// "8 s", "3 min", "1 h 5 min", "2 days" for how long something took or has waited.
export function durationLabel(seconds: number | null | undefined): string {
  if (seconds === null || seconds === undefined) return "—";
  if (seconds < 60) return `${Math.max(0, Math.round(seconds))} s`;
  const minutes = Math.round(seconds / 60);
  if (minutes < 60) return `${minutes} min`;
  const hours = Math.floor(minutes / 60);
  const rest = minutes % 60;
  if (hours < 24) return rest ? `${hours} h ${rest} min` : `${hours} h`;
  const days = Math.round(hours / 24);
  return `${days} ${plural(days, "day")}`;
}

export function workerTone(state: MonitorOverview["worker"]["state"]): Tone {
  if (state === "alive") return "good";
  if (state === "dead") return "bad";
  return "idle";
}

export function workerHeadline(worker: MonitorOverview["worker"]): string {
  if (worker.state === "alive") return "Running";
  if (worker.state === "dead") return "Not running";
  return "No report yet";
}

// One plain sentence under the headline: what it is doing, or why we cannot tell.
export function workerDetail(
  worker: MonitorOverview["worker"],
  now?: number,
): string {
  if (worker.state === "unknown") {
    return "The worker has not reported in yet. Start it from the scheduler, or deploy the latest release.";
  }
  const seen = worker.last_seen_at
    ? `Last seen ${timeAgo(worker.last_seen_at, now)}.`
    : "";
  if (worker.state === "dead") {
    return `${seen} Jobs wait until it is back.`.trim();
  }
  const jobs = worker.current_jobs?.length
    ? worker.current_jobs
    : worker.current_job
      ? [worker.current_job]
      : [];
  if (jobs.length > 0) {
    const names = jobs.map((job) => job.label);
    const list =
      names.length === 1
        ? names[0]
        : `${names.slice(0, -1).join(", ")} and ${names[names.length - 1]}`;
    const oldest = jobs[0].since
      ? ` The oldest started ${timeAgo(jobs[0].since, now)}.`
      : "";
    return jobs.length === 1
      ? `Working on ${list}${jobs[0].since ? ` since ${timeAgo(jobs[0].since, now)}` : ""}.`
      : `Working on ${jobs.length} jobs at once: ${list}.${oldest}`;
  }
  return `Idle, waiting for work. ${seen}`.trim();
}

export function queueDetail(queue: MonitorOverview["queue"]): string {
  const waiting = `${formatNumber(queue.pending)} waiting`;
  const running = `${formatNumber(queue.running)} running`;
  const oldest =
    queue.pending > 0 && queue.oldest_waiting_seconds !== null
      ? `, the oldest for ${durationLabel(queue.oldest_waiting_seconds)}`
      : "";
  const stalled =
    queue.stalled > 0
      ? `. ${queue.stalled} ${plural(queue.stalled, "job")} stalled`
      : "";
  return `${waiting}, ${running}${oldest}${stalled}`;
}

export function queueTone(queue: MonitorOverview["queue"]): Tone {
  if (queue.stalled > 0) return "bad";
  if ((queue.oldest_waiting_seconds ?? 0) > 600) return "warn";
  return "good";
}

export function databaseTone(db: MonitorOverview["database"]): Tone {
  if (db.status === "down") return "bad";
  return (db.response_ms ?? 0) > 1000 ? "warn" : "good";
}

export function aiDetail(entry: MonitorOverview["ai"][number]): string {
  const parts = [`${formatNumber(entry.answered)} answered`];
  if (entry.refused) parts.push(`${formatNumber(entry.refused)} refused`);
  if (entry.failed) parts.push(`${formatNumber(entry.failed)} failed`);
  return parts.join(", ");
}

export function aiTone(entry: MonitorOverview["ai"][number]): Tone {
  const total = entry.answered + entry.refused + entry.failed;
  if (total === 0) return "idle";
  if (entry.answered === 0) return "bad";
  return entry.refused + entry.failed > 0 ? "warn" : "good";
}

const PROVIDER_NAME: Record<string, string> = {
  gemini: "Gemini",
  groq: "Groq",
  serper: "Serper search",
  contextdev: "context.dev",
};

export function providerName(provider: string): string {
  return PROVIDER_NAME[provider] ?? provider;
}

// The most serious alert first, as one line for a banner or a menu badge.
export function alertSummary(alerts: MonitorAlert[]): string | null {
  if (alerts.length === 0) return null;
  const first = alerts[0].title;
  return alerts.length === 1
    ? first
    : `${first} (and ${alerts.length - 1} more)`;
}

export const LEVEL_CLASS: Record<LogLevel, string> = {
  CRITICAL: "text-destructive font-semibold",
  ERROR: "text-destructive",
  WARNING: "text-warning",
  INFO: "text-foreground",
  DEBUG: "text-muted-foreground",
  other: "text-muted-foreground",
};

// A level word for the filter: a line is shown when it is this level or worse.
export const LEVEL_OPTIONS = [
  { value: "all", label: "All lines" },
  { value: "INFO", label: "Info and above" },
  { value: "WARNING", label: "Warnings and errors" },
  { value: "ERROR", label: "Errors only" },
];

// The lines kept in the console view: the newest, never more than `max`.
export function appendLines<T>(existing: T[], added: T[], max = 1000): T[] {
  if (added.length === 0) return existing;
  const all = existing.concat(added);
  return all.length > max ? all.slice(all.length - max) : all;
}
