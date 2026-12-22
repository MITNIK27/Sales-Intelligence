import {
  ArrowRight,
  ChevronDown,
  Compass,
  FileText,
  ListChecks,
  Package,
  SearchX,
  Trophy,
  TriangleAlert,
  Zap,
} from "lucide-react";
import type { ReactNode } from "react";
import { Link } from "react-router-dom";

import { Button } from "@/components/ui/button";
import type { SearchSource, SearchTurn } from "@/features/offerings/search/api";
import {
  answerBlocks,
  dropOfferingLabels,
  inlineParts,
  numberedSources,
  sourcesByLabel,
  type Inline,
} from "@/features/offerings/search/answerText";
import { formatDateTime } from "@/lib/format";
import { documentLink } from "@/lib/offerings";
import { cn } from "@/lib/utils";

function sourceTitle(source: SearchSource): string {
  const where = [source.title, source.locator].filter(Boolean).join(" · ");
  const said = source.quote || source.text;
  return said ? `${where}\n“${said}”` : where;
}

// A document label in the text becomes a small raised number that opens the document, like a
// footnote, so it never breaks the line. Offerings are named in the words themselves (and listed
// under "Offerings that fit"), so their labels are not drawn.
function Cite({
  label,
  sources,
}: {
  label: string;
  sources: Map<string, SearchSource>;
}) {
  const source = sources.get(label);
  if (!source || source.kind === "offering" || source.number === null)
    return null;
  const mark = (
    <sup className="ml-0.5 text-[0.7rem] font-semibold text-primary-text">
      {source.number}
    </sup>
  );
  return source.document_id ? (
    <Link
      to={documentLink(source.document_id)}
      title={sourceTitle(source)}
      aria-label={`Source ${source.number}: ${source.title}`}
      className="hover:underline"
    >
      {mark}
    </Link>
  ) : (
    <span title={sourceTitle(source)}>{mark}</span>
  );
}

function Parts({
  parts,
  sources,
}: {
  parts: Inline[];
  sources: Map<string, SearchSource>;
}) {
  return (
    <>
      {parts.map((part, i) =>
        part.kind === "cite" ? (
          <Cite key={i} label={part.label} sources={sources} />
        ) : part.bold ? (
          <strong key={i}>{part.text}</strong>
        ) : (
          <span key={i}>{part.text}</span>
        ),
      )}
    </>
  );
}

function Cited({
  text,
  labels,
  sources,
}: {
  text: string;
  labels: string[];
  sources: Map<string, SearchSource>;
}) {
  // The text with its own labels, plus any sources listed separately that the text did not name.
  const parts = inlineParts(dropOfferingLabels(text));
  const named = new Set(
    parts.flatMap((p) => (p.kind === "cite" ? [p.label] : [])),
  );
  const extra = labels.filter((label) => !named.has(label));
  return (
    <>
      <Parts parts={parts} sources={sources} />
      {extra.map((label) => (
        <Cite key={label} label={label} sources={sources} />
      ))}
    </>
  );
}

function Part({
  icon: Icon,
  title,
  children,
  className,
}: {
  icon: typeof Package;
  title: string;
  children: ReactNode;
  className?: string;
}) {
  return (
    <section className={className}>
      <h4 className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        <Icon className="size-3.5" aria-hidden="true" />
        {title}
      </h4>
      {children}
    </section>
  );
}

function SourceList({
  sources,
  heading,
  open = false,
}: {
  sources: SearchSource[];
  heading: string;
  open?: boolean;
}) {
  if (sources.length === 0) return null;
  return (
    <details open={open || undefined} className="group border-t border-border">
      <summary className="flex cursor-pointer list-none items-center gap-2 py-3 text-sm font-semibold text-muted-foreground hover:text-foreground focus-visible:outline-2 focus-visible:outline-primary [&::-webkit-details-marker]:hidden">
        <FileText className="size-4" aria-hidden="true" />
        {heading}
        <span className="font-normal">{sources.length}</span>
        <ChevronDown
          className="size-4 transition-transform group-open:rotate-180"
          aria-hidden="true"
        />
      </summary>
      <ol className="flex flex-col gap-3 pb-2">
        {sources.map((source) => (
          <li key={source.label} className="flex gap-3 text-sm">
            <span className="w-5 shrink-0 text-right text-xs font-semibold leading-5 text-primary-text">
              {source.number}
            </span>
            <div className="min-w-0">
              {source.document_id ? (
                <Link
                  to={documentLink(source.document_id)}
                  className="font-semibold hover:text-primary-text hover:underline"
                >
                  {source.title}
                </Link>
              ) : (
                <span className="font-semibold">{source.title}</span>
              )}
              {source.locator && (
                <span className="text-muted-foreground">
                  {" "}
                  · {source.locator}
                </span>
              )}
              {source.kind === "card" && (
                <span className="ml-2 text-xs text-muted-foreground">
                  checked fact
                </span>
              )}
              <p className="line-clamp-2 text-muted-foreground">
                {source.quote ? `“${source.quote}”` : source.text}
              </p>
            </div>
          </li>
        ))}
      </ol>
    </details>
  );
}

// One question and its answer, read top to bottom: a one-sentence headline, a few specific points
// with footnote numbers, then what gets a salesperson ready (offerings that fit, proof, gaps,
// steps), the way on to Market Discovery and Quick Check, follow-ups, and the sources folded away.
export function AnswerTurn({
  turn,
  latest,
  busy,
  onFollowUp,
  onFindCompanies,
  onCheckCompany,
}: {
  turn: SearchTurn;
  // Only the newest answer offers follow-ups and the next steps.
  latest: boolean;
  busy: boolean;
  onFollowUp: (question: string) => void;
  onFindCompanies: (prompt: string) => void;
  onCheckCompany: (focus: string) => void;
}) {
  const sources = sourcesByLabel(turn.sources);
  const numbered = numberedSources(turn.sources);
  const a = turn.answer;
  const fits = a.fit_offerings ?? [];
  const proof = a.proof ?? [];
  const gaps = a.gaps ?? [];
  const steps = a.get_ready ?? [];
  const followUps = a.follow_ups ?? [];

  return (
    <article
      className="border border-border bg-card"
      aria-label={turn.question}
    >
      <header className="flex flex-wrap items-baseline justify-between gap-2 border-b border-border bg-secondary/40 px-5 py-3">
        <p className="text-sm">
          <span className="text-muted-foreground">You asked: </span>
          <span className="font-semibold">{turn.question}</span>
        </p>
        <span className="text-xs text-muted-foreground">
          {formatDateTime(turn.created_at)}
        </span>
      </header>

      <div className="px-5 py-4">
        {turn.status === "failed" ? (
          <>
            <p className="mb-2 flex items-start gap-2 text-sm" role="alert">
              <TriangleAlert
                className="mt-0.5 size-4 shrink-0 text-destructive"
                aria-hidden="true"
              />
              <span>
                {turn.error ?? "The answer could not be written just now."} You
                can ask again in a moment.
                {numbered.length > 0 &&
                  " Here is what matched in our documents."}
              </span>
            </p>
            <SourceList sources={numbered} heading="What matched" open />
          </>
        ) : (
          <>
            {a.headline && (
              <p className="mb-3 text-lg font-semibold leading-snug">
                <Parts
                  parts={inlineParts(dropOfferingLabels(a.headline))}
                  sources={sources}
                />
              </p>
            )}
            <div className="flex flex-col gap-2 text-sm leading-6">
              {answerBlocks(dropOfferingLabels(a.answer ?? "")).map(
                (block, i) =>
                  block.kind === "p" ? (
                    <p key={i}>
                      <Parts parts={block.parts} sources={sources} />
                    </p>
                  ) : (
                    <ul
                      key={i}
                      className={cn(
                        "flex flex-col gap-1.5 pl-5",
                        block.kind === "ol" ? "list-decimal" : "list-disc",
                      )}
                    >
                      {block.items.map((item, j) => (
                        <li key={j}>
                          <Parts parts={item} sources={sources} />
                        </li>
                      ))}
                    </ul>
                  ),
              )}
            </div>

            {fits.length > 0 && (
              <Part
                icon={Package}
                title="Offerings that fit"
                className="mt-5 border-t border-border pt-4"
              >
                <ul className="grid gap-2 sm:grid-cols-2">
                  {fits.map((fit) => (
                    <li
                      key={fit.label}
                      className="border border-border px-3 py-2 text-sm"
                    >
                      <p className="font-semibold">{fit.name}</p>
                      <p className="text-muted-foreground">
                        <Cited
                          text={fit.why}
                          labels={fit.sources}
                          sources={sources}
                        />
                      </p>
                    </li>
                  ))}
                </ul>
              </Part>
            )}

            <Part
              icon={Trophy}
              title="Proof we can show"
              className="mt-5 border-t border-border pt-4"
            >
              {proof.length === 0 ? (
                <p className="text-sm text-muted-foreground">
                  Nothing in our documents backs this up yet.
                </p>
              ) : (
                <ul className="flex flex-col gap-2 text-sm">
                  {proof.map((item, i) => (
                    <li
                      key={i}
                      className="flex flex-wrap items-baseline gap-x-2"
                    >
                      <span>
                        <Cited
                          text={item.statement}
                          labels={item.sources}
                          sources={sources}
                        />
                      </span>
                      {(item.client || item.industry) && (
                        <span className="text-xs text-muted-foreground">
                          {[item.client, item.industry]
                            .filter(Boolean)
                            .join(" · ")}
                        </span>
                      )}
                    </li>
                  ))}
                </ul>
              )}
            </Part>

            {(gaps.length > 0 || steps.length > 0) && (
              <div className="mt-5 grid gap-5 border-t border-border pt-4 md:grid-cols-2">
                {steps.length > 0 && (
                  <Part icon={ListChecks} title="How to get ready">
                    <ol className="flex list-decimal flex-col gap-1.5 pl-5 text-sm">
                      {steps.map((step, i) => (
                        <li key={i}>
                          <Cited
                            text={step.step}
                            labels={step.sources}
                            sources={sources}
                          />
                        </li>
                      ))}
                    </ol>
                  </Part>
                )}
                {gaps.length > 0 && (
                  <Part icon={SearchX} title="No material yet for">
                    <ul className="flex list-disc flex-col gap-1.5 pl-5 text-sm">
                      {gaps.map((gap, i) => (
                        <li key={i}>{gap}</li>
                      ))}
                    </ul>
                  </Part>
                )}
              </div>
            )}

            {latest && (a.market_search || a.quick_check_focus) && (
              <div className="mt-5 flex flex-wrap items-center gap-2 bg-secondary/50 px-4 py-3">
                <span className="mr-1 text-sm font-semibold">
                  Next, find the companies
                </span>
                {a.market_search && (
                  <Button
                    type="button"
                    size="sm"
                    onClick={() => onFindCompanies(a.market_search!)}
                  >
                    <Compass className="size-4" aria-hidden="true" />
                    Find these companies
                  </Button>
                )}
                {a.quick_check_focus && (
                  <Button
                    type="button"
                    size="sm"
                    variant="outline"
                    onClick={() => onCheckCompany(a.quick_check_focus!)}
                  >
                    <Zap className="size-4" aria-hidden="true" />
                    Check one company
                  </Button>
                )}
              </div>
            )}

            {latest && followUps.length > 0 && (
              <div className="mt-4">
                <p className="mb-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
                  Ask next
                </p>
                <div className="flex flex-wrap gap-2">
                  {followUps.map((q) => (
                    <button
                      key={q}
                      type="button"
                      disabled={busy}
                      onClick={() => onFollowUp(q)}
                      className="inline-flex items-center gap-1 border border-border bg-background px-3 py-1 text-left text-sm hover:border-primary hover:text-primary-text focus-visible:outline-2 focus-visible:outline-primary disabled:opacity-50"
                    >
                      {q}
                      <ArrowRight
                        className="size-3.5 shrink-0"
                        aria-hidden="true"
                      />
                    </button>
                  ))}
                </div>
              </div>
            )}

            <div className="mt-4">
              <SourceList sources={numbered} heading="Sources" />
            </div>
          </>
        )}

        {a.note && (
          <p className="mt-2 text-xs text-muted-foreground">{a.note}</p>
        )}
      </div>
    </article>
  );
}
