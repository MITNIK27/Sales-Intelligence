import {
  Ban,
  BadgeCheck,
  Check,
  Lightbulb,
  MessageCircleQuestion,
  Package,
  Radar,
  type LucideIcon,
} from "lucide-react";
import type { ReactNode } from "react";

import { DRAFT_TYPES, type BuiltInStyle } from "@/api/types";
import { FlowSteps } from "@/components/FlowSteps";
import { DRAFT_TYPE_LABELS } from "@/features/drafts/draftTypes";

// One icon per part of the email, in the order the prompt writes them.
const SHAPE: { icon: LucideIcon; title: string }[] = [
  { icon: Radar, title: "Signal" },
  { icon: Lightbulb, title: "Likely need" },
  { icon: Package, title: "Our offering" },
  { icon: BadgeCheck, title: "Proof" },
  { icon: MessageCircleQuestion, title: "The ask" },
];

const OFFERING_LABEL: Record<string, string> = {
  service: "For a service",
  product: "For a product",
};

function Fact({ label, value }: { label: string; value: string }) {
  return (
    <div className="border border-border bg-card p-4">
      <dt className="text-xs font-semibold uppercase tracking-wide text-muted-foreground">
        {label}
      </dt>
      <dd className="mt-1 text-sm font-semibold">{value}</dd>
    </div>
  );
}

// Today's built-in style, as the page reads it from the backend (which reads it from the prompt).
// `actions` are the buttons shown with it, for example "Start from the built-in style".
export function BuiltInStyleView({
  style,
  actions,
}: {
  style: BuiltInStyle;
  actions?: ReactNode;
}) {
  return (
    <section
      aria-labelledby="built-in-title"
      className="border border-border bg-card"
    >
      <header className="flex flex-wrap items-start justify-between gap-4 border-b border-border p-6">
        <div className="max-w-3xl">
          <p className="text-xs font-semibold uppercase tracking-wide text-primary-text">
            Used today
          </p>
          <h2 id="built-in-title" className="mt-1 text-xl font-bold">
            The built-in style
          </h2>
          <p className="mt-1 text-sm text-muted-foreground">
            How SI writes every email when no style has been approved. It is
            read from the instructions the model is given, so what you see here
            is exactly what it follows.
          </p>
        </div>
        {actions && <div className="flex flex-wrap gap-2">{actions}</div>}
      </header>

      <div className="space-y-8 p-6">
        <dl className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
          <Fact label="Longest email" value={`${style.max_lines} lines`} />
          <Fact label="Greeting" value={style.greeting} />
          <Fact label="Sign-off" value={style.sign_off} />
          <Fact label="Tone" value={style.tone} />
        </dl>

        <div>
          <h3 className="mb-3 font-bold">The shape of every email</h3>
          <FlowSteps
            label="The shape of every email"
            steps={style.shape.map((text, i) => ({
              icon: SHAPE[i]?.icon ?? Check,
              title: SHAPE[i]?.title ?? `Part ${i + 1}`,
              text,
            }))}
          />
        </div>

        <div className="grid gap-6 lg:grid-cols-2">
          <div>
            <h3 className="mb-3 font-bold">Always</h3>
            <ul className="space-y-2 text-sm">
              {style.rules.map((rule) => (
                <li key={rule} className="flex items-start gap-2">
                  <Check
                    className="mt-0.5 size-4 shrink-0 text-chip-success-fg"
                    aria-hidden="true"
                  />
                  {rule}
                </li>
              ))}
            </ul>
          </div>
          <div>
            <h3 className="mb-3 font-bold">Never</h3>
            <ul className="flex flex-wrap gap-2 text-sm">
              {style.avoid.map((phrase) => (
                <li
                  key={phrase}
                  className="flex items-center gap-2 bg-chip-rejected-bg px-3 py-1 text-chip-rejected-fg"
                >
                  <Ban className="size-3.5 shrink-0" aria-hidden="true" />
                  {`"${phrase}"`}
                </li>
              ))}
            </ul>
            <h3 className="mb-3 mt-6 font-bold">The next step it offers</h3>
            <dl className="space-y-2 text-sm">
              {Object.entries(style.next_step).map(([kind, text]) => (
                <div key={kind} className="grid gap-1 sm:grid-cols-[9rem_1fr]">
                  <dt className="font-semibold">
                    {OFFERING_LABEL[kind] ?? kind}
                  </dt>
                  <dd className="text-muted-foreground">{text}</dd>
                </div>
              ))}
            </dl>
          </div>
        </div>

        <div>
          <h3 className="mb-3 font-bold">How each email in a sequence closes</h3>
          <ol className="grid gap-3 sm:grid-cols-2 xl:grid-cols-4">
            {DRAFT_TYPES.filter((t) => style.closings[t]).map((t) => (
              <li key={t} className="border border-border p-4">
                <p className="text-xs font-semibold uppercase tracking-wide text-primary-text">
                  {DRAFT_TYPE_LABELS[t]}
                </p>
                <p className="mt-1 text-sm">{style.closings[t]}</p>
              </li>
            ))}
          </ol>
        </div>
      </div>
    </section>
  );
}
