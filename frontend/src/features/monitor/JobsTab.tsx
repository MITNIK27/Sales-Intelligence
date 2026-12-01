import { useState } from "react";

import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { SimpleSelect } from "@/components/SimpleSelect";
import { SkeletonLines } from "@/components/Skeleton";
import { fetchJobs } from "@/features/monitor/api";
import {
  TONE_CLASS,
  durationLabel,
  type Tone,
} from "@/features/monitor/format";
import { usePolled } from "@/features/monitor/usePolled";
import type { MonitorJob } from "@/features/monitor/types";
import { timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";
import { ListChecks } from "lucide-react";

const STATUS_FILTER = [
  { value: "all", label: "All jobs" },
  { value: "pending", label: "Waiting" },
  { value: "running", label: "Running" },
  { value: "failed", label: "Failed" },
  { value: "done", label: "Done" },
];

const STATUS_TONE: Record<MonitorJob["status"], Tone> = {
  pending: "idle",
  running: "warn",
  done: "good",
  failed: "bad",
};
const STATUS_LABEL: Record<MonitorJob["status"], string> = {
  pending: "Waiting",
  running: "Running",
  done: "Done",
  failed: "Failed",
};

export function JobsTab() {
  const [status, setStatus] = useState("all");
  const { data, error, reload } = usePolled(
    () => fetchJobs(status === "all" ? null : status),
    15000,
    true,
    status,
  );

  return (
    <div className="flex flex-col gap-4">
      <div className="flex items-center gap-3">
        <SimpleSelect
          label="Show jobs"
          value={status}
          options={STATUS_FILTER}
          onChange={setStatus}
        />
        <span className="text-xs text-muted-foreground">
          The latest 60, newest first. Refreshes every 15 seconds.
        </span>
      </div>
      <Card className="p-0">
        {error && !data ? (
          <ErrorState message={error} onRetry={reload} />
        ) : !data ? (
          <div className="p-6">
            <SkeletonLines lines={6} />
          </div>
        ) : data.length === 0 ? (
          <EmptyState
            icon={ListChecks}
            title="No jobs"
            description="Nothing matches that filter."
          />
        ) : (
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Job</TableHead>
                <TableHead>Status</TableHead>
                <TableHead>Started by</TableHead>
                <TableHead>Queued</TableHead>
                <TableHead>Waited</TableHead>
                <TableHead>Took</TableHead>
                <TableHead>Progress or problem</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.map((job) => (
                <TableRow key={job.id}>
                  <TableCell className="font-medium">{job.label}</TableCell>
                  <TableCell>
                    <span
                      className={cn(
                        "px-2 py-0.5 text-xs font-semibold",
                        TONE_CLASS[STATUS_TONE[job.status]],
                      )}
                    >
                      {STATUS_LABEL[job.status]}
                    </span>
                  </TableCell>
                  <TableCell>{job.started_by ?? "The system"}</TableCell>
                  <TableCell>{timeAgo(job.created_at)}</TableCell>
                  <TableCell>{durationLabel(job.waited_seconds)}</TableCell>
                  <TableCell>{durationLabel(job.took_seconds)}</TableCell>
                  <TableCell className="max-w-md whitespace-normal">
                    {job.error ? (
                      <span className="text-destructive">{job.error}</span>
                    ) : (
                      (job.progress_text ?? "—")
                    )}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        )}
      </Card>
    </div>
  );
}
