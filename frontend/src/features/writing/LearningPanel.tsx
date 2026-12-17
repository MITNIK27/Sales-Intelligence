import { useCallback, useEffect, useState } from "react";

import type {
  LearnedRule,
  Learning,
  LearningCadence,
  TeamLearner,
} from "@/api/types";
import { Checkbox } from "@/components/Checkbox";
import { Segmented } from "@/components/Segmented";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  acceptLearnedRule,
  editLearnedRule,
  getLearning,
  getTeamLearning,
  learnNow,
  removeLearnedRule,
  saveLearningSettings,
} from "@/features/writing/api";
import {
  CADENCE_LABEL,
  CADENCE_OPTIONS,
  monthLabel,
  nextRunText,
  percent,
  runText,
} from "@/features/writing/learning";
import { formatDate, timeAgo } from "@/lib/format";

const POLL_MS = 5000;

function RuleRow({
  rule,
  canAccept,
  onChanged,
}: {
  rule: LearnedRule;
  canAccept: boolean;
  onChanged: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [text, setText] = useState(rule.text);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function run(action: () => Promise<unknown>) {
    setBusy(true);
    setError(null);
    try {
      await action();
      setEditing(false);
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <li className="py-3">
      {editing ? (
        <div className="flex flex-wrap gap-2">
          <Input
            aria-label="Rule"
            className="min-w-64 flex-1"
            maxLength={200}
            value={text}
            onChange={(e) => setText(e.target.value)}
          />
          <Button
            size="sm"
            disabled={busy || text.trim().length < 3}
            onClick={() => void run(() => editLearnedRule(rule.id, text))}
          >
            Save
          </Button>
          <Button
            size="sm"
            variant="outline"
            disabled={busy}
            onClick={() => {
              setText(rule.text);
              setEditing(false);
            }}
          >
            Cancel
          </Button>
        </div>
      ) : (
        <div className="flex flex-wrap items-center gap-x-4 gap-y-2">
          <span className="min-w-0 flex-1 text-sm">{rule.text}</span>
          <span className="flex gap-2">
            {rule.status === "proposed" && (
              <Button
                size="sm"
                disabled={busy || !canAccept}
                onClick={() => void run(() => acceptLearnedRule(rule.id))}
              >
                Accept
              </Button>
            )}
            <Button
              size="sm"
              variant="outline"
              disabled={busy}
              onClick={() => setEditing(true)}
            >
              Edit
            </Button>
            <Button
              size="sm"
              variant="ghost"
              disabled={busy}
              onClick={() => void run(() => removeLearnedRule(rule.id))}
            >
              Remove
            </Button>
          </span>
        </div>
      )}
      {rule.text !== rule.original_text && (
        <p className="mt-1 text-xs text-muted-foreground">
          Suggested as: {rule.original_text}
        </p>
      )}
      {error && (
        <p role="alert" className="mt-1 text-sm text-destructive">
          {error}
        </p>
      )}
    </li>
  );
}

// "Learn from my edits": each person chooses whether their edits are read, and how often. Proposed
// rules are used only once they accept them. Sent emails the model picked as good examples can be
// added to their style.
export function LearningPanel({
  onUseExample,
}: {
  onUseExample: (text: string) => void;
}) {
  const [learning, setLearning] = useState<Learning | null>(null);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(() => {
    getLearning()
      .then((l) => {
        setLearning(l);
        setError(null);
      })
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Could not load."),
      );
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  // While a reading is waiting or running, look again every few seconds.
  useEffect(() => {
    if (!learning?.waiting) return;
    const timer = window.setTimeout(load, POLL_MS);
    return () => window.clearTimeout(timer);
  }, [learning, load]);

  async function save(change: {
    learn_from_edits?: boolean;
    cadence?: LearningCadence;
    share_for_training?: boolean;
  }) {
    if (!learning) return;
    setBusy(true);
    setError(null);
    try {
      setLearning(
        await saveLearningSettings({
          learn_from_edits: learning.learn_from_edits,
          cadence: learning.cadence,
          share_for_training: learning.share_for_training,
          ...change,
        }),
      );
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  async function runNow() {
    setBusy(true);
    setError(null);
    try {
      setLearning(await learnNow());
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not start.");
    } finally {
      setBusy(false);
    }
  }

  if (!learning) {
    return error ? (
      <p role="alert" className="mt-8 text-sm text-destructive">
        {error}
      </p>
    ) : null;
  }

  const proposed = learning.rules.filter((r) => r.status === "proposed");
  const accepted = learning.rules.filter((r) => r.status === "accepted");
  const canAccept = accepted.length < learning.max_accepted;
  const run = learning.latest_run;

  return (
    <section className="mt-8 border border-border bg-card p-6">
      <h2 className="text-xl font-bold">Learn from my edits</h2>
      <p className="mt-1 text-sm text-muted-foreground">
        Every email you send keeps what the AI wrote and what you sent. If you
        turn this on, your changes are read (by Google Gemini) and turned into
        short rules for you to accept. Nothing is used until you accept it.
      </p>

      <div className="mt-4 space-y-4">
        <label className="flex items-center gap-3 text-sm font-semibold">
          <Checkbox
            label="Learn from my edits"
            checked={learning.learn_from_edits}
            onChange={() =>
              void save({ learn_from_edits: !learning.learn_from_edits })
            }
          />
          Learn from my edits
        </label>
        <div>
          <span className="text-sm font-semibold">How often</span>
          <div className="mt-2">
            <Segmented
              label="How often"
              disabled={busy || !learning.learn_from_edits}
              options={CADENCE_OPTIONS.map((o) =>
                o.id === "every_5" ? { ...o, hint: "recommended" } : o,
              )}
              value={learning.cadence}
              onChange={(cadence) => void save({ cadence })}
            />
          </div>
        </div>
        <div className="flex flex-wrap items-center gap-3">
          <p className="text-sm">{nextRunText(learning)}</p>
          {learning.learn_from_edits && !learning.waiting && (
            <Button
              variant="action"
              size="sm"
              disabled={busy}
              onClick={() => void runNow()}
            >
              Learn now
            </Button>
          )}
        </div>
        <label className="flex items-start gap-3 text-sm">
          <Checkbox
            label="My sent emails may be used to improve the team's model later"
            checked={learning.share_for_training}
            onChange={() =>
              void save({ share_for_training: !learning.share_for_training })
            }
          />
          <span>
            My sent emails may be used later to improve a model for the whole
            team, with names removed.{" "}
            <span className="text-muted-foreground">
              Separate from the above, and not used for anything yet.
            </span>
          </span>
        </label>
        {error && (
          <p role="alert" className="text-sm text-destructive">
            {error}
          </p>
        )}
      </div>

      {run && (
        <div className="mt-6 border-t border-border pt-5">
          <p className="text-sm">
            {runText(run, proposed.length)}{" "}
            <span className="text-muted-foreground">
              ({timeAgo(run.created_at)})
            </span>
          </p>
          {run.checks.length > 0 && (
            <details className="mt-2 text-sm">
              <summary className="cursor-pointer text-muted-foreground">
                {run.checks.length} suggestion
                {run.checks.length === 1 ? " was" : "s were"} left out
              </summary>
              <ul className="mt-1 list-disc pl-6">
                {run.checks.map((c) => (
                  <li key={c}>{c}</li>
                ))}
              </ul>
            </details>
          )}
        </div>
      )}

      {proposed.length > 0 && (
        <div className="mt-5">
          <h3 className="font-bold">Learned from your edits</h3>
          {!canAccept && (
            <p className="text-sm text-muted-foreground">
              You use {learning.max_accepted} learned rules already. Remove one
              to accept another.
            </p>
          )}
          <ul className="divide-y divide-border">
            {proposed.map((rule) => (
              <RuleRow
                key={rule.id}
                rule={rule}
                canAccept={canAccept}
                onChanged={load}
              />
            ))}
          </ul>
        </div>
      )}

      {accepted.length > 0 && (
        <div className="mt-5">
          <h3 className="font-bold">Rules in use</h3>
          <p className="text-sm text-muted-foreground">
            Your emails follow these, together with your style.
          </p>
          <ul className="divide-y divide-border">
            {accepted.map((rule) => (
              <RuleRow
                key={rule.id}
                rule={rule}
                canAccept={canAccept}
                onChanged={load}
              />
            ))}
          </ul>
        </div>
      )}

      {learning.examples.length > 0 && (
        <div className="mt-5">
          <h3 className="font-bold">Emails that show how you write</h3>
          <p className="text-sm text-muted-foreground">
            Picked from what you sent. Adding one to your style starts a new
            version; names in it are found and shown to you first.
          </p>
          <div className="mt-2 grid gap-3 lg:grid-cols-2">
            {learning.examples.map((example) => (
              <article
                key={example.draft_id}
                className="border border-border bg-background p-4"
              >
                <pre className="whitespace-pre-wrap font-sans text-sm">
                  {example.body}
                </pre>
                <Button
                  size="sm"
                  variant="outline"
                  className="mt-3"
                  onClick={() =>
                    onUseExample(
                      example.subject
                        ? `Subject: ${example.subject}\n\n${example.body}`
                        : example.body,
                    )
                  }
                >
                  Use in my style
                </Button>
              </article>
            ))}
          </div>
        </div>
      )}

      {learning.trend.length > 0 && (
        <div className="mt-6">
          <h3 className="font-bold">How much you change each email</h3>
          <table className="mt-2 w-full max-w-md text-sm">
            <thead>
              <tr className="text-left text-xs uppercase tracking-wide text-muted-foreground">
                <th className="py-1 font-semibold">Month</th>
                <th className="py-1 text-right font-semibold">Emails sent</th>
                <th className="py-1 text-right font-semibold">
                  Changed on average
                </th>
              </tr>
            </thead>
            <tbody>
              {learning.trend.map((m) => (
                <tr key={m.month} className="border-t border-border">
                  <td className="py-1.5">{monthLabel(m.month)}</td>
                  <td className="py-1.5 text-right tabular-nums">{m.emails}</td>
                  <td className="py-1.5 text-right tabular-nums">
                    {percent(m.average_share)}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      )}
    </section>
  );
}

// For managers and admins: who learns from their edits, and how often. They cannot change it.
export function TeamLearning() {
  const [team, setTeam] = useState<TeamLearner[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  useEffect(() => {
    getTeamLearning()
      .then(setTeam)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "Could not load."),
      );
  }, []);

  return (
    <section className="mt-8">
      <h2 className="text-xl font-bold">Who learns from their edits</h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Each person turns this on for themselves; it cannot be turned on for
        someone else.
      </p>
      {error ? (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      ) : !team ? null : team.length === 0 ? (
        <p className="text-sm text-muted-foreground">Nobody has it on yet.</p>
      ) : (
        <table className="w-full max-w-2xl border border-border bg-card text-sm">
          <thead>
            <tr className="text-left text-xs uppercase tracking-wide text-muted-foreground">
              <th className="px-4 py-2 font-semibold">Person</th>
              <th className="px-4 py-2 font-semibold">How often</th>
              <th className="px-4 py-2 font-semibold">Last read</th>
            </tr>
          </thead>
          <tbody>
            {team.map((t) => (
              <tr key={t.user_id} className="border-t border-border">
                <td className="px-4 py-2">{t.name}</td>
                <td className="px-4 py-2">{CADENCE_LABEL[t.cadence]}</td>
                <td className="px-4 py-2">
                  {t.last_run_at ? formatDate(t.last_run_at) : "Not yet"}
                </td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
    </section>
  );
}
