import {
  ArrowLeft,
  ChevronRight,
  PenLine,
  UsersRound,
  Wand2,
  type LucideIcon,
} from "lucide-react";
import { useCallback, useEffect, useState } from "react";

import type {
  BuiltInStyle,
  WritingStyleScope,
  WritingStyles,
} from "@/api/types";
import { useAuth } from "@/auth/AuthProvider";
import { ACTIONS } from "@/auth/types";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { PageHeader } from "@/components/PageHeader";
import { Tabs } from "@/components/Tabs";
import { Button } from "@/components/ui/button";
import {
  getBuiltInStyle,
  listWritingStyles,
  restoreWritingStyle,
} from "@/features/writing/api";
import { BuiltInStyleView } from "@/features/writing/BuiltInStyleView";
import { LearningPanel, TeamLearning } from "@/features/writing/LearningPanel";
import { StyleForm } from "@/features/writing/StyleForm";
import {
  StyleProfileView,
  StyleProposalReview,
} from "@/features/writing/StyleProfileView";
import { StylePrecedence } from "@/features/writing/StylePrecedence";
import {
  STATUS_LABEL,
  currentOf,
  emptyForm,
  formFrom,
  formFromBuiltIn,
  inUseText,
  proposalOf,
  versionNote,
  withExample,
} from "@/features/writing/writingStyle";
import { formatDate } from "@/lib/format";
import { cn } from "@/lib/utils";

// Every version, newest first. An earlier approved version can be used again; it is copied as a new
// version, so the list always reads in order.
function VersionHistory({
  styles,
  onRestored,
}: {
  styles: WritingStyles;
  onRestored: () => void;
}) {
  const [open, setOpen] = useState<string | null>(null);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const current = currentOf(styles.versions);

  async function restore(id: string) {
    setBusy(id);
    setError(null);
    try {
      await restoreWritingStyle(id);
      onRestored();
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not use it again.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="mt-8">
      <h2 className="text-xl font-bold">Versions</h2>
      <p className="mb-3 text-sm text-muted-foreground">
        Every version is kept. The newest approved one is used.
      </p>
      {error && (
        <p role="alert" className="mb-2 text-sm text-destructive">
          {error}
        </p>
      )}
      <ul className="divide-y divide-border border border-border bg-card">
        {styles.versions.map((v) => (
          <li key={v.id} className="p-4">
            <div className="flex flex-wrap items-center gap-x-4 gap-y-1">
              <span className="font-semibold">Version {v.version}</span>
              <span
                className={cn(
                  "px-2 py-0.5 text-xs font-semibold",
                  v.id === current?.id
                    ? "bg-accent text-primary-text"
                    : "bg-muted text-muted-foreground",
                )}
              >
                {v.id === current?.id ? "In use" : STATUS_LABEL[v.status]}
              </span>
              <span className="text-sm text-muted-foreground">
                {formatDate(v.created_at)} · {versionNote(v)}
              </span>
              <span className="ml-auto flex gap-2">
                <Button
                  size="sm"
                  variant="ghost"
                  aria-expanded={open === v.id}
                  onClick={() => setOpen(open === v.id ? null : v.id)}
                >
                  {open === v.id ? "Hide" : "View"}
                </Button>
                {styles.can_edit &&
                  v.status === "approved" &&
                  v.id !== current?.id && (
                    <Button
                      size="sm"
                      variant="outline"
                      disabled={busy !== null}
                      onClick={() => void restore(v.id)}
                    >
                      {busy === v.id ? "Restoring…" : "Use this again"}
                    </Button>
                  )}
              </span>
            </div>
            {open === v.id && (
              <div className="mt-4">
                <StyleProfileView profile={v} />
              </div>
            )}
          </li>
        ))}
      </ul>
    </section>
  );
}

// The tabs and what is under them. Starting, going back or finishing moves here, not to the top of
// the page, so the person stays where they were working.
const WORKSPACE_ID = "style-workspace";

function showWorkspace() {
  document.getElementById(WORKSPACE_ID)?.scrollIntoView({ block: "start" });
}

// Where a new version starts from: what is in use now, today's built-in style, or a blank page.
type StartFrom = "current" | "built_in" | "blank";

function StartChoice({
  icon: Icon,
  title,
  text,
  recommended,
  onClick,
}: {
  icon: LucideIcon;
  title: string;
  text: string;
  recommended?: boolean;
  onClick: () => void;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      className="group flex w-full items-center gap-4 border border-border bg-card px-4 py-3 text-left transition-colors hover:border-primary focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-ring"
    >
      <span
        aria-hidden="true"
        className="grid size-10 shrink-0 place-items-center bg-accent text-primary-text"
      >
        <Icon className="size-5" />
      </span>
      <span className="min-w-0 flex-1">
        <span className="flex flex-wrap items-center gap-2 font-semibold group-hover:text-primary-text">
          {title}
          {recommended && (
            <span className="bg-muted px-2 py-0.5 text-xs font-semibold text-muted-foreground">
              Suggested
            </span>
          )}
        </span>
        <span className="block text-sm text-muted-foreground">{text}</span>
      </span>
      <ChevronRight
        className="size-5 shrink-0 text-muted-foreground group-hover:text-primary-text"
        aria-hidden="true"
      />
    </button>
  );
}

function ScopeView({
  scope,
  styles,
  team,
  builtIn,
  reload,
}: {
  scope: WritingStyleScope;
  styles: WritingStyles;
  team: WritingStyles | null;
  builtIn: BuiltInStyle | null;
  reload: () => void;
}) {
  const [start, setStart] = useState<StartFrom | null>(null);
  // A sent email the person chose, from "Learn from my edits", to add to their examples.
  const [seed, setSeed] = useState<string | null>(null);
  const [showBuiltIn, setShowBuiltIn] = useState(false);
  const proposal = proposalOf(styles.versions);
  const current = currentOf(styles.versions);
  const teamCurrent = scope === "mine" ? currentOf(team?.versions ?? []) : null;
  const empty = styles.versions.length === 0;

  function begin(from: StartFrom) {
    setStart(from);
    showWorkspace();
  }

  function back() {
    setStart(null);
    setSeed(null);
    showWorkspace();
  }

  const startLabel =
    start === "built_in"
      ? "the built-in style"
      : start === "blank"
        ? "a blank page"
        : current
          ? `version ${current.version} of ${scope === "team" ? "the team default" : "your style"}`
          : teamCurrent
            ? `version ${teamCurrent.version} of the team default`
            : "a blank page";
  const backLabel = empty
    ? "Back to the choices"
    : scope === "team"
      ? "Back to the team default"
      : "Back to my style";

  const initial =
    start === "built_in" && builtIn
      ? formFromBuiltIn(builtIn)
      : start === "blank"
        ? emptyForm()
        : // What is in use: one's own, else the team's.
          formFrom(current ?? teamCurrent);

  const form = (
    <StyleForm
      scope={scope}
      initial={withExample(initial, seed)}
      onProposed={() => {
        back();
        reload();
      }}
      onCancel={back}
    />
  );

  const builtInActions =
    styles.can_edit && builtIn ? (
      <>
        <Button onClick={() => begin("built_in")}>
          <Wand2 className="size-4" aria-hidden="true" />
          Start from the built-in style
        </Button>
        <Button variant="outline" onClick={() => begin("blank")}>
          Start from a blank page
        </Button>
      </>
    ) : undefined;

  if (start && styles.can_edit) {
    return (
      <div key={`${start}-${seed ?? ""}`}>
        <div className="mb-6 flex flex-wrap items-center justify-between gap-3 border border-border bg-card px-5 py-3">
          <div className="text-sm">
            <p>
              Starting from <strong>{startLabel}</strong>
            </p>
            {start === "built_in" && (
              <p className="mt-0.5 text-muted-foreground">
                Add the sign-off
                {scope === "team" ? " the team uses" : " you use"} and change
                anything you like. Nothing is used until it is approved.
              </p>
            )}
          </div>
          <Button variant="outline" size="sm" onClick={back}>
            <ArrowLeft className="size-4" aria-hidden="true" />
            {backLabel}
          </Button>
        </div>
        {form}
      </div>
    );
  }

  return (
    <div className="space-y-8">
      {empty ? (
        scope === "team" ? (
          builtIn ? (
            <>
              <p className="border border-border bg-card px-4 py-3 text-sm">
                No team default has been approved, so everyone without a style
                of their own gets the built-in style below.
                {!styles.can_edit &&
                  " Only a manager or an admin can set the team default."}
              </p>
              <BuiltInStyleView style={builtIn} actions={builtInActions} />
            </>
          ) : (
            <EmptyState
              icon={PenLine}
              title="No team default yet"
              description="Emails follow the built-in style."
            />
          )
        ) : (
          <section
            aria-labelledby="start-title"
            className="border border-border bg-card p-6"
          >
            <h2 id="start-title" className="text-lg font-bold">
              Set up your style
            </h2>
            <p className="mb-5 mt-1 text-sm text-muted-foreground">
              Pick a starting point. You can change everything, and nothing is
              used until you approve it.
            </p>
            <div className="grid gap-3">
              {teamCurrent && (
                <StartChoice
                  icon={UsersRound}
                  title="Start from the team default"
                  text={`Version ${teamCurrent.version} of the team's style, to make your own.`}
                  recommended
                  onClick={() => begin("current")}
                />
              )}
              {builtIn && (
                <StartChoice
                  icon={Wand2}
                  title="Start from the built-in style"
                  text="The rules your emails follow today."
                  recommended={!teamCurrent}
                  onClick={() => begin("built_in")}
                />
              )}
              <StartChoice
                icon={PenLine}
                title="Start from a blank page"
                text="Describe how you write and paste a few of your own emails."
                onClick={() => begin("blank")}
              />
            </div>
          </section>
        )
      ) : (
        <div className="space-y-6">
          {proposal && (
            <StyleProposalReview
              profile={proposal}
              canEdit={styles.can_edit}
              onChanged={reload}
            />
          )}
          {current && (
            <section className="border border-border bg-card">
              <div className="flex flex-wrap items-center justify-between gap-3 border-b border-border px-6 py-4">
                <div className="flex items-center gap-3">
                  <span className="bg-primary px-2 py-0.5 text-xs font-semibold text-primary-foreground">
                    In use
                  </span>
                  <h2 className="text-lg font-bold">
                    Version {current.version}
                  </h2>
                </div>
                {styles.can_edit && !proposal && (
                  <Button variant="action" onClick={() => begin("current")}>
                    Start again
                  </Button>
                )}
              </div>
              <div className="p-6">
                <StyleProfileView profile={current} />
              </div>
            </section>
          )}
          {!current && !proposal && styles.can_edit && (
            <Button variant="action" onClick={() => begin("current")}>
              Start again
            </Button>
          )}
          <VersionHistory styles={styles} onRestored={reload} />
          {builtIn && (
            <div>
              <Button
                variant="ghost"
                aria-expanded={showBuiltIn}
                onClick={() => setShowBuiltIn(!showBuiltIn)}
              >
                {showBuiltIn
                  ? "Hide the built-in style"
                  : "Compare with the built-in style"}
              </Button>
              {showBuiltIn && (
                <div className="mt-3">
                  <BuiltInStyleView style={builtIn} />
                </div>
              )}
            </div>
          )}
        </div>
      )}
      {scope === "mine" && (
        <LearningPanel
          onUseExample={(text) => {
            setSeed(text);
            begin("current");
          }}
        />
      )}
      {scope === "team" && styles.can_edit && <TeamLearning />}
    </div>
  );
}

// "My writing style": each person teaches the drafts how they write, and managers set the team's
// default. A style is proposed by the model from what they wrote and used only once they approve it.
export function WritingStylePage() {
  const { can } = useAuth();
  const managesTeam = can(ACTIONS.writingDefaultsManage);
  const [scope, setScope] = useState<WritingStyleScope>("mine");
  const [mine, setMine] = useState<WritingStyles | null>(null);
  const [team, setTeam] = useState<WritingStyles | null>(null);
  const [builtIn, setBuiltIn] = useState<BuiltInStyle | null>(null);
  const [error, setError] = useState<string | null>(null);

  // Read once: it changes only when the prompt does. Without it the page still works; the
  // built-in style is just not shown.
  useEffect(() => {
    getBuiltInStyle()
      .then(setBuiltIn)
      .catch(() => setBuiltIn(null));
  }, []);

  const load = useCallback(() => {
    setError(null);
    Promise.all([listWritingStyles("mine"), listWritingStyles("team")])
      .then(([m, t]) => {
        setMine(m);
        setTeam(t);
      })
      .catch((err) =>
        setError(
          err instanceof Error ? err.message : "Could not load your style.",
        ),
      );
  }, []);

  useEffect(() => {
    load();
  }, [load]);

  const styles = scope === "mine" ? mine : team;
  return (
    <div className="mx-auto w-full max-w-[1320px]">
      <PageHeader
        title="My writing style"
        description="Teach Sales Intelligence how you write. Emails follow your approved style; facts still come only from the pitch."
      />
      {mine && (
        <section
          aria-labelledby="which-style"
          className="mb-6 flex flex-wrap items-center justify-between gap-4 border border-border bg-card px-5 py-4"
        >
          <div>
            <h2 id="which-style" className="font-bold">
              Which style writes your emails
            </h2>
            <p className="text-sm text-muted-foreground">
              {inUseText(mine, team)}
            </p>
          </div>
          <StylePrecedence inUse={mine.in_use} compact />
        </section>
      )}
      <div id={WORKSPACE_ID} className="scroll-mt-4">
        {managesTeam && (
          <Tabs
            label="Whose style"
            active={scope}
            onChange={setScope}
            tabs={[
              { id: "mine", label: "My style" },
              { id: "team", label: "Team default" },
            ]}
          />
        )}
        {error ? (
          <ErrorState message={error} onRetry={load} />
        ) : !styles ? (
          <p className="text-sm text-muted-foreground">Loading…</p>
        ) : (
          <ScopeView
            key={scope}
            scope={scope}
            styles={styles}
            team={team}
            builtIn={builtIn}
            reload={load}
          />
        )}
      </div>
    </div>
  );
}
