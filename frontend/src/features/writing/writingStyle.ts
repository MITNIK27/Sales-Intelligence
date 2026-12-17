import type {
  BuiltInStyle,
  DraftType,
  StyleFields,
  WritingProfile,
  WritingStyles,
  WritingStyleStatus,
  WritingTone,
} from "@/api/types";

// Plain words for the writing-style page. Kept apart from the screen so they can be tested.

export const MIN_LINES = 4;
export const MAX_LINES = 10;
export const MAX_EXAMPLES = 3;

export const TONE_OPTIONS: { id: WritingTone; label: string }[] = [
  { id: "plain", label: "Plain" },
  { id: "warm", label: "Warm" },
  { id: "formal", label: "Formal" },
];

export const STATUS_LABEL: Record<WritingStyleStatus, string> = {
  proposed: "Waiting for your approval",
  approved: "Approved",
  discarded: "Set aside",
};

// The parts of an email a template may leave open, with what fills each one.
export const PLACEHOLDER_HELP: [string, string][] = [
  ["{first_name}", "the person's first name"],
  ["{signal}", "what the company did"],
  ["{need}", "what that suggests they need"],
  ["{offering}", "our offering"],
  ["{proof}", "a result from our documents"],
  ["{ask}", "the next step you ask for"],
  ["{sign_off}", "your sign-off"],
];

export interface StyleForm extends Omit<StyleFields, "audience_roles"> {
  description: string;
  examples: string[];
  // One role per line or separated by commas, as typed.
  roles: string;
}

export function emptyForm(): StyleForm {
  return {
    description: "",
    examples: Array(MAX_EXAMPLES).fill(""),
    tone: "plain",
    max_lines: 7,
    greeting: "Hi",
    sign_off: "",
    preferred_ask: "",
    roles: "",
  };
}

// Starting again begins from the version in use, so a person changes only what they want.
export function formFrom(
  profile: WritingProfile | null | undefined,
): StyleForm {
  if (!profile) return emptyForm();
  const examples = [...profile.example_emails];
  while (examples.length < MAX_EXAMPLES) examples.push("");
  return {
    description: profile.description,
    examples: examples.slice(0, MAX_EXAMPLES),
    tone: profile.tone,
    max_lines: profile.max_lines,
    greeting: profile.greeting,
    sign_off: profile.sign_off,
    preferred_ask: profile.preferred_ask,
    roles: profile.audience_roles.join(", "),
  };
}

// Starting from today's built-in style. It has no sign-off of its own, so that one is left to type.
export function formFromBuiltIn(builtIn: BuiltInStyle): StyleForm {
  return {
    ...emptyForm(),
    description: builtIn.starter.description,
    tone: builtIn.starter.tone,
    max_lines: builtIn.starter.max_lines,
    greeting: builtIn.starter.greeting,
    preferred_ask: builtIn.starter.preferred_ask,
  };
}

// The three places a style can come from, in the order they are used.
export type StyleSource = WritingStyles["in_use"];

export const STYLE_ORDER: { id: StyleSource; title: string; text: string }[] =
  [
    {
      id: "mine",
      title: "Your style",
      text: "Yours, once you approve it.",
    },
    {
      id: "team",
      title: "Team default",
      text: "Set by a manager, for anyone without their own.",
    },
    {
      id: "built_in",
      title: "Built-in style",
      text: "How SI writes when neither exists.",
    },
  ];

// "CIO, Head of IT\nCTO" ->["CIO", "Head of IT", "CTO"], without blanks or repeats.
export function splitList(text: string): string[] {
  const seen = new Set<string>();
  const out: string[] = [];
  for (const part of text.split(/[\n,]/)) {
    const item = part.trim();
    if (item && !seen.has(item.toLowerCase())) {
      seen.add(item.toLowerCase());
      out.push(item);
    }
  }
  return out;
}

// One item per line, for lists where an item may itself hold a comma (rules, phrases).
export function splitLines(text: string): string[] {
  return text
    .split("\n")
    .map((line) => line.trim())
    .filter(Boolean);
}

// What is still needed before the model can be asked, in the words shown next to the button.
export function missingFields(form: StyleForm): string[] {
  const missing: string[] = [];
  const examples = form.examples.filter((e) => e.trim());
  if (!form.description.trim() && examples.length === 0)
    missing.push("how you write, or at least one example email");
  if (!form.greeting.trim()) missing.push("a greeting");
  if (!form.sign_off.trim()) missing.push("a sign-off");
  if (!form.preferred_ask.trim()) missing.push("the ask you prefer");
  return missing;
}

// Which style this person's drafts follow today, in one sentence.
export function inUseText(
  styles: WritingStyles,
  team?: WritingStyles | null,
): string {
  if (styles.in_use === "built_in")
    return "Your emails follow the built-in style until you approve one of your own.";
  const version = [...styles.versions, ...(team?.versions ?? [])].find(
    (v) => v.id === styles.in_use_id,
  );
  const which = version ? ` (version ${version.version})` : "";
  return styles.in_use === "mine"
    ? `Your emails follow your own style${which}.`
    : `Your emails follow the team's default style${which} until you approve one of your own.`;
}

export function proposalOf(versions: WritingProfile[]): WritingProfile | null {
  return versions.find((v) => v.status === "proposed") ?? null;
}

// The newest approved version is the one used.
export function currentOf(versions: WritingProfile[]): WritingProfile | null {
  return (
    [...versions]
      .filter((v) => v.status === "approved")
      .sort((a, b) => b.version - a.version)[0] ?? null
  );
}

// How a version came about, in a few words.
export function versionNote(profile: WritingProfile): string {
  const parts: string[] = [];
  if (profile.change_request) parts.push(`Asked: "${profile.change_request}"`);
  else if (profile.based_on_version)
    parts.push(`Copied from version ${profile.based_on_version}`);
  else parts.push("Written from what you described");
  if (profile.edited) parts.push("edited by hand");
  return parts.join("; ");
}

export function draftTypesIn(
  profile: WritingProfile,
  order: DraftType[],
): DraftType[] {
  return order.filter((t) => profile.templates[t]);
}

// The form with one more example email: in the first empty box, else in place of the last one.
export function withExample(form: StyleForm, text: string | null): StyleForm {
  if (!text) return form;
  const examples = [...form.examples];
  const slot = examples.findIndex((e) => !e.trim());
  examples[slot === -1 ? examples.length - 1 : slot] = text;
  return { ...form, examples };
}
