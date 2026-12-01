import { ChevronDown } from "lucide-react";
import { useState } from "react";

import type { RoleCategory } from "@/api/types";
import { Checkbox } from "@/components/Checkbox";
import { Button } from "@/components/ui/button";
import { Input } from "@/components/ui/input";
import {
  Popover,
  PopoverContent,
  PopoverTrigger,
} from "@/components/ui/popover";

// Same shape as the offerings picker: a button that opens a checklist, so a long list never takes
// room on the page. Choosing nothing is a real answer here — it means every role is a target.
export function roleSelectionSummary(
  categories: RoleCategory[],
  selectedIds: Set<string>,
): string {
  const chosen = categories.filter((category) => selectedIds.has(category.id));
  if (chosen.length === 0) return "All roles";
  if (chosen.length === 1) return chosen[0].name;
  return `${chosen.length} roles selected`;
}

// A small form at the bottom of the list: a new role, added on the spot and chosen straight away.
function AddRole({
  onAdd,
}: {
  onAdd: (name: string, titles: string) => Promise<void>;
}) {
  const [name, setName] = useState("");
  const [titles, setTitles] = useState("");
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState<string | null>(null);

  async function submit() {
    if (!name.trim()) return;
    setBusy(true);
    setError(null);
    try {
      await onAdd(name.trim(), titles.trim());
      setName("");
      setTitles("");
    } catch (err) {
      setError(err instanceof Error ? err.message : "Could not add the role.");
    } finally {
      setBusy(false);
    }
  }

  return (
    <div className="flex flex-col gap-2 border-t border-border p-3">
      <p className="text-xs font-semibold text-muted-foreground">Add a role</p>
      <Input
        aria-label="New role name"
        placeholder="Role, for example Head of Logistics"
        value={name}
        onChange={(event) => setName(event.target.value)}
        className="h-8"
      />
      <Input
        aria-label="Example job titles"
        placeholder="Example titles, separated by commas"
        value={titles}
        onChange={(event) => setTitles(event.target.value)}
        className="h-8"
      />
      {error && (
        <p className="text-xs text-destructive" role="alert">
          {error}
        </p>
      )}
      <Button
        type="button"
        size="sm"
        disabled={busy || !name.trim()}
        onClick={submit}
      >
        {busy ? "Adding…" : "Add and choose it"}
      </Button>
    </div>
  );
}

export function RoleCategoryMultiSelect({
  categories,
  selectedIds,
  onToggle,
  onAdd,
}: {
  categories: RoleCategory[];
  selectedIds: Set<string>;
  onToggle: (categoryId: string) => void;
  // When given, the list ends with a form to add a role without leaving the page.
  onAdd?: (name: string, titles: string) => Promise<void>;
}) {
  return (
    <Popover>
      <PopoverTrigger asChild>
        <button
          type="button"
          aria-label="Target roles to focus on"
          className="flex h-8 max-w-64 items-center gap-2 border border-border bg-card px-3 text-sm hover:bg-muted focus-visible:outline-2 focus-visible:outline-primary"
        >
          <span className="truncate">
            {roleSelectionSummary(categories, selectedIds)}
          </span>
          <ChevronDown
            className="size-4 shrink-0 text-muted-foreground"
            aria-hidden="true"
          />
        </button>
      </PopoverTrigger>
      <PopoverContent align="start">
        <div className="flex max-h-72 flex-col gap-2 overflow-y-auto p-3">
          {categories.length === 0 && (
            <p className="text-sm text-muted-foreground">
              No roles yet. Add the first one below.
            </p>
          )}
          {categories.map((category) => (
            <label
              key={category.id}
              className="flex cursor-pointer items-center gap-2 text-sm"
            >
              <Checkbox
                checked={selectedIds.has(category.id)}
                onChange={() => onToggle(category.id)}
                label={category.name}
              />
              <span>{category.name}</span>
            </label>
          ))}
        </div>
        {onAdd && <AddRole onAdd={onAdd} />}
      </PopoverContent>
    </Popover>
  );
}
