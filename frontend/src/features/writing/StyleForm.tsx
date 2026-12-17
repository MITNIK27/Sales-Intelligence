import { FileUp, MessageSquareText, SlidersHorizontal } from "lucide-react";
import { useRef, useState, type ComponentRef } from "react";

import type {
  PersonalDetail,
  WritingProfile,
  WritingStyleScope,
} from "@/api/types";
import { FormSection } from "@/components/FormSection";
import { Segmented } from "@/components/Segmented";
import { SimpleSelect } from "@/components/SimpleSelect";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import { Label } from "@/components/ui/label";
import { Textarea } from "@/components/ui/textarea";
import {
  checkStyleText,
  proposeWritingStyle,
  readStyleFile,
} from "@/features/writing/api";
import {
  MAX_LINES,
  MIN_LINES,
  TONE_OPTIONS,
  missingFields,
  splitList,
  type StyleForm as Form,
} from "@/features/writing/writingStyle";

const KIND_LABEL: Record<PersonalDetail["kind"], string> = {
  name: "Name",
  email: "Email",
  phone: "Phone",
};

// The "teach it how you write" form. The person writes freely and pastes or uploads a few of their
// own emails, then fills the few fields every email needs. Before anything goes to the model, the
// code looks for names, emails and phone numbers; the person replaces them or keeps them.
export function StyleForm({
  scope,
  initial,
  onProposed,
  onCancel,
}: {
  scope: WritingStyleScope;
  initial: Form;
  onProposed: (profile: WritingProfile) => void;
  // Absent the first time, when there is nothing to go back to.
  onCancel?: () => void;
}) {
  const [form, setForm] = useState<Form>(initial);
  const [found, setFound] = useState<PersonalDetail[] | null>(null);
  const [replaced, setReplaced] = useState<{
    description: string;
    examples: string[];
  } | null>(null);
  const [busy, setBusy] = useState<"check" | "write" | "file" | null>(null);
  const [error, setError] = useState<string | null>(null);
  const [showMissing, setShowMissing] = useState(false);
  const fileInput = useRef<ComponentRef<"input">>(null);

  const missing = missingFields(form);
  const set = <K extends keyof Form>(key: K, value: Form[K]) => {
    setForm((f) => ({ ...f, [key]: value }));
    setFound(null);
  };
  const setExample = (i: number, value: string) =>
    set(
      "examples",
      form.examples.map((e, j) => (j === i ? value : e)),
    );

  async function upload(file: File) {
    setBusy("file");
    setError(null);
    try {
      const { text } = await readStyleFile(file);
      const slot = form.examples.findIndex((e) => !e.trim());
      setExample(slot === -1 ? form.examples.length - 1 : slot, text);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not read that file.",
      );
    } finally {
      setBusy(null);
      if (fileInput.current) fileInput.current.value = "";
    }
  }

  async function write(
    text: { description: string; examples: string[] },
    keep: boolean,
  ) {
    setBusy("write");
    setError(null);
    try {
      const profile = await proposeWritingStyle({
        scope,
        description: text.description.trim(),
        example_emails: text.examples.map((e) => e.trim()).filter(Boolean),
        tone: form.tone,
        max_lines: form.max_lines,
        greeting: form.greeting.trim(),
        sign_off: form.sign_off.trim(),
        preferred_ask: form.preferred_ask.trim(),
        audience_roles: splitList(form.roles),
        keep_personal_details: keep,
      });
      onProposed(profile);
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "The style could not be written.",
      );
    } finally {
      setBusy(null);
    }
  }

  async function submit() {
    if (missing.length) {
      setShowMissing(true);
      return;
    }
    setBusy("check");
    setError(null);
    const examples = form.examples.filter((e) => e.trim());
    try {
      const check = await checkStyleText(form.description, examples);
      if (check.found.length) {
        setFound(check.found);
        setReplaced({
          description: check.description,
          examples: check.example_emails,
        });
        setBusy(null);
        return;
      }
    } catch (err) {
      setError(
        err instanceof Error ? err.message : "Could not check the text.",
      );
      setBusy(null);
      return;
    }
    await write({ description: form.description, examples }, false);
  }

  const label = "text-sm font-semibold";
  return (
    <div className="space-y-6">
      <FormSection
        icon={MessageSquareText}
        title="How you write"
        description="In your own words, and with a few emails you have sent. The more it sees, the closer it gets."
      >
        <div className="space-y-4">
          <div>
            <Label htmlFor="style-description" className={label}>
              Describe how you write
            </Label>
            <p className="mb-2 text-xs text-muted-foreground">
              For example: "I keep it short. I never pitch in the first line. I
              sign off with my first name."
            </p>
            <Textarea
              id="style-description"
              rows={5}
              maxLength={4000}
              value={form.description}
              onChange={(e) => set("description", e.target.value)}
            />
          </div>
          {form.examples.map((example, i) => (
            <div key={i}>
              <Label htmlFor={`style-example-${i}`} className={label}>
                Example email {i + 1}{" "}
                <span className="font-normal text-muted-foreground">
                  (optional)
                </span>
              </Label>
              <Textarea
                id={`style-example-${i}`}
                rows={5}
                maxLength={4000}
                value={example}
                onChange={(e) => setExample(i, e.target.value)}
                placeholder="Paste an email you wrote, or upload one below."
              />
            </div>
          ))}
          <div className="flex flex-wrap items-center gap-3">
            <input
              ref={fileInput}
              type="file"
              accept=".txt,.eml,.docx"
              className="sr-only"
              id="style-file"
              onChange={(e) => {
                const file = e.target.files?.[0];
                if (file) void upload(file);
              }}
            />
            <Button
              type="button"
              variant="action"
              disabled={busy !== null}
              onClick={() => fileInput.current?.click()}
            >
              <FileUp className="size-4" aria-hidden="true" />
              {busy === "file" ? "Reading…" : "Upload an email"}
            </Button>
            <span className="text-xs text-muted-foreground">
              A .txt, .eml or .docx file of up to 1 MB. It fills the next empty
              box.
            </span>
          </div>
        </div>
      </FormSection>

      <FormSection
        icon={SlidersHorizontal}
        title="What every email needs"
        description="These are followed exactly."
      >
        <div className="grid gap-4 sm:grid-cols-2">
          <div>
            <span className={label}>Tone</span>
            <div className="mt-2">
              <Segmented
                label="Tone"
                options={TONE_OPTIONS}
                value={form.tone}
                onChange={(tone) => set("tone", tone)}
              />
            </div>
          </div>
          <div>
            <span className={label}>Longest email</span>
            <div className="mt-2 w-40">
              <SimpleSelect
                label="Longest email, in lines"
                value={String(form.max_lines)}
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
          <div>
            <Label htmlFor="style-greeting" className={label}>
              Greeting
            </Label>
            <Input
              id="style-greeting"
              className="mt-2"
              maxLength={80}
              value={form.greeting}
              onChange={(e) => set("greeting", e.target.value)}
              placeholder="Hi"
            />
          </div>
          <div>
            <Label htmlFor="style-ask" className={label}>
              The ask you prefer
            </Label>
            <Input
              id="style-ask"
              className="mt-2"
              maxLength={200}
              value={form.preferred_ask}
              onChange={(e) => set("preferred_ask", e.target.value)}
              placeholder="a 20-minute call"
            />
          </div>
          <div>
            <Label htmlFor="style-sign-off" className={label}>
              Sign-off
            </Label>
            <Textarea
              id="style-sign-off"
              className="mt-2"
              rows={2}
              maxLength={200}
              value={form.sign_off}
              onChange={(e) => set("sign_off", e.target.value)}
              placeholder={"Best,\nSam"}
            />
          </div>
          <div>
            <Label htmlFor="style-roles" className={label}>
              Who you usually write to{" "}
              <span className="font-normal text-muted-foreground">
                (optional)
              </span>
            </Label>
            <Textarea
              id="style-roles"
              className="mt-2"
              rows={2}
              value={form.roles}
              onChange={(e) => set("roles", e.target.value)}
              placeholder="CIO, Head of IT"
            />
          </div>
        </div>
      </FormSection>

      {found && replaced && (
        <section
          className="border border-warning bg-card p-5"
          aria-live="polite"
        >
          <h3 className="font-bold">
            Names, emails or phone numbers were found
          </h3>
          <p className="mt-1 text-sm text-muted-foreground">
            What you write here is sent to Google Gemini to draft your style.
            Replace these with placeholders such as [name], or keep them if you
            are happy to send them.
          </p>
          <ul className="mt-3 flex flex-wrap gap-2 text-sm">
            {found.map((f) => (
              <li key={`${f.kind}-${f.text}`} className="bg-muted px-2 py-1">
                <span className="text-muted-foreground">
                  {KIND_LABEL[f.kind]}:
                </span>{" "}
                {f.text}
              </li>
            ))}
          </ul>
          <div className="mt-4 flex flex-wrap gap-2">
            <Button
              disabled={busy !== null}
              onClick={() => {
                // The boxes show the replaced text too, so what was sent is what is on screen.
                let next = 0;
                const examples = form.examples.map((e) =>
                  e.trim() ? (replaced.examples[next++] ?? e) : e,
                );
                setForm({
                  ...form,
                  description: replaced.description,
                  examples,
                });
                void write(replaced, false);
              }}
            >
              Replace them and continue
            </Button>
            <Button
              variant="outline"
              disabled={busy !== null}
              onClick={() =>
                void write(
                  {
                    description: form.description,
                    examples: form.examples.filter((e) => e.trim()),
                  },
                  true,
                )
              }
            >
              Keep them and continue
            </Button>
          </div>
        </section>
      )}

      {error && (
        <p role="alert" className="text-sm text-destructive">
          {error}
        </p>
      )}
      {showMissing && missing.length > 0 && (
        <p role="alert" className="text-sm text-destructive">
          Still needed: {missing.join(", ")}.
        </p>
      )}

      {!found && (
        <div className="flex flex-wrap items-center gap-3">
          <Button disabled={busy !== null} onClick={() => void submit()}>
            {busy === "write"
              ? "Writing your style…"
              : busy === "check"
                ? "Checking…"
                : "Write my style"}
          </Button>
          {onCancel && (
            <Button
              variant="outline"
              disabled={busy !== null}
              onClick={onCancel}
            >
              Cancel
            </Button>
          )}
          <span className="text-xs text-muted-foreground">
            {busy === "write"
              ? "This takes up to a minute."
              : "Nothing is used until you approve it."}
          </span>
        </div>
      )}
    </div>
  );
}
