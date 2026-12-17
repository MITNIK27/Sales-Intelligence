import { ArrowDown, ArrowRight, type LucideIcon } from "lucide-react";
import type { ReactNode } from "react";

import { cn } from "@/lib/utils";

export interface FlowStep {
  icon: LucideIcon;
  title: string;
  text: ReactNode;
  // A line under the text: where it happens, a tag, a link.
  foot?: ReactNode;
  // Drawn in the brand colour, for "you are here" or "in use".
  highlight?: boolean;
}

// A row of steps joined by arrows, read left to right; below the large breakpoint the row becomes
// a column and the arrows point down. Square tiles, tokens only, no gradients (design kit).
export function FlowSteps({
  steps,
  label,
  numbered = true,
  connector = "Then",
}: {
  steps: FlowStep[];
  // Names the flow for screen readers.
  label: string;
  numbered?: boolean;
  // What the arrow between two steps means, for screen readers ("Then", "Else").
  connector?: string;
}) {
  return (
    <ol
      aria-label={label}
      className="grid gap-6 lg:auto-cols-fr lg:grid-flow-col"
    >
      {steps.map((step, i) => {
        const Icon = step.icon;
        const last = i === steps.length - 1;
        return (
          <li key={step.title} className="relative flex">
            <div
              className={cn(
                "flex w-full flex-col border bg-card p-5",
                step.highlight
                  ? "border-primary ring-1 ring-inset ring-primary"
                  : "border-border",
              )}
            >
              <div className="flex items-center justify-between gap-3">
                <span
                  aria-hidden="true"
                  className={cn(
                    "grid size-10 shrink-0 place-items-center",
                    step.highlight
                      ? "bg-primary text-primary-foreground"
                      : "bg-accent text-primary-text",
                  )}
                >
                  <Icon className="size-5" />
                </span>
                {numbered && (
                  <span
                    aria-hidden="true"
                    className="text-2xl font-bold tabular-nums text-muted-foreground/60"
                  >
                    {String(i + 1).padStart(2, "0")}
                  </span>
                )}
              </div>
              <h3 className="mt-4 text-base font-bold">
                {numbered && <span className="sr-only">Step {i + 1}: </span>}
                {step.title}
              </h3>
              <div className="mt-1 flex-1 text-sm leading-relaxed text-muted-foreground">
                {step.text}
              </div>
              {step.foot && (
                <div className="mt-4 border-t border-border pt-3 text-xs">
                  {step.foot}
                </div>
              )}
            </div>
            {!last && (
              <span
                aria-hidden="true"
                className="absolute left-1/2 top-full z-10 grid size-6 -translate-x-1/2 place-items-center text-primary-text lg:left-full lg:top-1/2 lg:-translate-y-1/2 lg:translate-x-0"
              >
                <ArrowDown className="size-4 lg:hidden" />
                <ArrowRight className="hidden size-4 lg:block" />
              </span>
            )}
            {!last && <span className="sr-only">{connector}</span>}
          </li>
        );
      })}
    </ol>
  );
}
