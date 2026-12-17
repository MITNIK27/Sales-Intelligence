import type { CompanyConfirmResult } from "@/api/types";

// What Confirm Company did and did not do, from the two steps it runs after confirming. The
// backend gives a reason for every step it skipped; this turns the reasons into plain sentences so
// "no pitches appeared" is never left unexplained.
const REASON: Record<string, string> = {
  "no product specified":
    "No offering was chosen, so no pitches were built. Choose an offering and build one from a person's card.",
  "no primary-target contacts identified":
    "No contact matched a target role, so no pitches were built. Check the People tab.",
  "no contacts to classify":
    "There are no contacts yet, so roles were not worked out. Find people or add someone.",
  "role classification did not run":
    "Roles were not worked out, so no pitches were built.",
};

function reasonOf(step: Record<string, unknown> | undefined): string | null {
  const raw = step?.skipped_reason;
  if (typeof raw !== "string" || !raw) return null;
  return REASON[raw] ?? raw.charAt(0).toUpperCase() + raw.slice(1) + ".";
}

function builtNote(step: Record<string, unknown> | undefined): string | null {
  const built = step?.pitches_built;
  if (typeof built !== "number" || built < 1) return null;
  return built === 1
    ? "A pitch is ready to review on the People tab."
    : `${built} pitches are ready to review on the People tab.`;
}

export function confirmNotes(result: CompanyConfirmResult): string[] {
  const notes = [
    builtNote(result.pitching),
    reasonOf(result.role_classification),
    reasonOf(result.pitching),
  ].filter((n): n is string => n !== null);
  return [...new Set(notes)];
}
