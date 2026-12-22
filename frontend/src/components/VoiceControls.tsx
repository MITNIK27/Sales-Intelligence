import { Mic } from "lucide-react";

import { Button } from "@/components/ui/button";
import { cn } from "@/lib/utils";

export const SPEECH_NOTE =
  "Speech is turned into text by your browser; nothing is sent until you submit.";

// The microphone inside a text box (the box needs `relative` on its wrapper and room on the right,
// for example `pr-11`). Shown only where the browser can turn speech into text.
export function MicButton({
  listening,
  disabled = false,
  label,
  onClick,
  className,
}: {
  listening: boolean;
  disabled?: boolean;
  label: string;
  onClick: () => void;
  // Where it sits in the box: centred by default; a tall box can put it at the top.
  className?: string;
}) {
  return (
    <button
      type="button"
      onClick={onClick}
      disabled={disabled}
      aria-pressed={listening}
      aria-label={listening ? "Stop listening" : label}
      title={listening ? "Stop listening" : `${label}. ${SPEECH_NOTE}`}
      className={cn(
        "absolute right-1.5 flex size-8 items-center justify-center border text-muted-foreground hover:text-foreground disabled:opacity-50 focus-visible:outline-2 focus-visible:outline-offset-1 focus-visible:outline-primary",
        className ?? "top-1/2 -translate-y-1/2",
        listening
          ? "border-primary bg-primary text-primary-foreground hover:text-primary-foreground"
          : "border-transparent hover:border-border",
      )}
    >
      <Mic className="size-4" aria-hidden="true" />
    </button>
  );
}

// Under the box while listening: what to do, and the two ways to end it. Plain colours, no glow.
export function ListeningBar({
  prompt,
  submitLabel,
  onSubmit,
  onStop,
}: {
  // "Speak your question", "Say the company name", ...
  prompt: string;
  // The same word as the form's own button: "Search", "Look up", "Parse".
  submitLabel: string;
  onSubmit: () => void;
  onStop: () => void;
}) {
  return (
    <div
      className="flex flex-wrap items-center gap-2 border border-border bg-secondary/40 px-3 py-2 text-sm"
      aria-live="polite"
    >
      <span
        className="size-2 shrink-0 animate-pulse bg-primary motion-reduce:animate-none"
        aria-hidden="true"
      />
      <span className="flex-1">
        Listening. {prompt}, then press {submitLabel} when it is right. Pauses
        are fine.
      </span>
      <Button type="button" size="xs" onClick={onSubmit}>
        {submitLabel}
      </Button>
      <Button type="button" size="xs" variant="ghost" onClick={onStop}>
        Stop
      </Button>
    </div>
  );
}

// A speech problem in plain words, under the box.
export function SpeechError({ message }: { message: string | null }) {
  if (!message) return null;
  return (
    <p className="text-sm text-destructive" role="alert">
      {message}
    </p>
  );
}
