import type { RoleCategoryHistoryItem } from "@/api/types";

const ACTION_LABEL: Record<string, string> = {
  created: "Added",
  updated: "Edited",
  deleted: "Deleted",
  restored: "Restored",
};

export function historyActionLabel(action: string): string {
  return ACTION_LABEL[action] ?? action;
}

// "Edited" in plain text for a screen reader and for the colour-blind: the action is always a word,
// never only a colour.
export function historyTone(action: string): "good" | "warn" | "bad" | "idle" {
  if (action === "deleted") return "bad";
  if (action === "updated") return "warn";
  if (action === "created" || action === "restored") return "good";
  return "idle";
}

// What to say about a deletion that can no longer be undone.
export function restoreHint(item: RoleCategoryHistoryItem): string | null {
  if (item.action !== "deleted") return null;
  return item.can_restore
    ? "Put this category back, exactly as it was."
    : "Already put back, or its name is in use again.";
}

// The words for a new role added from a search: the name, and the example titles that the people
// search will look for (the role categories page asks for them after "e.g.").
export function newRoleDescription(titles: string): string | null {
  const cleaned = titles
    .split(/[,;\n]/)
    .map((title) => title.trim())
    .filter(Boolean);
  return cleaned.length > 0 ? `e.g. ${cleaned.join(", ")}` : null;
}
