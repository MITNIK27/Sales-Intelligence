import { useCallback, useEffect, useRef, useState } from "react";

import { SimpleSelect } from "@/components/SimpleSelect";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { fetchLogs } from "@/features/monitor/api";
import {
  LEVEL_CLASS,
  LEVEL_OPTIONS,
  appendLines,
} from "@/features/monitor/format";
import type { LogTail } from "@/features/monitor/types";
import { formatNumber } from "@/lib/format";
import { cn } from "@/lib/utils";

type Line = LogTail["lines"][number];

const SOURCES = [
  { value: "api", label: "API log" },
  { value: "worker", label: "Worker log" },
];
const FOLLOW_MS = 3000;

// A read-only live view of the log files, like a console: it follows the end of the file, can be
// paused, filtered and copied. Nothing can be typed to the server from here.
export function ConsoleTab() {
  const [source, setSource] = useState("api");
  const [level, setLevel] = useState("all");
  const [query, setQuery] = useState("");
  const [follow, setFollow] = useState(true);
  const [lines, setLines] = useState<Line[]>([]);
  const [missing, setMissing] = useState(false);
  const [tooBig, setTooBig] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const [copied, setCopied] = useState(false);
  const offset = useRef<number | null>(null);
  const box = useRef<HTMLElement | null>(null);
  const stick = useRef(true);

  // A new file, level or search starts the view again from the end of the file.
  const restart = useCallback(() => {
    offset.current = null;
    setLines([]);
  }, []);

  useEffect(() => {
    restart();
  }, [source, level, query, restart]);

  useEffect(() => {
    let cancelled = false;
    async function pull() {
      try {
        const tail = await fetchLogs({
          source,
          after: offset.current,
          level: level === "all" ? null : level,
          query: query.trim(),
        });
        if (cancelled) return;
        setError(null);
        setMissing(!tail.exists);
        setTooBig(tail.too_big);
        const first = offset.current === null;
        offset.current = tail.offset;
        setLines((current) =>
          first ? tail.lines : appendLines(current, tail.lines),
        );
      } catch (err) {
        if (!cancelled)
          setError(
            err instanceof Error ? err.message : "Could not read the log.",
          );
      }
    }
    void pull();
    if (!follow) return () => void (cancelled = true);
    const timer = window.setInterval(pull, FOLLOW_MS);
    return () => {
      cancelled = true;
      window.clearInterval(timer);
    };
  }, [source, level, query, follow]);

  // Stay at the bottom while following, unless the person has scrolled up to read.
  useEffect(() => {
    const element = box.current;
    if (element && follow && stick.current)
      element.scrollTop = element.scrollHeight;
  }, [lines, follow]);

  function onScroll() {
    const element = box.current;
    if (!element) return;
    stick.current =
      element.scrollHeight - element.scrollTop - element.clientHeight < 40;
  }

  async function copy() {
    try {
      await window.navigator.clipboard.writeText(
        lines.map((line) => line.text).join("\n"),
      );
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1500);
    } catch {
      // Clipboard blocked: nothing to do.
    }
  }

  return (
    <div className="flex flex-col gap-3">
      <div className="flex flex-wrap items-center gap-3">
        <SimpleSelect
          label="Which log"
          value={source}
          options={SOURCES}
          onChange={setSource}
        />
        <SimpleSelect
          label="Which lines"
          value={level}
          options={LEVEL_OPTIONS}
          onChange={setLevel}
        />
        <Input
          aria-label="Search the log"
          placeholder="Search…"
          value={query}
          onChange={(event) => setQuery(event.target.value)}
          className="h-8 w-56"
        />
        <Button
          variant={follow ? "default" : "outline"}
          size="sm"
          onClick={() => setFollow((value) => !value)}
          aria-pressed={follow}
        >
          {follow ? "Following" : "Paused"}
        </Button>
        <Button variant="outline" size="sm" onClick={restart}>
          Clear view
        </Button>
        <Button variant="outline" size="sm" onClick={copy}>
          {copied ? "Copied" : "Copy"}
        </Button>
        <span className="text-xs text-muted-foreground">
          {formatNumber(lines.length)} lines. Keys, passwords and email
          addresses are hidden. Read only.
        </span>
      </div>

      {tooBig && (
        <p className="border-l-2 border-warning bg-chip-warning-bg px-3 py-2 text-sm text-chip-warning-fg">
          This log file is over 50 MB. Ask IT to archive it.
        </p>
      )}
      {error && (
        <p
          className="border-l-2 border-destructive bg-destructive/5 px-3 py-2 text-sm text-destructive"
          role="alert"
        >
          Could not read the log: {error}
        </p>
      )}

      <div
        ref={(element) => {
          box.current = element;
        }}
        onScroll={onScroll}
        className="h-[60vh] overflow-auto border border-border bg-card p-3 font-mono text-xs leading-5"
        role="log"
        aria-label="Log lines"
      >
        {missing ? (
          <p className="text-muted-foreground">
            There is no log file yet. Locally, set LOG_TO_FILE=true in
            backend\.env and restart the {source === "api" ? "API" : "worker"}:
            it then writes logs\{source}.log by itself.
          </p>
        ) : lines.length === 0 ? (
          <p className="text-muted-foreground">Nothing to show.</p>
        ) : (
          lines.map((line, index) => (
            <div
              key={index}
              className={cn(
                "whitespace-pre-wrap break-all",
                LEVEL_CLASS[line.level],
              )}
            >
              {line.text}
            </div>
          ))
        )}
      </div>
    </div>
  );
}
