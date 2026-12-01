import { ShieldCheck } from "lucide-react";
import type { ReactNode } from "react";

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
import { SkeletonLines } from "@/components/Skeleton";
import { fetchErrors } from "@/features/monitor/api";
import { providerName } from "@/features/monitor/format";
import { usePolled } from "@/features/monitor/usePolled";
import { formatNumber, timeAgo } from "@/lib/format";

function Section({ title, children }: { title: string; children: ReactNode }) {
  return (
    <section>
      <h3 className="mb-3 text-lg font-bold">{title}</h3>
      <Card className="p-0">{children}</Card>
    </section>
  );
}

const SOURCE_NAME: Record<string, string> = { api: "API", worker: "Worker" };

// What went wrong in the last week, grouped so the same failure counts once, with how often and
// when it last happened.
export function ErrorsTab() {
  const { data, error, reload } = usePolled(() => fetchErrors(7), 30000);

  if (error && !data) return <ErrorState message={error} onRetry={reload} />;
  if (!data) {
    return (
      <Card className="p-6">
        <SkeletonLines lines={6} />
      </Card>
    );
  }
  const nothing = data.jobs.length === 0 && data.ai.length === 0;

  return (
    <div className="flex flex-col gap-8">
      {nothing && (
        <Card className="p-0">
          <EmptyState
            icon={ShieldCheck}
            title="No failures in the last 7 days"
            description="No job has failed and no AI or search call has been refused or failed."
          />
        </Card>
      )}

      {data.jobs.length > 0 && (
        <Section title={`Failed jobs, last ${data.days} days`}>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Job</TableHead>
                <TableHead>What went wrong</TableHead>
                <TableHead>Times</TableHead>
                <TableHead>Last</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.jobs.map((group) => (
                <TableRow key={`${group.job_type}:${group.message}`}>
                  <TableCell className="font-medium">{group.label}</TableCell>
                  <TableCell className="max-w-xl whitespace-normal">
                    {group.message}
                  </TableCell>
                  <TableCell>{formatNumber(group.count)}</TableCell>
                  <TableCell>
                    {group.last_at ? timeAgo(group.last_at) : "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}

      {data.ai.length > 0 && (
        <Section title={`AI and search problems, last ${data.days} days`}>
          <Table>
            <TableHeader>
              <TableRow>
                <TableHead>Service</TableHead>
                <TableHead>Reason</TableHead>
                <TableHead>Times</TableHead>
                <TableHead>Last</TableHead>
              </TableRow>
            </TableHeader>
            <TableBody>
              {data.ai.map((group) => (
                <TableRow key={`${group.provider}:${group.reason}`}>
                  <TableCell className="font-medium">
                    {providerName(group.provider)}
                  </TableCell>
                  <TableCell className="max-w-xl whitespace-normal">
                    {group.reason}
                  </TableCell>
                  <TableCell>{formatNumber(group.count)}</TableCell>
                  <TableCell>
                    {group.last_at ? timeAgo(group.last_at) : "—"}
                  </TableCell>
                </TableRow>
              ))}
            </TableBody>
          </Table>
        </Section>
      )}

      <Section title="In the log files (the most recent part)">
        <Table>
          <TableHeader>
            <TableRow>
              <TableHead>Log</TableHead>
              <TableHead>Errors</TableHead>
              <TableHead>Warnings</TableHead>
            </TableRow>
          </TableHeader>
          <TableBody>
            {data.logs.map((log) => (
              <TableRow key={log.source}>
                <TableCell className="font-medium">
                  {SOURCE_NAME[log.source] ?? log.source}
                </TableCell>
                {log.exists ? (
                  <>
                    <TableCell>{formatNumber(log.errors)}</TableCell>
                    <TableCell>{formatNumber(log.warnings)}</TableCell>
                  </>
                ) : (
                  <TableCell colSpan={2} className="text-muted-foreground">
                    No log file yet. Start the program with its output going to
                    logs\{log.source}.log.
                  </TableCell>
                )}
              </TableRow>
            ))}
          </TableBody>
        </Table>
      </Section>
    </div>
  );
}
