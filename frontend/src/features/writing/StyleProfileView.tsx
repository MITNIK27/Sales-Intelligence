import { AlertTriangle } from "lucide-react";
import { useState, type ReactNode } from "react";

import {
  DRAFT_TYPES,
  type DraftType,
  type StyleEdit,
  type StyleTemplate,
  type WritingProfile,
} from "@/api/types";
import { Segmented } from "@/components/Segmented";
import { SimpleSelect } from "@/components/SimpleSelect";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import { DRAFT_TYPE_LABELS } from "@/features/drafts/draftTypes";
import {
  approveWritingStyle,
  changeWritingStyle,
  discardWritingStyle,
  editWritingStyle,
} from "@/features/writing/api";
import {
  MAX_LINES,
  MIN_LINES,
  PLACEHOLDER_HELP,
  TONE_OPTIONS,
  draftTypesIn,
  splitLines,
  splitList,
} from "@/features/writing/writingStyle";

const TONE_LABEL = Object.fromEntries(TONE_OPTIONS.map((t) => [t.id, t.label]));

function List({ title, items }: { title: string; items: string[] }) {
  if (!items.length) return null;
  return (
    <div>
      <h4 className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        {title}
      </h4>
      <ul className="mt-1 list-disc space-y-1 pl-5 text-sm">
        {items.map((item) => (
          <li key={item}>{item}</li>
        ))}
      </ul>
    </div>
  );
}

// A style in plain words: the settings, the rules, and one card per kind of email with the same
// template filled with a made-up company, so the person reads it as an email.
export function StyleProfileView({ profile }: { profile: WritingProfile }) {
  const facts: [string, string][] = [
    ["Tone", TONE_LABEL[profile.tone] ?? profile.tone],
    ["Longest email", `${profile.max_lines} lines`],
    ["Greeting", profile.greeting],
    ["Sign-off", profile.sign_off],
    ["The ask", profile.preferred_ask],
    ["Writes to", profile.audience_roles.join(", ") || "Anyone"],
  ];
  return (
    <div className="space-y-5">
      <dl className="grid gap-x-8 gap-y-3 text-sm sm:grid-cols-3">
        {facts.map(([label, value]) => (
          <div key={label}>
            <dt className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
              {label}
            </dt>
            <dd className="mt-0.5 whitespace-pre-line">{value}</dd>
          </div>
        ))}
      </dl>
      <div className="grid gap-4 sm:grid-cols-3">
        <List title="Rules" items={profile.rules} />
        <List title="Phrases to use" items={profile.phrases_use} />
        <List title="Phrases to avoid" items={profile.phrases_avoid} />
      </div>
      <div className="grid gap-4 lg:grid-cols-2">
        {draftTypesIn(profile, DRAFT_TYPES).map((type) => {
          const t = profile.templates[type] as StyleTemplate;
          return (
            <article
              key={type}
              className="border border-border bg-background p-4"
            >
              <h4 className="font-bold">{DRAFT_TYPE_LABELS[type]}</h4>
              <p className="mt-2 text-sm">
                {t.opening} {t.body} {t.closing}
              </p>
              {profile.samples[type] && (
                <>
                  <p className="mt-3 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                    Example, for a made-up company
                  </p>
                  <pre className="mt-1 whitespace-pre-wrap border border-border bg-card p-3 font-sans text-sm">
                    {profile.samples[type]}
                  </pre>
                </>
              )}
            </article>
          );
        })}
      </div>
    </div>
  );
}

type Draft = {
  tone: WritingProfile["tone"];
  max_lines: number;
  greeting: string;
  sign_off: string;
  preferred_ask: string;
  roles: string;
  rules: string;
  phrases_use: string;
  phrases_avoid: string;
  templates: Partial<Record<DraftType, StyleTemplate>>;
};

function draftOf(p: WritingProfile): Draft {
  return {
    tone: p.tone,
    max_lines: p.max_lines,
    greeting: p.greeting,
    sign_off: p.sign_off,
    preferred_ask: p.preferred_ask,
    roles: p.audience_roles.join(", "),
    rules: p.rules.join("\n"),
    phrases_use: p.phrases_use.join("\n"),
    phrases_avoid: p.phrases_avoid.join("\n"),
    // A copy of each template, so editing never changes the version on screen.
    templates: Object.fromEntries(
      Object.entries(p.templates).map(([type, t]) => [type, { ...t }]),
    ),
  };
}

function editOf(d: Draft): StyleEdit {
  return {
    tone: d.tone,
    max_lines: d.max_lines,
    greeting: d.greeting.trim(),
    sign_off: d.sign_off.trim(),
    preferred_ask: d.preferred_ask.trim(),
    audience_roles: splitList(d.roles),
    rules: splitLines(d.rules),
    phrases_use: splitLines(d.phrases_use),
    phrases_avoid: splitLines(d.phrases_avoid),
    templates: d.templates,
  };
}

// Change a proposal by hand. The code checks it again on save.
function StyleEditor({
  profile,
  onSaved,
  onCancel,
}: {
  profile: WritingProfile;
  onSaved: (p: WritingProfile) => void;
  onCancel: () => void;
}) {
  const [d, setD] = useState<Draft>(() => draftOf(profile));
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);
  const set = <K extends keyof Draft>(key: K, value: Draft[K]) =>
    setD((x) => ({ ...x, [key]: value }));
  const setPart = (type: DraftType, part: keyof StyleTemplate, value: string) =>
    setD((x) => ({
      ...x,
      templates: {
        ...x.templates,
        [type]: { ...(x.templates[type] as StyleTemplate), [part]: value },
      },
    }));

  async function save() {
    setBusy(true);
    setError(null);
    try {
      onSaved(await editWritingStyle(profile.id, editOf(d)));
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not save.");
    } finally {
      setBusy(false);
    }
  }

  const label = "text-sm font-semibold";
  const field = (id: string, text: string, node: ReactNode) => (
    <div>
      <Label htmlFor={id} className={label}>
        {text}
      </Label>
      <div className="mt-1">{node}</div>
    </div>
  );
  return (
    <div className="space-y-5">
      <div className="grid gap-4 sm:grid-cols-2">
        <div>
          <span className={label}>Tone</span>
          <div className="mt-1">
            <Segmented
              label="Tone"
              options={TONE_OPTIONS}
              value={d.tone}
              onChange={(tone) => set("tone", tone)}
            />
          </div>
        </div>
        <div>
          <span className={label}>Longest email</span>
          <div className="mt-1 w-40">
            <SimpleSelect
              label="Longest email, in lines"
              value={String(d.max_lines)}
              onChange={(v) => set("max_lines", Number(v))}
              options={Array.from(
                { length: MAX_LINES - MIN_LINES + 1 },
                (_, i) => ({
                  value: String(MIN_LINES + i),
                  label: `${MIN_LINES + i} lines`,
                }),
              )}
            />
          </div>
        </div>
        {field(
          "edit-greeting",
          "Greeting",
          <Input
            id="edit-greeting"
            maxLength={80}
            value={d.greeting}
            onChange={(e) => set("greeting", e.target.value)}
          />,
        )}
        {field(
          "edit-ask",
          "The ask",
          <Input
            id="edit-ask"
            maxLength={200}
            value={d.preferred_ask}
            onChange={(e) => set("preferred_ask", e.target.value)}
          />,
        )}
        {field(
          "edit-sign-off",
          "Sign-off",
          <Textarea
            id="edit-sign-off"
            rows={2}
            maxLength={200}
            value={d.sign_off}
            onChange={(e) => set("sign_off", e.target.value)}
          />,
        )}
        {field(
          "edit-roles",
          "Writes to",
          <Textarea
            id="edit-roles"
            rows={2}
            value={d.roles}
            onChange={(e) => set("roles", e.target.value)}
          />,
        )}
      </div>
      <div className="grid gap-4 sm:grid-cols-3">
        {(
          [
            ["rules", "Rules, one per line"],
            ["phrases_use", "Phrases to use, one per line"],
            ["phrases_avoid", "Phrases to avoid, one per line"],
          ] as const
        ).map(([key, text]) =>
          field(
            `edit-${key}`,
            text,
            <Textarea
              id={`edit-${key}`}
              rows={5}
              value={d[key]}
              onChange={(e) => set(key, e.target.value)}
            />,
          ),
        )}
      </div>
      {draftTypesIn(profile, DRAFT_TYPES).map((type) => {
        const t = d.templates[type] as StyleTemplate;
        return (
          <fieldset key={type} className="space-y-3 border border-border p-4">
            <legend className="px-1 font-bold">
              {DRAFT_TYPE_LABELS[type]}
            </legend>
            <div className="grid gap-3 sm:grid-cols-3">
              {(["opening", "body", "closing"] as const).map((part) =>
                field(
                  `edit-${type}-${part}`,
                  part[0].toUpperCase() + part.slice(1),
                  <Textarea
                    id={`edit-${type}-${part}`}
                    rows={3}
                    maxLength={300}
                    value={t[part]}
                    onChange={(e) => setPart(type, part, e.target.value)}
                  />,
                ),
              )}
            </div>
            {field(
              `edit-${type}-skeleton`,
              "Shape of the email",
              <Textarea
                id={`edit-${type}-skeleton`}
                rows={7}
                maxLength={1500}
                className="font-mono text-xs"
                value={t.skeleton}
                onChange={(e) => setPart(type, "skeleton", e.target.value)}
              />,
            )}
          </fieldset>
        );
      })}
      <p className="text-xs text-muted-foreground">
        In the shape of an email, these are filled in for each person:{" "}
        {PLACEHOLDER_HELP.map(([code, meaning]) => `${code} ${meaning}`).join(
          "; ",
        )}
        . Nothing else may sit in braces, and no figure or claim may be written
        here: facts come only from the pitch.
      </p>
      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      <div className="flex gap-2">
        <Button disabled={busy} onClick={() => void save()}>
          {busy ? "Saving…" : "Save changes"}
        </Button>
        <Button variant="outline" disabled={busy} onClick={onCancel}>
          Cancel
        </Button>
      </div>
    </div>
  );
}

// A proposal waiting for the person: read it, change it by hand or in words, then approve or set
// it aside. Nothing reaches an email until it is approved.
export function StyleProposalReview({
  profile,
  canEdit,
  onChanged,
}: {
  profile: WritingProfile;
  canEdit: boolean;
  onChanged: () => void;
}) {
  const [editing, setEditing] = useState(false);
  const [request, setRequest] = useState("");
  const [busy, setBusy] = useState<"change" | "approve" | "discard" | null>(
    null,
  );
  const [error, setError] = useState<string | null>(null);

  async function run(kind: "change" | "approve" | "discard") {
    setBusy(kind);
    setError(null);
    try {
      if (kind === "change")
        await changeWritingStyle(profile.id, request.trim());
      if (kind === "approve") await approveWritingStyle(profile.id);
      if (kind === "discard") await discardWritingStyle(profile.id);
      setRequest("");
      onChanged();
    } catch (err) {
      setError(err instanceof Error ? err.message : "That did not work.");
    } finally {
      setBusy(null);
    }
  }

  return (
    <section className="border border-primary bg-card p-6">
      <div className="mb-4 flex flex-wrap items-baseline justify-between gap-2">
        <h2 className="text-lg font-bold">
          Version {profile.version}: waiting for your approval
        </h2>
        {profile.edited && (
          <span className="text-xs text-muted-foreground">Edited by hand</span>
        )}
      </div>
      {profile.checks.length > 0 && (
        <div
          role="alert"
          className="mb-4 border border-destructive p-3 text-sm"
        >
          <p className="flex items-center gap-2 font-semibold text-destructive">
            <AlertTriangle className="size-4" aria-hidden="true" />
            Check these before you approve
          </p>
          <ul className="mt-1 list-disc pl-6">
            {profile.checks.map((c) => (
              <li key={c}>{c}</li>
            ))}
          </ul>
        </div>
      )}
      {editing ? (
        <StyleEditor
          profile={profile}
          onCancel={() => setEditing(false)}
          onSaved={() => {
            setEditing(false);
            onChanged();
          }}
        />
      ) : (
        <StyleProfileView profile={profile} />
      )}
      {canEdit && !editing && (
        <div className="mt-6 space-y-4 border-t border-border pt-5">
          <div>
            <Label htmlFor="style-request" className="text-sm font-semibold">
              Ask for a change
            </Label>
            <div className="mt-1 flex flex-wrap gap-2">
              <Input
                id="style-request"
                className="min-w-64 flex-1"
                maxLength={500}
                value={request}
                onChange={(e) => setRequest(e.target.value)}
                placeholder="For example: make the follow-ups shorter"
              />
              <Button
                variant="action"
                disabled={busy !== null || request.trim().length < 3}
                onClick={() => void run("change")}
              >
                {busy === "change" ? "Writing…" : "Ask"}
              </Button>
            </div>
          </div>
          {error && (
            <p role="alert" className="text-sm text-destructive">
              {error}
            </p>
          )}
          <div className="flex flex-wrap gap-2">
            <Button
              disabled={busy !== null}
              onClick={() => void run("approve")}
            >
              {busy === "approve"
                ? "Approving…"
                : profile.checks.length
                  ? "Approve anyway"
                  : "Approve and use it"}
            </Button>
            <Button
              variant="outline"
              disabled={busy !== null}
              onClick={() => setEditing(true)}
            >
              Edit
            </Button>
            <Button
              variant="ghost"
              disabled={busy !== null}
              onClick={() => void run("discard")}
            >
              Set aside
            </Button>
          </div>
        </div>
      )}
    </section>
  );
}
