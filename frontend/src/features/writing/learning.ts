import type { Learning, LearningCadence, LearningRun } from "@/api/types";

// Plain words for "Learn from my edits". Kept apart from the screen so they can be tested.

export const CADENCE_OPTIONS: { id: LearningCadence; label: string }[] = [
  { id: "every_5", label: "After every 5 emails" },
  { id: "weekly", label: "Weekly" },
  { id: "monthly", label: "Monthly" },
  { id: "manual", label: "Only when I ask" },
];

export const CADENCE_LABEL: Record<LearningCadence, string> = {
  every_5: "after every 5 emails",
  weekly: "weekly",
  monthly: "monthly",
  manual: "only when they ask",
};

// 0.234 -> "23%"
export function percent(share: number): string {
  return `${Math.round(share * 100)}%`;
}

const MONTHS = [
  "Jan",
  "Feb",
  "Mar",
  "Apr",
  "May",
  "Jun",
  "Jul",
  "Aug",
  "Sep",
  "Oct",
  "Nov",
  "Dec",
];

// "2026-12" -> "Dec 2026"
export function monthLabel(month: string): string {
  const [year, number] = month.split("-");
  return `${MONTHS[Number(number) - 1] ?? number} ${year}`;
}

// When the next reading happens, in one sentence.
export function nextRunText(learning: Learning): string {
  if (!learning.learn_from_edits)
    return "Learning is off. Your edits are kept but not read.";
  if (learning.waiting)
    return "Reading your edits now. The result appears here in a minute or so.";
  switch (learning.cadence) {
    case "every_5": {
      const left = Math.max(
        0,
        learning.every_n_sent - learning.sent_since_last,
      );
      return left === 0
        ? "Your edits will be read with the next email you send."
        : `Your edits will be read after ${left} more sent email${left === 1 ? "" : "s"}.`;
    }
    case "weekly":
      return "Your edits are read once a week, when you have sent something new.";
    case "monthly":
      return "Your edits are read once a month, when you have sent something new.";
    default:
      return "Your edits are read only when you press Learn now.";
  }
}

// What the last reading found, in one sentence.
export function runText(run: LearningRun, proposed: number): string {
  if (run.status === "failed")
    return run.error ?? "The last reading did not work.";
  if (run.status === "no_edits")
    return "The last reading found no edited emails to learn from. Nothing was sent to the model.";
  const read = `${run.draft_ids.length} email${run.draft_ids.length === 1 ? "" : "s"}`;
  return proposed
    ? `The last reading looked at ${read} and suggested the rules below.`
    : `The last reading looked at ${read} and found nothing new.`;
}
