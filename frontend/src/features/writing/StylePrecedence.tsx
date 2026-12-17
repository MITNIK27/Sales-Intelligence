import { ChevronRight, Cog, UserRound, UsersRound } from "lucide-react";
import { Fragment } from "react";

import { FlowSteps } from "@/components/FlowSteps";
import { STYLE_ORDER, type StyleSource } from "@/features/writing/writingStyle";
import { cn } from "@/lib/utils";

const ICON = { mine: UserRound, team: UsersRound, built_in: Cog };

// Which style writes an email: the person's own, else the team's default, else the built-in one.
// `inUse` marks the one used for the signed-in person; without it the order is shown on its own.
// `compact` draws one slim row, for pages where this is a reminder rather than the subject.
export function StylePrecedence({
  inUse,
  compact = false,
}: {
  inUse?: StyleSource;
  compact?: boolean;
}) {
  if (compact) {
    return (
      <ol
        aria-label="Which style writes your emails, in order"
        className="flex flex-wrap items-center gap-2"
      >
        {STYLE_ORDER.map((s, i) => {
          const Icon = ICON[s.id];
          const used = s.id === inUse;
          return (
            <Fragment key={s.id}>
              {i > 0 && (
                <li aria-hidden="true" className="text-muted-foreground">
                  <ChevronRight className="size-4" />
                </li>
              )}
              <li
                title={s.text}
                className={cn(
                  "flex items-center gap-2 border px-3 py-2 text-sm",
                  used
                    ? "border-primary bg-card font-semibold text-primary-text"
                    : "border-border bg-card text-muted-foreground",
                )}
              >
                <Icon className="size-4 shrink-0" aria-hidden="true" />
                {s.title}
                {used && (
                  <span className="bg-primary px-2 py-0.5 text-xs font-semibold text-primary-foreground">
                    In use
                  </span>
                )}
              </li>
            </Fragment>
          );
        })}
      </ol>
    );
  }
  return (
    <FlowSteps
      label="Which style writes your emails, in order"
      connector="If there is none, then"
      steps={STYLE_ORDER.map((s) => ({
        icon: ICON[s.id],
        title: s.title,
        text: s.text,
        highlight: s.id === inUse,
        foot:
          s.id === inUse ? (
            <span className="font-semibold text-primary-text">
              Writes your emails today
            </span>
          ) : undefined,
      }))}
    />
  );
}
