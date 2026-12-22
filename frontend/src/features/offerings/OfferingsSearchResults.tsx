import { FileText, Package, Wrench, type LucideIcon } from "lucide-react";
import { useEffect, useState, type ReactNode } from "react";
import { Link, useSearchParams } from "react-router-dom";

import { apiGet } from "@/api/client";
import type { ProductList } from "@/api/types";
import { ErrorState } from "@/components/ErrorState";
import { NoMatches } from "@/components/ListSearch";
import { SkeletonLines } from "@/components/Skeleton";
import { Card } from "@/components/ui/card";
import { useOfferingOptions } from "@/features/brief/useOfferingOptions";
import { DocumentDetailDialog } from "@/features/documents/DocumentDetailDialog";
import { STATUS_CLASS, statusText } from "@/features/documents/documentLabels";
import { useDocuments } from "@/features/documents/useDocuments";
import {
  markWords,
  searchOfferings,
  type OfferingHit,
} from "@/features/offerings/offeringsSearch";
import { cn } from "@/lib/utils";

// Shown in place of the tabs while the Our Offerings header search has words in it: documents,
// services and products that match, each group with its count, best matches first.
export function OfferingsSearchResults({
  query,
  onClear,
}: {
  query: string;
  onClear: () => void;
}) {
  const { status, documents, error: docError, refresh } = useDocuments();
  const [products, setProducts] = useState<ProductList | null>(null);
  const [productError, setProductError] = useState<string | null>(null);
  const { options } = useOfferingOptions();
  // A document opens over the results (?document=), so closing it comes back to them.
  const [params, setParams] = useSearchParams();
  const openId = params.get("document");
  function setOpenId(id: string | null) {
    const next = new URLSearchParams(params);
    if (id) next.set("document", id);
    else next.delete("document");
    setParams(next, { replace: true });
  }

  useEffect(() => {
    apiGet<ProductList>("/products?limit=200")
      .then(setProducts)
      .catch((err) =>
        setProductError(
          err instanceof Error ? err.message : "could not load the offerings",
        ),
      );
  }, []);

  const error = docError ?? productError;
  if (error)
    return <ErrorState message={error} onRetry={() => void refresh()} />;
  if (!documents || !products || !status)
    return (
      <Card className="p-6">
        <SkeletonLines lines={5} />
      </Card>
    );

  const results = searchOfferings(query, documents, products.items);
  if (results.total === 0)
    return (
      <Card>
        <NoMatches
          query={query}
          what="documents or offerings"
          onClear={onClear}
        />
      </Card>
    );

  const counts = [
    [results.documents.length, "document", "documents"],
    [results.services.length, "service", "services"],
    [results.products.length, "product", "products"],
  ] as const;

  return (
    <div className="flex flex-col gap-5" aria-live="polite">
      <p className="text-sm text-muted-foreground">
        {results.total} {results.total === 1 ? "result" : "results"} for{" "}
        <span className="font-medium text-foreground">
          &ldquo;{query}&rdquo;
        </span>
        {": "}
        {counts
          .filter(([n]) => n > 0)
          .map(([n, one, many]) => `${n} ${n === 1 ? one : many}`)
          .join(" · ")}
      </p>

      {results.documents.length > 0 && (
        <ResultGroup
          icon={FileText}
          title="Documents"
          count={results.documents.length}
        >
          {results.documents.map(({ doc, where, snippet }) => (
            <ResultRow
              key={doc.id}
              onClick={() => setOpenId(doc.id)}
              title={<Marked text={doc.name} query={query} />}
              meta={
                <>
                  <span
                    className={cn(
                      "px-1.5 py-px text-[0.7rem] font-semibold",
                      STATUS_CLASS[doc.status],
                    )}
                  >
                    {statusText(doc)}
                  </span>
                  {where && <Marked text={where} query={query} />}
                </>
              }
              snippet={snippet}
              query={query}
            />
          ))}
        </ResultGroup>
      )}

      {results.services.length > 0 && (
        <OfferingGroup
          icon={Wrench}
          title="Services"
          hits={results.services}
          query={query}
        />
      )}
      {results.products.length > 0 && (
        <OfferingGroup
          icon={Package}
          title="Products"
          hits={results.products}
          query={query}
        />
      )}

      <DocumentDetailDialog
        documentId={openId}
        offeringOptions={options}
        onClose={() => setOpenId(null)}
        onChanged={() => void refresh()}
      />
    </div>
  );
}

function ResultGroup({
  icon: Icon,
  title,
  count,
  children,
}: {
  icon: LucideIcon;
  title: string;
  count: number;
  children: ReactNode;
}) {
  return (
    <section aria-label={title}>
      <h2 className="mb-2 flex items-center gap-2 text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        <Icon className="size-4" aria-hidden="true" />
        {title}
        <span className="tabular-nums">{count}</span>
      </h2>
      <Card className="p-0">
        <ul className="divide-y divide-border">{children}</ul>
      </Card>
    </section>
  );
}

function OfferingGroup({
  icon,
  title,
  hits,
  query,
}: {
  icon: LucideIcon;
  title: string;
  hits: OfferingHit[];
  query: string;
}) {
  return (
    <ResultGroup icon={icon} title={title} count={hits.length}>
      {hits.map(({ product, snippet }) => (
        <ResultRow
          key={product.id}
          to={`/products/${product.id}/edit`}
          title={<Marked text={product.name} query={query} />}
          meta={
            <span>
              {product.source === "website"
                ? "From the website"
                : "Added by hand"}
            </span>
          }
          snippet={snippet}
          query={query}
        />
      ))}
    </ResultGroup>
  );
}

// One result: its name, a line saying where it sits, and the words found around the match.
// A document opens over the results; an offering opens its page.
function ResultRow({
  title,
  meta,
  snippet,
  query,
  onClick,
  to,
}: {
  title: ReactNode;
  meta: ReactNode;
  snippet: string | null;
  query: string;
  onClick?: () => void;
  to?: string;
}) {
  const body = (
    <>
      <span className="font-semibold text-foreground">{title}</span>
      <span className="flex flex-wrap items-center gap-x-2 gap-y-1 text-xs text-muted-foreground">
        {meta}
      </span>
      {snippet && (
        <span className="line-clamp-2 text-sm text-muted-foreground">
          <Marked text={snippet} query={query} />
        </span>
      )}
    </>
  );
  const rowClass =
    "flex w-full flex-col items-start gap-1 px-4 py-3 text-left hover:bg-muted/50 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary";
  return (
    <li>
      {to ? (
        <Link to={to} className={rowClass}>
          {body}
        </Link>
      ) : (
        <button type="button" onClick={onClick} className={rowClass}>
          {body}
        </button>
      )}
    </li>
  );
}

// The searched words in a piece of text, marked with a light tint (no glow).
function Marked({ text, query }: { text: string; query: string }) {
  return (
    <>
      {markWords(text, query).map((part, index) =>
        part.marked ? (
          <mark key={index} className="bg-primary/15 text-inherit">
            {part.text}
          </mark>
        ) : (
          <span key={index}>{part.text}</span>
        ),
      )}
    </>
  );
}
