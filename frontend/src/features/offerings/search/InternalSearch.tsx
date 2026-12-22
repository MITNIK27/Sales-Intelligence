import { Check, Circle, Loader2, Mic, Search, Send } from "lucide-react";
import { useEffect, useRef, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError } from "@/api/client";
import type { BusinessUnit } from "@/api/types";
import { useAuth } from "@/auth/AuthProvider";
import { ACTIONS } from "@/auth/types";
import { FormSection } from "@/components/FormSection";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  BUSINESS_UNITS,
  BUSINESS_UNIT_LABEL,
} from "@/features/drive/driveLabels";
import {
  askFollowUp,
  askSearch,
  getSearch,
  type SearchThread,
} from "@/features/offerings/search/api";
import { AnswerTurn } from "@/features/offerings/search/AnswerTurn";
import {
  SEARCH_STEPS,
  searchStep,
} from "@/features/offerings/search/answerText";
import { SearchHistory } from "@/features/offerings/search/SearchHistory";
import {
  tidySpeech,
  worthSearching,
} from "@/features/offerings/search/speechText";
import { useSpeech } from "@/features/offerings/search/useSpeech";
import { formatDateTime } from "@/lib/format";
import { usePersistentState } from "@/lib/usePersistentState";
import { cn } from "@/lib/utils";

const EXAMPLES = [
  "Salesforce in Indian insurance companies",
  "ServiceNow for banks in the Middle East",
  "AI-led engineering for retailers in the US",
];

function Waiting({ question, seconds }: { question: string; seconds: number }) {
  const current = searchStep(seconds);
  return (
    <div className="border border-border bg-card p-5" aria-live="polite">
      <p className="mb-3 text-base font-semibold">{question}</p>
      <ol className="flex flex-col gap-2">
        {SEARCH_STEPS.map((label, index) => (
          <li
            key={label}
            className={cn(
              "flex items-center gap-2 text-sm",
              index > current ? "text-muted-foreground" : "text-foreground",
            )}
          >
            {index < current ? (
              <Check
                className="size-4 text-chip-success-fg"
                aria-hidden="true"
              />
            ) : index === current ? (
              <Loader2
                className="size-4 animate-spin text-primary"
                aria-hidden="true"
              />
            ) : (
              <Circle className="size-4" aria-hidden="true" />
            )}
            {label}
          </li>
        ))}
      </ol>
      <p className="mt-3 text-xs text-muted-foreground">
        This usually takes 10 to 30 seconds.{" "}
        {seconds > 0 && `${seconds}s so far.`}
      </p>
    </div>
  );
}

function AreaPill({
  label,
  selected,
  onClick,
}: {
  label: string;
  selected: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      aria-pressed={selected}
      className={cn(
        "border px-2.5 py-0.5",
        selected
          ? "border-primary bg-primary text-primary-foreground"
          : "border-border text-muted-foreground hover:border-primary hover:text-foreground",
      )}
    >
      {label}
    </button>
  );
}

const SPEECH_NOTE =
  "Speech is turned into text by your browser; only the text is searched.";

// The microphone inside a question box. Shown only where the browser can turn speech into text.
function MicButton({
  listening,
  disabled,
  label,
  onClick,
}: {
  listening: boolean;
  disabled: boolean;
  label: string;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={listening}
      aria-label={listening ? "Stop listening" : label}
      title={listening ? "Stop listening" : `${label}. ${SPEECH_NOTE}`}
      className={cn(
        "absolute right-1.5 top-1/2 flex size-8 -translate-y-1/2 items-center justify-center border text-muted-foreground hover:text-foreground disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
        listening
          ? "border-primary bg-primary text-primary-foreground hover:text-primary-foreground"
          : "border-transparent hover:border-border",
      )}
    >
      <Mic className="size-4" aria-hidden="true" />
    </button>
  );
}

// While listening: what is happening, and the two ways to end it.
function Listening({
  onSearch,
  onStop,
}: {
  onSearch: () => void;
  onStop: () => void;
}) {
  return (
    <div
      className="flex flex-wrap items-center gap-2 border border-border bg-secondary/40 px-3 py-2 text-sm"
      aria-live="polite"
    >
      <span
        className="size-2 shrink-0 animate-pulse bg-primary motion-reduce:animate-none"
        aria-hidden="true"
      />
      <span className="flex-1">
        Listening. Speak your question, then press Search when it is right.
        Pauses are fine.
      </span>
      <Button type="button" size="xs" onClick={onSearch}>
        Search
      </Button>
      <Button type="button" size="xs" variant="ghost" onClick={onStop}>
        Stop
      </Button>
    </div>
  );
}

// Spoken words added after what was already typed.
function joinSpoken(before: string, spoken: string): string {
  return [before, spoken.trim()].filter(Boolean).join(" ");
}

function message(err: unknown): string {
  return err instanceof Error ? err.message : "That did not work. Try again.";
}

// The search at the top of Our Offerings: ask about a market, a technology or a kind of customer
// and get an answer written only from our documents and offerings, with every claim cited. Ask
// follow-ups in the same conversation, then go on to Market Discovery or Quick Check. The open
// conversation is remembered, so leaving the page and coming back keeps it.
export function InternalSearch() {
  const { can } = useAuth();
  const navigate = useNavigate();
  const [threadId, setThreadId] = usePersistentState<string | null>(
    "offerings.search.thread",
    null,
  );
  const [thread, setThread] = useState<SearchThread | null>(null);
  const [question, setQuestion] = useState("");
  const [followUp, setFollowUp] = useState("");
  const [units, setUnits] = useState<BusinessUnit[]>([]);
  const [asking, setAsking] = useState<string | null>(null);
  const [seconds, setSeconds] = useState(0);
  const [error, setError] = useState<string | null>(null);
  const [historyVersion, setHistoryVersion] = useState(0);
  // Opened from the list of earlier searches: shown with its date and an "Ask again".
  const [reopened, setReopened] = useState(false);
  // Which box the microphone is filling: the question, or the follow-up.
  const voiceTarget = useRef<"question" | "follow">("question");
  // What was already in the box when the microphone was pressed: spoken words are added after it.
  const voiceBase = useRef("");
  // Spoken words fill the box as they are recognised. A pause never searches: the words stay in
  // the box until the person submits (Search in the listening bar, or the box's own button), then
  // they go through the same request as typed ones. No model is called for the speech itself.
  const speech = useSpeech({
    onText: (text) => {
      const joined = joinSpoken(voiceBase.current, text);
      if (voiceTarget.current === "question") setQuestion(joined);
      else setFollowUp(joined);
    },
    onFinished: (text, search) => {
      const joined = joinSpoken(voiceBase.current, tidySpeech(text));
      const follow = voiceTarget.current === "follow";
      if (follow) setFollowUp(joined);
      else setQuestion(joined);
      if (!search || !worthSearching(joined)) return;
      if (follow) void askNext(joined);
      else void ask(undefined, joined);
    },
  });

  // Bring back the conversation that was open, if it is still there.
  useEffect(() => {
    if (!threadId || thread) return;
    let cancelled = false;
    getSearch(threadId)
      .then((found) => {
        if (!cancelled) setThread(found);
      })
      .catch(() => {
        if (!cancelled) setThreadId(null);
      });
    return () => {
      cancelled = true;
    };
    // Only on arrival: later changes come from asking or opening.
  }, []);

  useEffect(() => {
    if (!asking) return;
    setSeconds(0);
    const timer = window.setInterval(() => setSeconds((s) => s + 1), 1000);
    return () => window.clearInterval(timer);
  }, [asking]);

  if (!can(ACTIONS.knowledgeSearch)) return null;

  async function run(text: string, start: () => Promise<SearchThread>) {
    setError(null);
    setAsking(text);
    window.requestAnimationFrame(() =>
      window.document
        .getElementById("offerings-search-end")
        ?.scrollIntoView({ behavior: "smooth", block: "nearest" }),
    );
    try {
      const next = await start();
      setThread(next);
      setThreadId(next.id);
      setReopened(false);
      setHistoryVersion((v) => v + 1);
      return true;
    } catch (err) {
      setError(
        err instanceof ApiError && err.status === 429
          ? err.message
          : message(err),
      );
      return false;
    } finally {
      setAsking(null);
    }
  }

  async function ask(event?: FormEvent, text = question) {
    event?.preventDefault();
    if (speech.listening) {
      // Submitted while still listening: stop, and search the words as they end up.
      speech.finish(true);
      return;
    }
    const q = text.trim();
    if (!q || asking) return;
    if (await run(q, () => askSearch(q, units))) setQuestion("");
  }

  async function askNext(text: string) {
    const q = text.trim();
    if (!q || asking || !thread) return;
    if (await run(q, () => askFollowUp(thread.id, q))) setFollowUp("");
  }

  async function open(id: string) {
    setError(null);
    try {
      const found = await getSearch(id);
      setThread(found);
      setThreadId(found.id);
      setReopened(true);
      window.document
        .getElementById("offerings-search")
        ?.scrollIntoView({ behavior: "smooth", block: "start" });
    } catch (err) {
      setError(message(err));
    }
  }

  function startOver() {
    setThread(null);
    setThreadId(null);
    setReopened(false);
    setError(null);
    setFollowUp("");
  }

  function listen(target: "question" | "follow") {
    if (speech.listening) {
      speech.finish(false);
      return;
    }
    voiceTarget.current = target;
    voiceBase.current = (target === "question" ? question : followUp).trim();
    setError(null);
    speech.start();
  }

  function toggleUnit(unit: BusinessUnit) {
    setUnits((current) =>
      current.includes(unit)
        ? current.filter((u) => u !== unit)
        : [...current, unit],
    );
  }

  const turns = thread?.turns ?? [];
  const latest = turns[turns.length - 1];
  const earlier = reopened && !!thread;

  return (
    <section
      id="offerings-search"
      className="mb-8"
      aria-label="Search our offerings"
    >
      <FormSection
        icon={Search}
        title="Ask what we can offer"
        description="Answers come only from our documents and offerings, and every claim links to its source."
        collapsible
        onToggle={(open) => {
          if (!open) speech.abort();
        }}
        closedSummary={
          thread
            ? `Open search: ${thread.title}`
            : "Closed. Open it to ask a question."
        }
      >
        <form onSubmit={(e) => void ask(e)} className="flex flex-col gap-3">
          <label htmlFor="offerings-question" className="sr-only">
            Your question
          </label>
          <div className="flex flex-col gap-2 sm:flex-row">
            <div className="relative flex-1">
              <Search
                className="absolute left-3 top-1/2 size-4 -translate-y-1/2 text-muted-foreground"
                aria-hidden="true"
              />
              <Input
                id="offerings-question"
                value={question}
                onChange={(e) => setQuestion(e.target.value)}
                placeholder={
                  speech.supported
                    ? "Type or speak a market, a technology or a kind of customer, for example: Salesforce in Indian insurance companies"
                    : "A market, a technology or a kind of customer, for example: Salesforce in Indian insurance companies"
                }
                maxLength={500}
                className={cn("h-11 pl-9", speech.supported && "pr-11")}
              />
              {speech.supported && (
                <MicButton
                  listening={
                    speech.listening && voiceTarget.current === "question"
                  }
                  disabled={
                    !!asking ||
                    (speech.listening && voiceTarget.current !== "question")
                  }
                  label="Speak your question"
                  onClick={() => listen("question")}
                />
              )}
            </div>
            <Button
              type="submit"
              className="h-11 sm:w-28"
              disabled={!question.trim() || !!asking}
            >
              {asking && !thread ? "Searching…" : "Search"}
            </Button>
          </div>
          {speech.listening && voiceTarget.current === "question" && (
            <Listening
              onSearch={() => speech.finish(true)}
              onStop={() => speech.finish(false)}
            />
          )}
          {speech.error && voiceTarget.current === "question" && (
            <p className="text-sm text-destructive" role="alert">
              {speech.error}
            </p>
          )}
          <div className="flex flex-wrap items-center gap-1.5 text-sm">
            <span className="mr-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
              Areas
            </span>
            <AreaPill
              label="All"
              selected={units.length === 0}
              onClick={() => setUnits([])}
            />
            {BUSINESS_UNITS.map((unit) => (
              <AreaPill
                key={unit}
                label={BUSINESS_UNIT_LABEL[unit]}
                selected={units.includes(unit)}
                onClick={() => toggleUnit(unit)}
              />
            ))}
          </div>
          {units.length > 0 && (
            <p className="text-xs text-muted-foreground">
              Only documents in the chosen areas are read, plus documents with
              no area.
            </p>
          )}
          {!thread && !asking && (
            <div className="flex flex-wrap items-center gap-1.5 border-t border-border pt-3">
              <span className="mr-1 text-xs font-medium uppercase tracking-wide text-muted-foreground">
                Try
              </span>
              {EXAMPLES.map((example) => (
                <button
                  key={example}
                  type="button"
                  onClick={() => {
                    setQuestion(example);
                    void ask(undefined, example);
                  }}
                  className="border border-border bg-secondary/40 px-2.5 py-1 text-sm text-foreground hover:border-primary"
                >
                  {example}
                </button>
              ))}
            </div>
          )}
        </form>

        {error && (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        )}

        {thread && (
          <div className="flex flex-col gap-4 border-t border-border pt-4">
            <div className="flex flex-wrap items-center justify-between gap-2 text-sm">
              <span className="text-muted-foreground">
                {earlier
                  ? `An earlier search, from ${formatDateTime(thread.created_at)}. The answers are shown as they were given.`
                  : thread.business_units.length > 0
                    ? `Areas: ${thread.business_units.map((u) => BUSINESS_UNIT_LABEL[u]).join(", ")}`
                    : "All areas"}
              </span>
              <div className="flex items-center gap-2">
                {earlier && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    disabled={!!asking}
                    onClick={() => {
                      const first = turns[0]?.question ?? thread.title;
                      setUnits(thread.business_units);
                      void run(first, () =>
                        askSearch(first, thread.business_units),
                      );
                    }}
                  >
                    Ask again
                  </Button>
                )}
                <Button
                  type="button"
                  size="sm"
                  variant="ghost"
                  onClick={startOver}
                >
                  New search
                </Button>
              </div>
            </div>
            {turns.map((turn) => (
              <AnswerTurn
                key={turn.id}
                turn={turn}
                latest={turn.id === latest?.id && !asking}
                busy={!!asking}
                onFollowUp={(q) => void askNext(q)}
                onFindCompanies={(prompt) =>
                  navigate("/market-discovery", { state: { prompt } })
                }
                onCheckCompany={(focus) =>
                  navigate("/qualification/check", { state: { focus } })
                }
              />
            ))}
          </div>
        )}

        {asking && <Waiting question={asking} seconds={seconds} />}

        {thread && !asking && (
          <div className="flex flex-col gap-1.5">
            <form
              onSubmit={(e) => {
                e.preventDefault();
                if (speech.listening) speech.finish(true);
                else void askNext(followUp);
              }}
              className="flex gap-2"
            >
              <div className="relative flex-1">
                <Input
                  value={followUp}
                  onChange={(e) => setFollowUp(e.target.value)}
                  placeholder={
                    speech.supported
                      ? "Type or speak a follow-up"
                      : "Ask a follow-up"
                  }
                  aria-label="Ask a follow-up"
                  maxLength={500}
                  className={cn(speech.supported && "pr-11")}
                />
                {speech.supported && (
                  <MicButton
                    listening={
                      speech.listening && voiceTarget.current === "follow"
                    }
                    disabled={
                      speech.listening && voiceTarget.current !== "follow"
                    }
                    label="Speak a follow-up"
                    onClick={() => listen("follow")}
                  />
                )}
              </div>
              <Button
                type="submit"
                variant="outline"
                disabled={!followUp.trim()}
              >
                <Send className="size-4" aria-hidden="true" />
                Ask
              </Button>
            </form>
            {speech.listening && voiceTarget.current === "follow" && (
              <Listening
                onSearch={() => speech.finish(true)}
                onStop={() => speech.finish(false)}
              />
            )}
            {speech.error && voiceTarget.current === "follow" && (
              <p className="text-sm text-destructive" role="alert">
                {speech.error}
              </p>
            )}
            <p className="text-xs text-muted-foreground">
              {thread.questions_left} questions left today.
            </p>
          </div>
        )}
        <div id="offerings-search-end" />

        <SearchHistory
          version={historyVersion}
          openId={thread?.id ?? null}
          onOpen={(id) => void open(id)}
        />
      </FormSection>
    </section>
  );
}
