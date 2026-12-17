import { useEffect, useState } from "react";
import { ExternalLink } from "lucide-react";

import type { Draft, DraftType, PitchChain } from "@/api/types";
import { Button } from "@/components/ui/button";
import {
  approvePitchChain,
  buildPitchChain,
  discardPitchChain,
  getPitchChain,
  setPitchAsk,
  swapPitchLink,
  writeFromPitchChain,
} from "@/features/pitch/api";
import {
  PITCH_STATUS_LABEL,
  isEditable,
  pitchRows,
  talkingPoints,
  type PitchOption,
  type PitchRow,
} from "@/features/pitch/pitchChain";
import { cn } from "@/lib/utils";

const TAG_CLASS: Record<string, string> = {
  Verified: "bg-chip-success-bg text-chip-success-fg",
  "Our inference": "bg-chip-warning-bg text-chip-warning-fg",
};

/** The reasoning behind an email, one row per link, each with where it came from. Read-only unless
 * `onSwap`/`onEditAsk` are given. Shown before any email exists, and again (collapsed) beside an
 * email that was written from it. */
export function PitchChainView({
  chain,
  busy = false,
  onSwap,
  onEditAsk,
}: {
  chain: PitchChain;
  busy?: boolean;
  onSwap?: (link: "signal" | "proof", index: number) => void;
  onEditAsk?: (text: string) => void;
}) {
  return (
    <div className="flex flex-col gap-2">
      <dl className="flex flex-col divide-y divide-border border border-border">
        {pitchRows(chain).map((row) => (
          <PitchRowView
            key={row.key}
            row={row}
            busy={busy}
            onSwap={
              onSwap && (row.key === "signal" || row.key === "proof")
                ? (index) => onSwap(row.key as "signal" | "proof", index)
                : undefined
            }
            onEditAsk={row.key === "ask" ? onEditAsk : undefined}
          />
        ))}
      </dl>
      {chain.checks.length > 0 && (
        <div
          role="note"
          className="border border-border bg-chip-warning-bg px-3 py-2 text-sm text-chip-warning-fg"
        >
          <p className="font-medium">
            {chain.status === "approved"
              ? "Approved without:"
              : "Missing before an email can be written:"}
          </p>
          <ul className="mt-1 list-disc pl-5">
            {chain.checks.map((check) => (
              <li key={check}>{check}</li>
            ))}
          </ul>
        </div>
      )}
    </div>
  );
}

function PitchRowView({
  row,
  busy,
  onSwap,
  onEditAsk,
}: {
  row: PitchRow;
  busy: boolean;
  onSwap?: (index: number) => void;
  onEditAsk?: (text: string) => void;
}) {
  const [editing, setEditing] = useState(false);
  const [choosing, setChoosing] = useState(false);
  const [draftAsk, setDraftAsk] = useState(row.text ?? "");
  useEffect(() => setDraftAsk(row.text ?? ""), [row.text]);

  return (
    <div className="grid gap-1 px-3 py-2 sm:grid-cols-[8rem_1fr]">
      <dt className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        {row.label}
      </dt>
      <dd className="min-w-0 text-sm">
        {editing && onEditAsk ? (
          <div className="flex flex-wrap items-center gap-2">
            <input
              type="text"
              value={draftAsk}
              maxLength={300}
              onChange={(e) => setDraftAsk(e.target.value)}
              aria-label="The ask"
              className="h-8 min-w-64 flex-1 rounded-md border border-input bg-card px-2 text-sm"
            />
            <Button
              type="button"
              size="sm"
              disabled={busy || draftAsk.trim().length < 3}
              onClick={() => {
                onEditAsk(draftAsk.trim());
                setEditing(false);
              }}
            >
              Save
            </Button>
            <Button
              type="button"
              size="sm"
              variant="ghost"
              onClick={() => setEditing(false)}
            >
              Cancel
            </Button>
          </div>
        ) : row.text ? (
          <p className="break-words">
            {row.text}
            {row.tag && (
              <span
                className={cn(
                  "ml-2 px-1.5 py-0.5 text-xs font-medium",
                  TAG_CLASS[row.tag] ?? "bg-muted text-muted-foreground",
                )}
              >
                {row.tag}
              </span>
            )}
          </p>
        ) : (
          <p className="text-destructive">Missing</p>
        )}
        {row.quote && (
          <p className="mt-0.5 break-words text-xs text-muted-foreground">
            Source says: “{row.quote}”
          </p>
        )}
        {(row.source || row.url) && !editing && (
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
            {row.source && <span>{row.source}</span>}
            {row.url && (
              <a
                href={row.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-primary-text hover:underline"
              >
                Open source <ExternalLink className="size-3" />
              </a>
            )}
          </p>
        )}
        {!editing && (onSwap || onEditAsk) && (
          <div className="mt-1 flex flex-wrap gap-2">
            {onSwap && row.options.length > 0 && (
              <Button
                type="button"
                size="xs"
                variant="outline"
                disabled={busy}
                aria-expanded={choosing}
                onClick={() => setChoosing(!choosing)}
              >
                {choosing
                  ? "Hide the others"
                  : `Choose another (${row.options.length})`}
              </Button>
            )}
            {onEditAsk && (
              <Button
                type="button"
                size="xs"
                variant="outline"
                disabled={busy}
                onClick={() => setEditing(true)}
              >
                Edit the ask
              </Button>
            )}
          </div>
        )}
        {choosing && onSwap && row.options.length > 0 && (
          <ol
            aria-label={`Other choices for the ${row.label.toLowerCase()}`}
            className="mt-2 flex flex-col divide-y divide-border border border-border bg-background"
          >
            {row.options.map((option, position) => (
              <OptionView
                key={`${option.index}-${option.text}`}
                number={position + 1}
                option={option}
                busy={busy}
                onUse={() => {
                  setChoosing(false);
                  onSwap(option.index);
                }}
              />
            ))}
          </ol>
        )}
      </dd>
    </div>
  );
}

// One alternative, with what it says, where it came from, and (for a signal) the need it brings.
function OptionView({
  number,
  option,
  busy,
  onUse,
}: {
  number: number;
  option: PitchOption;
  busy: boolean;
  onUse: () => void;
}) {
  return (
    <li className="flex items-start gap-3 px-3 py-2">
      <span
        aria-hidden="true"
        className="w-5 shrink-0 pt-px text-sm font-semibold tabular-nums text-muted-foreground"
      >
        {number}.
      </span>
      <div className="min-w-0 flex-1 text-sm">
        <p className="break-words">
          {option.text}
          {option.tag && (
            <span className="ml-2 bg-muted px-1.5 py-0.5 text-xs font-medium text-muted-foreground">
              {option.tag}
            </span>
          )}
        </p>
        {option.quote && (
          <p className="mt-0.5 break-words text-xs text-muted-foreground">
            Source says: “{option.quote}”
          </p>
        )}
        {(option.source || option.url) && (
          <p className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
            {option.source && <span>{option.source}</span>}
            {option.url && (
              <a
                href={option.url}
                target="_blank"
                rel="noopener noreferrer"
                className="inline-flex items-center gap-1 font-medium text-primary-text hover:underline"
              >
                Open source <ExternalLink className="size-3" />
              </a>
            )}
          </p>
        )}
        {option.kind === "signal" &&
          (option.need ? (
            <p className="mt-1 text-xs">
              <span className="font-semibold">Likely need with it:</span>{" "}
              {option.need}
              {option.needTag && (
                <span
                  className={cn(
                    "ml-2 px-1.5 py-0.5 font-medium",
                    TAG_CLASS[option.needTag] ??
                      "bg-muted text-muted-foreground",
                  )}
                >
                  {option.needTag}
                </span>
              )}
            </p>
          ) : (
            <p className="mt-1 text-xs text-chip-warning-fg">
              No need could be written for this fact; choosing it leaves the
              need missing.
            </p>
          ))}
      </div>
      <Button
        type="button"
        size="sm"
        className="min-h-8 shrink-0 text-sm"
        disabled={busy}
        onClick={onUse}
      >
        Use this
      </Button>
    </li>
  );
}

/** Build the reasoning for one person and offering, let the rep change and approve it, then write
 * the email from it. Nothing is written to the person until they approve (G4). */
export function PitchBuilder({
  companyId,
  contactId,
  productId,
  draftType,
  opportunityId = null,
  initialChain = null,
  disabled = false,
  disabledReason,
  buildLabel = "Build the pitch",
  beforeBuild,
  onWritten,
  onChainChange,
}: {
  companyId: string;
  contactId: string;
  productId: string;
  draftType: DraftType;
  opportunityId?: string | null;
  initialChain?: PitchChain | null;
  disabled?: boolean;
  disabledReason?: string;
  buildLabel?: string;
  // Runs first, for example to confirm a flagged contact.
  beforeBuild?: () => Promise<void>;
  onWritten: (draft: Draft, chain: PitchChain) => void;
  onChainChange?: (chain: PitchChain | null) => void;
}) {
  const [chain, setChainState] = useState<PitchChain | null>(initialChain);
  const [busy, setBusy] = useState<string | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [acceptGaps, setAcceptGaps] = useState(false);
  const [copied, setCopied] = useState(false);

  useEffect(() => setChainState(initialChain), [initialChain]);

  function setChain(next: PitchChain | null) {
    setChainState(next);
    onChainChange?.(next);
  }

  async function run(label: string, action: () => Promise<void>) {
    setBusy(label);
    setError(null);
    try {
      await action();
    } catch (err) {
      setError(err instanceof Error ? err.message : `could not ${label}`);
    } finally {
      setBusy(null);
    }
  }

  const build = () =>
    run("build the pitch", async () => {
      if (beforeBuild) await beforeBuild();
      setAcceptGaps(false);
      setChain(
        await buildPitchChain(companyId, {
          contact_id: contactId,
          product_id: productId,
          draft_type: draftType,
          opportunity_id: opportunityId,
        }),
      );
    });

  const approveAndWrite = (current: PitchChain) =>
    run("write the email", async () => {
      const approved =
        current.status === "approved"
          ? current
          : await approvePitchChain(current.id, acceptGaps);
      setChain(approved);
      const draft = await writeFromPitchChain(companyId, approved);
      onWritten(draft, approved);
    });

  async function copy(current: PitchChain) {
    try {
      await window.navigator.clipboard.writeText(talkingPoints(current));
      setCopied(true);
      window.setTimeout(() => setCopied(false), 2000);
    } catch {
      setError("Could not copy - select the text and copy it by hand");
    }
  }

  if (!chain || chain.status === "discarded") {
    return (
      <div className="flex flex-col gap-1">
        <div className="flex flex-wrap items-center gap-2">
          <Button
            type="button"
            size="sm"
            className="h-9"
            onClick={build}
            disabled={!productId || disabled || busy !== null}
            title={disabled ? disabledReason : undefined}
          >
            {busy ? "Building…" : buildLabel}
          </Button>
          <span className="text-xs text-muted-foreground">
            Shows the fact, the need, our offering, the proof and the ask before
            any email is written.
          </span>
        </div>
        {error && <p className="text-sm text-destructive">{error}</p>}
      </div>
    );
  }

  const editable = isEditable(chain);
  const blocked = chain.checks.length > 0 && !acceptGaps && editable;
  return (
    <section
      aria-label="Pitch"
      className="flex flex-col gap-2 border border-border p-3"
    >
      <div className="flex flex-wrap items-baseline justify-between gap-2">
        <h4 className="text-sm font-semibold">Why we are writing</h4>
        <span className="text-xs text-muted-foreground">
          {PITCH_STATUS_LABEL[chain.status]}
        </span>
      </div>
      <PitchChainView
        chain={chain}
        busy={busy !== null}
        onSwap={
          editable
            ? (link, index) =>
                run("swap it", async () =>
                  setChain(await swapPitchLink(chain.id, link, index)),
                )
            : undefined
        }
        onEditAsk={
          editable
            ? (text) =>
                run("save the ask", async () =>
                  setChain(await setPitchAsk(chain.id, text)),
                )
            : undefined
        }
      />
      {editable && chain.checks.length > 0 && (
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={acceptGaps}
            onChange={(e) => setAcceptGaps(e.target.checked)}
          />
          Write it anyway, without what is missing (the email will say so)
        </label>
      )}
      <div className="flex flex-wrap items-center gap-2">
        <Button
          type="button"
          size="sm"
          onClick={() => approveAndWrite(chain)}
          disabled={blocked || busy !== null || disabled}
          title={disabled ? disabledReason : undefined}
        >
          {busy === "write the email"
            ? "Writing…"
            : chain.status === "approved"
              ? "Write the email"
              : "Approve and write email"}
        </Button>
        <Button
          type="button"
          size="sm"
          variant="outline"
          onClick={() => void copy(chain)}
        >
          {copied ? "Copied" : "Use as talking points"}
        </Button>
        {editable && (
          <>
            <Button
              type="button"
              size="sm"
              variant="outline"
              onClick={build}
              disabled={busy !== null || disabled}
            >
              {busy === "build the pitch" ? "Building…" : "Build again"}
            </Button>
            <Button
              type="button"
              size="sm"
              variant="destructive"
              disabled={busy !== null}
              onClick={() =>
                run("set it aside", async () =>
                  setChain(await discardPitchChain(chain.id)),
                )
              }
            >
              Set aside
            </Button>
          </>
        )}
      </div>
      {error && <p className="text-sm text-destructive">{error}</p>}
    </section>
  );
}

/** "Why this email", for a list of drafts: the chain is loaded only when someone opens it. */
export function WhyThisEmail({ chainId }: { chainId: string }) {
  const [chain, setChain] = useState<PitchChain | null>(null);
  const [error, setError] = useState<string | null>(null);

  function load(open: boolean) {
    if (!open || chain) return;
    getPitchChain(chainId)
      .then(setChain)
      .catch((err) =>
        setError(err instanceof Error ? err.message : "could not load it"),
      );
  }

  return (
    <details className="text-sm" onToggle={(e) => load(e.currentTarget.open)}>
      <summary className="cursor-pointer text-xs font-medium text-primary-text">
        Why this email
      </summary>
      <div className="mt-2">
        {chain ? (
          <PitchChainView chain={chain} />
        ) : error ? (
          <p className="text-destructive">{error}</p>
        ) : (
          <p className="text-muted-foreground">Loading…</p>
        )}
      </div>
    </details>
  );
}
