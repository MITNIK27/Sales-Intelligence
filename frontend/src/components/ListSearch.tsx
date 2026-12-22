import { Search, X } from "lucide-react";
import { useEffect, useState } from "react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

// The search box above a list. Closing it (the X or Escape) clears the search, so a hidden filter
// never hides rows.

// Typing asks a server-paged list again only after a short pause, not on every letter.
const SERVER_SEARCH_DELAY_MS = 300;

// `onSettledChange` runs together with a change of `settled` (in the same render), for a paged
// list to go back to its first page without asking the server twice.
export function useListSearch(onSettledChange?: () => void) {
  const [open, setOpen] = useState(false);
  const [text, setText] = useState("");
  // `text`, trimmed, a moment after typing stops: what a server-paged list should ask for.
  const [settled, setSettled] = useState("");

  useEffect(() => {
    const next = text.trim();
    if (next === settled) return;
    const timer = window.setTimeout(
      () => {
        setSettled(next);
        onSettledChange?.();
      },
      next ? SERVER_SEARCH_DELAY_MS : 0,
    );
    return () => window.clearTimeout(timer);
  }, [text]);

  function close() {
    setOpen(false);
    setText("");
    if (settled) {
      setSettled("");
      onSettledChange?.();
    }
  }

  return {
    open,
    text,
    setText,
    // For a list the browser holds whole: filter on this as the person types.
    query: text.trim(),
    // For a list paged by the server: send this as `q`.
    settled,
    toggle: () => (open ? close() : setOpen(true)),
    close,
  };
}

export type ListSearch = ReturnType<typeof useListSearch>;

// The parts of a key press the "/" shortcut reads.
type KeyPress = {
  key: string;
  ctrlKey: boolean;
  metaKey: boolean;
  altKey: boolean;
  target: unknown;
  preventDefault: () => void;
};

// True while the person is typing somewhere, so the "/" shortcut leaves their typing alone.
function typingIn(target: unknown): boolean {
  if (!(target instanceof HTMLElement)) return false;
  const tag = target.tagName;
  return (
    tag === "INPUT" ||
    tag === "TEXTAREA" ||
    tag === "SELECT" ||
    target.isContentEditable
  );
}

// The search in a list's header. Closed, a small magnifier button, so a page never opens on a big
// empty field; a click (or "/") widens it smoothly into the input in the same place. The X or
// Escape closes it and clears the search. Plain border and tint, no glow.
export function SearchBox({
  search,
  label,
  placeholder,
  compact = false,
  shortcut = true,
  className,
}: {
  search: ListSearch;
  // What is searched, in the closed button's tooltip and for screen readers: "Search companies".
  label: string;
  // The hint inside the open box: "Name, website or industry".
  placeholder: string;
  // A smaller box, for a section heading rather than a page header.
  compact?: boolean;
  // Whether "/" opens this box. Only one search on a page should take it: the page's main one.
  shortcut?: boolean;
  className?: string;
}) {
  const { open, toggle } = search;
  useEffect(() => {
    if (open || !shortcut) return;
    function onKey(event: KeyPress) {
      if (event.key !== "/" || event.ctrlKey || event.metaKey || event.altKey)
        return;
      if (typingIn(event.target)) return;
      event.preventDefault();
      toggle();
    }
    window.addEventListener("keydown", onKey);
    return () => window.removeEventListener("keydown", onKey);
  }, [open, shortcut, toggle]);

  return (
    // One box that stays in place and only changes width, so opening reads as the button
    // widening into a field rather than one thing swapped for another.
    <div
      className={cn(
        "relative flex shrink-0 items-center overflow-hidden border bg-card text-sm transition-[width,border-color] duration-200 ease-out motion-reduce:transition-none",
        compact ? "h-9" : "h-10",
        open
          ? cn("border-primary", compact ? "w-full sm:w-60" : "w-full sm:w-72")
          : cn("border-input hover:border-primary", compact ? "w-9" : "w-10"),
        className,
      )}
    >
      {open ? (
        <>
          <Search
            className="pointer-events-none absolute left-3 size-4 text-primary"
            aria-hidden="true"
          />
          <input
            type="search"
            aria-label={label}
            value={search.text}
            onChange={(e) => search.setText(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === "Escape") search.close();
            }}
            placeholder={placeholder}
            maxLength={200}
            autoFocus
            className="h-full w-full min-w-0 bg-transparent pl-9 pr-9 outline-none placeholder:text-muted-foreground [&::-webkit-search-cancel-button]:appearance-none"
          />
          <button
            type="button"
            onClick={search.close}
            aria-label="Close search"
            title="Close search (Esc)"
            className="absolute right-1 flex size-7 items-center justify-center text-muted-foreground hover:bg-muted hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary"
          >
            <X className="size-4" aria-hidden="true" />
          </button>
        </>
      ) : (
        <button
          type="button"
          onClick={toggle}
          aria-label={label}
          title={shortcut ? `${label} (press /)` : label}
          className="flex size-full items-center justify-center text-muted-foreground hover:text-primary focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary"
        >
          <Search className="size-4" aria-hidden="true" />
        </button>
      )}
    </div>
  );
}

// Shown in place of the list when a search finds nothing.
export function NoMatches({
  query,
  what,
  onClear,
}: {
  query: string;
  // "companies", "role categories", ...
  what: string;
  onClear: () => void;
}) {
  return (
    <div className="flex flex-col items-center gap-3 px-6 py-10 text-center">
      <Search className="size-6 text-muted-foreground" aria-hidden="true" />
      <p className="font-medium">
        No {what} match &ldquo;{query}&rdquo;
      </p>
      <Button type="button" variant="outline" size="sm" onClick={onClear}>
        Clear the search
      </Button>
    </div>
  );
}
