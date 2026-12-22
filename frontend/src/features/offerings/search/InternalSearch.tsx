import { Check, Circle, Loader2, Search, Send } from "lucide-react";
import { useEffect, useState, type FormEvent } from "react";
import { useNavigate } from "react-router-dom";

import { ApiError } from "@/api/client";
import type { BusinessUnit } from "@/api/types";
import { useAuth } from "@/auth/AuthProvider";
import { ACTIONS } from "@/auth/types";
import { FormSection } from "@/components/FormSection";
import {
  ListeningBar,
  MicButton,
  SpeechError,
} from "@/components/VoiceControls";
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
import { useVoiceField } from "@/lib/speech/useVoiceField";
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
  // A microphone in each box. Spoken words fill the box as they are recognised; a pause never
  // searches. The words go through the same request as typed ones only when the person submits.
  // No model is called for the speech itself.
  const voice = useVoiceField({
    value: question,
    setValue: setQuestion,
    onSubmit: (text) => void ask(undefined, text),
  });
  const followVoice = useVoiceField({
    value: followUp,
    setValue: setFollowUp,
    onSubmit: (text) => void askNext(text),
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
    // Submitted while still listening: stop, and search the words as they end up.
    if (voice.submitWhileListening()) return;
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
          if (!open) {
            voice.abort();
            followVoice.abort();
          }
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
                  voice.supported
                    ? "Type or speak a market, a technology or a kind of customer, for example: Salesforce in Indian insurance companies"
                    : "A market, a technology or a kind of customer, for example: Salesforce in Indian insurance companies"
                }
                maxLength={500}
                className={cn("h-11 pl-9", voice.supported && "pr-11")}
              />
              {voice.supported && (
                <MicButton
                  listening={voice.listening}
                  disabled={!!asking || followVoice.listening}
                  label="Speak your question"
                  onClick={voice.toggle}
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
          {voice.listening && (
            <ListeningBar
              prompt="Speak your question"
              submitLabel="Search"
              onSubmit={() => voice.finish(true)}
              onStop={() => voice.finish(false)}
            />
          )}
          <SpeechError message={voice.error} />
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
                if (!followVoice.submitWhileListening()) void askNext(followUp);
              }}
              className="flex gap-2"
            >
              <div className="relative flex-1">
                <Input
                  value={followUp}
                  onChange={(e) => setFollowUp(e.target.value)}
                  placeholder={
                    voice.supported
                      ? "Type or speak a follow-up"
                      : "Ask a follow-up"
                  }
                  aria-label="Ask a follow-up"
                  maxLength={500}
                  className={cn(voice.supported && "pr-11")}
                />
                {voice.supported && (
                  <MicButton
                    listening={followVoice.listening}
                    disabled={voice.listening}
                    label="Speak a follow-up"
                    onClick={followVoice.toggle}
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
            {followVoice.listening && (
              <ListeningBar
                prompt="Speak your follow-up"
                submitLabel="Ask"
                onSubmit={() => followVoice.finish(true)}
                onStop={() => followVoice.finish(false)}
              />
            )}
            <SpeechError message={followVoice.error} />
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
