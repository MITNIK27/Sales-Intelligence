import { History } from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import { apiGet, apiPost } from "@/api/client";
import type { RoleCategoryHistoryList } from "@/api/types";
import { EmptyState } from "@/components/EmptyState";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { TONE_CLASS } from "@/features/monitor/format";
import {
  historyActionLabel,
  historyTone,
  restoreHint,
} from "@/features/role_categories/history";
import { timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

const PAGE = 10;

// Who added, edited, deleted or restored a role category, newest first. A deletion can be undone.
export function RoleCategoryHistory({
  refreshKey,
  onRestored,
}: {
  // Changes whenever the categories above change, so this list follows them.
  refreshKey: number;
  onRestored: () => void;
}) {
  const [data, setData] = useState<RoleCategoryHistoryList | null>(null);
  const [limit, setLimit] = useState(PAGE);
  const [error, setError] = useState<string | null>(null);
  const [restoring, setRestoring] = useState<string | null>(null);

  const load = useCallback(() => {
    return apiGet<RoleCategoryHistoryList>(
      `/role-categories/history?limit=${limit}`,
    )
      .then((list) => {
        setData(list);
        setError(null);
      })
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Could not load history.",
        ),
      );
  }, [limit]);

  useEffect(() => {
    void load();
  }, [load, refreshKey]);

  async function restore(entryId: string) {
    setRestoring(entryId);
    try {
      await apiPost(`/role-categories/history/${entryId}/restore`);
      onRestored();
      await load();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not put it back.");
    } finally {
      setRestoring(null);
    }
  }

  return (
    <section className="mt-8">
      <h2 className="mb-1 text-xl font-bold">History</h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Who changed the role categories, and when. A deleted category can be put
        back.
      </p>
      {error && (
        <p
          className="mb-3 border-l-2 border-destructive bg-destructive/5 px-3 py-2 text-sm text-destructive"
          role="alert"
        >
          {error}
        </p>
      )}
      <Card className="p-0">
        {!data || data.items.length === 0 ? (
          <EmptyState
            icon={History}
            title="No changes yet"
            description="Adding, editing or deleting a role category will show up here."
          />
        ) : (
          <>
            <Table>
              <TableHeader>
                <TableRow>
                  <TableHead>When</TableHead>
                  <TableHead>Who</TableHead>
                  <TableHead>What</TableHead>
                  <TableHead>
                    <span className="sr-only">Undo</span>
                  </TableHead>
                </TableRow>
              </TableHeader>
              <TableBody>
                {data.items.map((item) => (
                  <TableRow key={item.id}>
                    <TableCell
                      className="whitespace-nowrap"
                      title={new Date(item.created_at).toLocaleString()}
                    >
                      {timeAgo(item.created_at)}
                    </TableCell>
                    <TableCell>{item.user_name}</TableCell>
                    <TableCell className="whitespace-normal">
                      <span
                        className={cn(
                          "mr-2 px-2 py-0.5 text-xs font-semibold",
                          TONE_CLASS[historyTone(item.action)],
                        )}
                      >
                        {historyActionLabel(item.action)}
                      </span>
                      {item.summary}
                    </TableCell>
                    <TableCell className="text-right">
                      {item.action === "deleted" && (
                        <Button
                          type="button"
                          variant="outline"
                          size="sm"
                          disabled={!item.can_restore || restoring === item.id}
                          title={restoreHint(item) ?? undefined}
                          onClick={() => restore(item.id)}
                        >
                          {restoring === item.id ? "Restoring…" : "Restore"}
                        </Button>
                      )}
                    </TableCell>
                  </TableRow>
                ))}
              </TableBody>
            </Table>
            {data.total > data.items.length && (
              <div className="border-t border-border p-3 text-center">
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  onClick={() => setLimit((current) => current + PAGE)}
                >
                  Show more ({data.total - data.items.length} older)
                </Button>
              </div>
            )}
          </>
        )}
      </Card>
    </section>
  );
}
