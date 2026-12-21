import type {
  BusinessUnit,
  LibraryDocument,
  DriveAccess,
  DriveAccessMode,
  DriveFileState,
  DriveLinkKind,
  DriveSourceInfo,
  DriveSyncResult,
} from "@/api/types";
import { plural, timeAgo } from "@/lib/format";

export const BUSINESS_UNITS: BusinessUnit[] = [
  "storage",
  "servicenow",
  "salesforce",
  "bfsi",
  "aile",
];

// Used when the server has not answered yet; the server's own labels win once it has.
export const BUSINESS_UNIT_LABEL: Record<BusinessUnit, string> = {
  storage: "Storage",
  servicenow: "ServiceNow",
  salesforce: "Salesforce",
  bfsi: "BFSI",
  aile: "AI Led Engineering",
};

export const KIND_LABEL: Record<DriveLinkKind, string> = {
  doc: "Google Doc",
  slides: "Slides deck",
  sheet: "Sheet",
  file: "Drive file",
  folder: "Folder",
  unsupported: "Not a Drive link",
};

export const ACCESS_LABEL: Record<DriveAccess, string> = {
  pending: "Not checked yet",
  ok: "Read",
  not_shared: "Not shared yet",
  unsupported: "Not read",
  error: "Could not be read",
};

// Plain classes only: no gradients, tokens from the theme.
export const ACCESS_CLASS: Record<DriveAccess, string> = {
  pending: "bg-muted text-muted-foreground",
  ok: "bg-accent text-primary-text",
  not_shared: "bg-destructive/10 text-destructive",
  unsupported: "bg-muted text-muted-foreground",
  error: "bg-destructive/10 text-destructive",
};

export const FILE_STATE_LABEL: Record<DriveFileState, string> = {
  synced: "In the library",
  skipped: "Not read",
  failed: "Failed",
  removed: "Gone from Drive",
  excluded: "Taken out",
};

const FILE_STATE_ORDER: DriveFileState[] = [
  "synced",
  "failed",
  "skipped",
  "removed",
  "excluded",
];

// "3 in the library · 1 failed" for a link's row; empty before its first check.
export function filesSummary(files: DriveSourceInfo["files"]): string {
  return FILE_STATE_ORDER.filter((state) => (files[state] ?? 0) > 0)
    .map((state) => `${files[state]} ${FILE_STATE_LABEL[state].toLowerCase()}`)
    .join(" · ");
}

// What a person should do about a link, when there is something to do. `reader` is whose access
// could not open it: the server's own account (service account), or the person who last checked.
export function nextStep(
  source: DriveSourceInfo,
  reader: { access: DriveAccessMode; email: string | null },
): string | null {
  if (source.access_state === "not_shared") {
    if (reader.access === "user") {
      return reader.email
        ? `${reader.email} cannot open it. Ask its owner to share it with you (Viewer), or ask someone who can open it to press Check now.`
        : "The last check could not open it. Ask its owner to share it with you (Viewer), then check again.";
    }
    return reader.email
      ? `Ask its owner to share it with ${reader.email} (Viewer), then check again.`
      : "Ask its owner to share it with the Sales Intelligence account, then check again.";
  }
  if (source.access_state === "unsupported") return source.last_status;
  if (source.access_state === "error") return source.last_status;
  return null;
}

// The last check in one line: "2 new · 1 changed · 5 unchanged · 1 not shared".
export function resultSummary(result: DriveSyncResult): string {
  const parts: string[] = [];
  if (result.new) parts.push(`${result.new} new`);
  if (result.changed) parts.push(`${result.changed} changed`);
  if (result.unchanged) parts.push(`${result.unchanged} unchanged`);
  if (result.failed) parts.push(`${result.failed} failed`);
  if (result.skipped) parts.push(`${result.skipped} not read`);
  if (result.removed) parts.push(`${result.removed} gone from Drive`);
  if (result.not_shared) parts.push(`${result.not_shared} not shared`);
  if (result.links_found)
    parts.push(
      `${result.links_found} ${plural(result.links_found, "link")} found in sheets`,
    );
  const line = parts.length ? parts.join(" · ") : "Nothing to read.";
  if (result.stopped)
    return `${parts.length ? `${line}. ` : ""}Stopped before the end; check again to carry on with the rest.`;
  if (result.access_ran_out)
    return `${parts.length ? `${line}. ` : ""}Google access ran out before the end; press Check now again for the rest.`;
  return result.stopped_at_limit
    ? `${line}. Stopped at the limit for one check; the rest is read next time.`
    : line;
}

// People's own links first, each followed by the links found inside it.
export function orderSources(sources: DriveSourceInfo[]): DriveSourceInfo[] {
  const byParent = new Map<string | null, DriveSourceInfo[]>();
  for (const source of sources) {
    const key = source.found_via_id;
    byParent.set(key, [...(byParent.get(key) ?? []), source]);
  }
  const out: DriveSourceInfo[] = [];
  const seen = new Set<string>();
  function visit(parent: string | null) {
    for (const source of byParent.get(parent) ?? []) {
      if (seen.has(source.id)) continue;
      seen.add(source.id);
      out.push(source);
      visit(source.id);
    }
  }
  visit(null);
  // Anything whose parent is not in the list (should not happen) still shows, at the end.
  for (const source of sources) if (!seen.has(source.id)) out.push(source);
  return out;
}

// "From Drive · Storage · changed 3 days ago" for a document read from Drive.
export function driveLine(
  doc: Pick<LibraryDocument, "business_unit" | "source_modified_at">,
  now: number = Date.now(),
): string {
  const parts = ["From Drive"];
  if (doc.business_unit) parts.push(BUSINESS_UNIT_LABEL[doc.business_unit]);
  if (doc.source_modified_at)
    parts.push(`changed ${timeAgo(doc.source_modified_at, now)}`);
  return parts.join(" · ");
}

const DRIVE_ID = /(?:\/d\/|\/folders\/|[?&]id=)([\w-]{10,})/;

// What a link is called before Drive has told us its title: "Slides deck 1JbJz78E…" rather than
// the whole address (which is in the tooltip and behind "Open").
export function sourceName(
  source: Pick<DriveSourceInfo, "title" | "url" | "kind">,
): string {
  if (source.title) return source.title;
  const id = DRIVE_ID.exec(source.url)?.[1];
  if (id && source.kind !== "unsupported") {
    return `${KIND_LABEL[source.kind]} ${id.slice(0, 8)}…`;
  }
  const parts = /^https?:\/\/([^/?#]+)([^?#]*)/.exec(source.url);
  if (!parts) return source.url;
  const path = parts[2].length > 40 ? `${parts[2].slice(0, 40)}…` : parts[2];
  return `${parts[1]}${path}`;
}
