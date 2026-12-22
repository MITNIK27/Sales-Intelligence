import { ChevronDown, History, Loader2, Search } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  searchHistory,
  type SearchSummary,
} from "@/features/offerings/search/api";
import { plural, timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

const PAGE = 20;

// The person's own earlier searches, newest first. Opening one shows every answer as it was given.
export function SearchHistory({
  version,
  openId,
  onOpen,
}: {
  // Changes after every new question, so the list picks it up.
  version: number;
  openId: string | null;
  onOpen: (threadId: string) => void;
}) {
  const [query, setQuery] = useState("");
  const [items, setItems] = useState<SearchSummary[] | null>(null);
  const [total, setTotal] = useState(0);
  const [loadingMore, setLoadingMore] = useState(false);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    let cancelled = false;
    const timer = window.setTimeout(
      () => {
        searchHistory(query, 0, PAGE)
          .then((list) => {
            if (cancelled) return;
            setItems(list.items);
            setTotal(list.total);
            setError(null);
          })
          .catch(() => {
            if (!cancelled)
              setError("Your earlier searches could not be loaded.");
          });
      },
      query ? 250 : 0,
    );
    return () => {
      cancelled = true;
      window.clearTimeout(timer);
    };
  }, [query, version]);

  async function more() {
    if (!items) return;
    setLoadingMore(true);
    try {
      const list = await searchHistory(query, items.length, PAGE);
      setItems([...items, ...list.items]);
      setTotal(list.total);
    } catch {
      setError("Your earlier searches could not be loaded.");
    } finally {
      setLoadingMore(false);
    }
  }

  if (items && items.length === 0 && !query && !error) return null;

  return (
    <details className="group mt-4 border border-border bg-background">
      <summary className="flex cursor-pointer list-none items-center justify-between gap-3 px-4 py-3 text-sm font-semibold focus-visible:outline-2 focus-visible:outline-primary">
        <span className="flex items-center gap-2">
          <History className="size-4" aria-hidden="true" />
          Your earlier searches
          {items && (
            <span className="font-normal text-muted-foreground">{total}</span>
          )}
        </span>
        <ChevronDown
          className="size-4 transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <div className="border-t border-border px-4 py-3">
        <div className="relative mb-3">
          <Search
            className="absolute left-2.5 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
            aria-hidden="true"
          />
          <Input
            value={query}
            onChange={(e) => setQuery(e.target.value)}
            placeholder="Find a question you asked"
            aria-label="Find an earlier search"
            className="pl-8"
          />
        </div>
        {error && <p className="text-sm text-destructive">{error}</p>}
        {!items && !error && (
          <p className="flex items-center gap-2 text-sm text-muted-foreground">
            <Loader2 className="size-4 animate-spin" aria-hidden="true" />
            Loading
          </p>
        )}
        {items && items.length === 0 && (
          <p className="text-sm text-muted-foreground">
            No search matches that.
          </p>
        )}
        {items && items.length > 0 && (
          <ul className="flex flex-col">
            {items.map((item) => (
              <li key={item.id}>
                <button
                  type="button"
                  onClick={() => onOpen(item.id)}
                  aria-current={item.id === openId ? "true" : undefined}
                  className={cn(
                    "flex w-full items-baseline justify-between gap-3 px-2 py-2 text-left text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary",
                    item.id === openId && "bg-muted font-semibold",
                  )}
                >
                  <span className="min-w-0 truncate">{item.title}</span>
                  <span className="shrink-0 text-xs text-muted-foreground">
                    {item.questions} {plural(item.questions, "question")} ·{" "}
                    {timeAgo(item.updated_at)}
                  </span>
                </button>
              </li>
            ))}
          </ul>
        )}
        {items && items.length < total && (
          <Button
            type="button"
            variant="link"
            size="sm"
            className="mt-2 px-0"
            disabled={loadingMore}
            onClick={() => void more()}
          >
            {loadingMore ? "Loading…" : "Show more"}
          </Button>
        )}
      </div>
    </details>
  );
}
