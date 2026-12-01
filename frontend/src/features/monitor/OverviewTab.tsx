import type { ReactNode } from "react";

import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import { ErrorState } from "@/components/ErrorState";
import { SkeletonLines } from "@/components/Skeleton";
import { fetchOverview } from "@/features/monitor/api";
import {
  TONE_CLASS,
  aiDetail,
  aiTone,
  databaseTone,
  durationLabel,
  providerName,
  queueDetail,
  queueTone,
  workerDetail,
  workerHeadline,
  workerTone,
  type Tone,
} from "@/features/monitor/format";
import { usePolled } from "@/features/monitor/usePolled";
import { timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

function StatusCard({
  title,
  headline,
  tone,
  children,
}: {
  title: string;
  headline: string;
  tone: Tone;
  children?: ReactNode;
}) {
  return (
    <Card className="flex flex-col gap-2 p-5">
      <div className="flex items-center justify-between gap-3">
        <h3 className="text-sm font-semibold text-muted-foreground">{title}</h3>
        <span
          className={cn("px-2 py-0.5 text-xs font-semibold", TONE_CLASS[tone])}
        >
          {headline}
        </span>
      </div>
      <div className="text-sm text-foreground">{children}</div>
    </Card>
  );
}

// Is it all working? Each part in plain words, refreshed every 15 seconds. When the API itself
// cannot be reached the page says so, because the API cannot report its own absence.
export function OverviewTab() {
  const { data, error, reload } = usePolled(fetchOverview, 15000);

  if (!data && error) {
    return (
      <Card className="border-destructive/40">
        <ErrorState
          message={`The API is not answering (${error}). If the website works for others, check that the API is running on the server.`}
          onRetry={reload}
        />
      </Card>
    );
  }
  if (!data) {
    return (
      <Card className="p-6">
        <SkeletonLines lines={5} />
      </Card>
    );
  }

  const {
    api,
    database,
    worker,
    queue,
    weekly_check: weekly,
    ai,
    alerts,
  } = data;
  return (
    <div className="flex flex-col gap-6">
      {error && (
        <p className="border-l-2 border-warning bg-chip-warning-bg px-3 py-2 text-sm text-chip-warning-fg">
          Could not refresh just now ({error}). Showing what was true{" "}
          {timeAgo(data.generated_at)}.
        </p>
      )}
      {alerts.length > 0 && (
        <div className="flex flex-col gap-2">
          {alerts.map((alert) => (
            <div
              key={alert.key}
              className={cn(
                "px-4 py-3 text-sm",
                alert.severity === "red"
                  ? "bg-chip-rejected-bg text-chip-rejected-fg"
                  : "bg-chip-warning-bg text-chip-warning-fg",
              )}
            >
              <strong>{alert.title}.</strong> {alert.detail}
            </div>
          ))}
        </div>
      )}

      <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
        <StatusCard title="API" headline="Running" tone="good">
          Version {api.version}, up for {durationLabel(api.uptime_seconds)}.
        </StatusCard>
        <StatusCard
          title="Database"
          headline={database.status === "ok" ? "Answering" : "Not answering"}
          tone={databaseTone(database)}
        >
          {database.status === "ok"
            ? `Answered in ${database.response_ms} ms.`
            : `It did not answer (${database.error ?? "unknown error"}).`}
        </StatusCard>
        <StatusCard
          title="Background worker"
          headline={workerHeadline(worker)}
          tone={workerTone(worker.state)}
        >
          {workerDetail(worker)}
        </StatusCard>
        <StatusCard
          title="Queue"
          headline={queue.stalled > 0 ? "Stalled" : "Moving"}
          tone={queueTone(queue)}
        >
          {queueDetail(queue)}
        </StatusCard>
        <StatusCard
          title="Weekly website check"
          headline={weekly.last_checked_at ? "Done" : "Not yet"}
          tone={weekly.last_checked_at ? "good" : "idle"}
        >
          {weekly.last_checked_at
            ? `Last finished ${timeAgo(weekly.last_checked_at)}.`
            : "It has not finished yet."}{" "}
          {weekly.next_due_at &&
            `Next one due ${new Date(weekly.next_due_at).toLocaleDateString()}.`}
          {weekly.last_failed_at &&
            ` Last failed ${timeAgo(weekly.last_failed_at)}.`}
        </StatusCard>
      </div>

      <section>
        <h3 className="mb-3 text-lg font-bold">AI and search, last hour</h3>
        {ai.length === 0 ? (
          <p className="text-sm text-muted-foreground">
            Nothing was asked of them in the last hour.
          </p>
        ) : (
          <div className="grid gap-4 md:grid-cols-2 xl:grid-cols-3">
            {ai.map((entry) => (
              <StatusCard
                key={entry.provider}
                title={providerName(entry.provider)}
                headline={
                  aiTone(entry) === "good"
                    ? "Fine"
                    : aiTone(entry) === "bad"
                      ? "Failing"
                      : "Some refused"
                }
                tone={aiTone(entry)}
              >
                <p>{aiDetail(entry)}.</p>
                {entry.last_error && (
                  <p className="mt-1 text-muted-foreground">
                    Last problem: {entry.last_error}
                  </p>
                )}
              </StatusCard>
            ))}
          </div>
        )}
      </section>

      <div className="flex items-center gap-3 text-xs text-muted-foreground">
        <span>
          Updated {timeAgo(data.generated_at)}, refreshed every 15 seconds.
        </span>
        <Button variant="outline" size="sm" onClick={reload}>
          Refresh now
        </Button>
      </div>
    </div>
  );
}
