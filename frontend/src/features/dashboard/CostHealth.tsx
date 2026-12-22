import { AlertTriangle, CheckCircle2 } from "lucide-react";
import type { ReactNode } from "react";

import type { DashboardHealth } from "@/api/types";
import { SkeletonLines } from "@/components/Skeleton";
import { MetricBar } from "@/features/dashboard/parts";
import { UsageSummaryCard } from "@/features/dashboard/UsageSummaryCard";
import { formatNumber, plural } from "@/lib/format";

const BRANCH_LABELS: Record<string, string> = {
  signals: "news lookups",
  contact_search: "contact searches",
  company_data: "company data",
  page_contacts: "website contacts",
};

function Problem({ children }: { children: ReactNode }) {
  return (
    <li className="flex items-start gap-2">
      <AlertTriangle className="mt-0.5 size-4 text-warning" aria-hidden="true" />
      {children}
    </li>
  );
}

const LIMIT_REACHED =
  "Credit limit reached — later companies used scraper data only.";

// What the work cost: the context.dev credits of the search in view, whether the limit was hit,
// and the estimated spend over all providers. For admins and managers (usage.view); the server
// sends the numbers only to them (Phase 18).
export function CostPanel({ health }: { health: DashboardHealth | null }) {
  if (health === null) return <SkeletonLines lines={3} />;
  const used = health.credits_used;
  const ceiling = health.credit_ceiling;
  return (
    <div className="flex flex-col gap-4 text-sm">
      {used !== null && (
        <div title="context.dev credits used by this search.">
          <div className="flex items-baseline justify-between">
            <span>context.dev credits</span>
            <span className="tabular-nums">
              <span className="font-semibold">{formatNumber(used)}</span>
              {ceiling ? (
                <span className="text-muted-foreground">
                  {" "}
                  / {formatNumber(ceiling)} per search
                </span>
              ) : null}
            </span>
          </div>
          {ceiling ? (
            <div className="mt-1.5">
              <MetricBar
                segments={[{ value: used, className: "bg-primary" }]}
                total={ceiling}
                label={`${used} of ${ceiling} credits used`}
              />
            </div>
          ) : null}
        </div>
      )}
      {health.budget_exhausted && (
        <ul className="flex flex-col gap-1">
          <Problem>{LIMIT_REACHED}</Problem>
        </ul>
      )}
      <UsageSummaryCard />
    </div>
  );
}

// Whether anything went wrong: companies that could not be enriched and provider lookups that
// failed. For admins only (activity.view); other roles get these fields as null.
export function HealthPanel({ health }: { health: DashboardHealth | null }) {
  if (health === null) return <SkeletonLines lines={2} />;
  const failed = health.enrichment_failed ?? 0;
  const errors = Object.entries(health.provider_errors ?? {});
  const noPaid = health.companies_needing_no_paid_lookup;
  if (failed === 0 && errors.length === 0) {
    return (
      <p
        className="flex items-center gap-2 text-sm text-muted-foreground"
        title={
          noPaid === null
            ? undefined
            : `${noPaid} ${plural(noPaid, "company", "companies")} needed no paid lookup`
        }
      >
        <CheckCircle2 className="size-4 text-success" aria-hidden="true" /> No
        problems reported
      </p>
    );
  }
  return (
    <ul className="flex flex-col gap-1 text-sm">
      {failed > 0 && (
        <Problem>
          {failed} {plural(failed, "company", "companies")} could not be
          enriched.
        </Problem>
      )}
      {errors.map(([branch, n]) => (
        <Problem key={branch}>
          {n} {BRANCH_LABELS[branch] ?? branch} failed (companies kept).
        </Problem>
      ))}
    </ul>
  );
}
