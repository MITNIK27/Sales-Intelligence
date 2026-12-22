import type {
  BusinessUnit,
  LibraryDocument,
  DriveAccessMode,
  DriveFileInfo,
  DriveFileState,
  DriveLinkKind,
  DriveSourceInfo,
  DriveSyncResult,
} from "@/api/types";
import { ordinal, plural, timeAgo } from "@/lib/format";

export const BUSINESS_UNITS: BusinessUnit[] = [
  "storage",
  "servicenow",
  "salesforce",
  "bfsi",
  "aile",
  "other",
];

// Used when the server has not answered yet; the server's own labels win once it has.
export const BUSINESS_UNIT_LABEL: Record<BusinessUnit, string> = {
  storage: "Storage",
  servicenow: "ServiceNow",
  salesforce: "Salesforce",
  bfsi: "BFSI",
  aile: "AI Led Engineering",
  other: "Other",
};

export const KIND_LABEL: Record<DriveLinkKind, string> = {
  doc: "Google Doc",
  slides: "Slides deck",
  sheet: "Sheet",
  file: "Drive file",
  folder: "Folder",
  unsupported: "Not a Drive link",
};

export const FILE_STATE_LABEL: Record<DriveFileState, string> = {
  synced: "In the library",
  skipped: "Not read",
  failed: "Failed",
  removed: "Gone from Drive",
  excluded: "Taken out",
  waiting: "Found, not read yet",
};

const FILE_STATE_ORDER: DriveFileState[] = [
  "synced",
  "waiting",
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
  if (result.waiting) parts.push(`${result.waiting} found, not read yet`);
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

// --- Phase 13: one clear state per link and per file -------------------------------------------

// How a state looks. Plain theme colours only: no gradients.
export type Tone = "muted" | "active" | "ok" | "warn" | "bad";

export const TONE_CLASS: Record<Tone, string> = {
  muted: "bg-muted text-muted-foreground",
  active: "bg-accent text-primary-text",
  ok: "bg-chip-success-bg text-chip-success-fg",
  warn: "bg-chip-warning-bg text-chip-warning-fg",
  bad: "bg-destructive/10 text-destructive",
};

export type Shown = { label: string; tone: Tone; detail: string | null };

export { ordinal };

// The one state a link is in, most pressing first: being checked, paused, never opened, not
// shared, documents still being read, files found but not read, ready, nothing readable.
// `checkingId` is the link the running check is on, if any.
export function linkState(
  source: Pick<
    DriveSourceInfo,
    | "id"
    | "kind"
    | "enabled"
    | "access_state"
    | "last_checked_at"
    | "files"
    | "reading"
  >,
  checkingId: string | null = null,
): Shown {
  const files = source.files;
  const reading = source.reading ?? {};
  if (checkingId === source.id)
    return { label: "Checking now", tone: "active", detail: null };
  if (!source.enabled)
    return {
      label: "Paused",
      tone: "muted",
      detail: "Not read until resumed.",
    };
  if (source.kind === "unsupported" || source.access_state === "unsupported")
    return { label: "Not a Drive link", tone: "muted", detail: null };
  if (source.access_state === "pending" || !source.last_checked_at)
    return {
      label: "Never checked",
      tone: "muted",
      detail: "Press Check to read it for the first time.",
    };
  if (source.access_state === "not_shared")
    return { label: "Not shared", tone: "bad", detail: null };
  if (source.access_state === "error")
    return { label: "Could not be opened", tone: "bad", detail: null };
  const now = reading.processing ?? 0;
  const queued = reading.queued ?? 0;
  if (now + queued > 0) {
    const parts = [];
    if (now) parts.push(`${now} being read now`);
    if (queued)
      parts.push(`${queued} waiting ${plural(queued, "its", "their")} turn`);
    return { label: "Being read", tone: "active", detail: parts.join(" · ") };
  }
  const waiting = files.waiting ?? 0;
  if (waiting > 0)
    return {
      label: "Found, not read yet",
      tone: "warn",
      detail: `${waiting} ${plural(waiting, "file")} found but not read yet. Check again to read ${plural(waiting, "it", "them")}.`,
    };
  const ready = files.synced ?? 0;
  if (ready > 0)
    return {
      label: "Ready",
      tone: "ok",
      detail: `${ready} in the library, searchable`,
    };
  const unreadable = (files.skipped ?? 0) + (files.failed ?? 0);
  if (unreadable > 0)
    return {
      label: "Nothing readable",
      tone: "warn",
      detail: `${unreadable} ${plural(unreadable, "file")} not read. Open it to see why.`,
    };
  return { label: "Nothing found", tone: "muted", detail: null };
}

export type SourceGroup = {
  source: DriveSourceInfo;
  // Every link found inside it (and inside those), in order: shown folded under it.
  found: DriveSourceInfo[];
};

// People's own links, each with the links found inside its sheets folded under it.
export function groupSources(sources: DriveSourceInfo[]): SourceGroup[] {
  const ids = new Set(sources.map((s) => s.id));
  const groups: SourceGroup[] = [];
  let current: SourceGroup | null = null;
  for (const source of orderSources(sources)) {
    const top = source.found_via_id === null || !ids.has(source.found_via_id);
    if (top || current === null) {
      current = { source, found: [] };
      groups.push(current);
    } else {
      current.found.push(source);
    }
  }
  return groups;
}

// "19 links found · 11 ready · 8 not shared" for the folded line under a sheet.
export function foundSummary(
  found: DriveSourceInfo[],
  checkingId: string | null = null,
): string {
  const counts = new Map<string, number>();
  for (const source of found) {
    const { label } = linkState(source, checkingId);
    counts.set(label, (counts.get(label) ?? 0) + 1);
  }
  return [
    `${found.length} ${plural(found.length, "link")} found`,
    ...[...counts].map(([label, n]) => `${n} ${label.toLowerCase()}`),
  ].join(" · ");
}

// One line for every unshared link in a group, instead of the same paragraph under each.
export function sharingNote(
  found: DriveSourceInfo[],
  reader: { access: DriveAccessMode; email: string | null },
): string | null {
  const unshared = found.filter(
    (s) => s.enabled && s.access_state === "not_shared",
  ).length;
  if (unshared === 0) return null;
  const these =
    unshared === 1
      ? "1 link is not shared"
      : `${unshared} links are not shared`;
  if (reader.access === "user")
    return reader.email
      ? `${these} with ${reader.email}. Ask the owners to share them with you (Viewer), or ask someone who can open them to press Check.`
      : `${these} with the person who last checked. Ask the owners to share them (Viewer), then check again.`;
  return reader.email
    ? `${these} with ${reader.email}. Ask the owners to share them with it (Viewer), then check again.`
    : `${these} with the Sales Intelligence account. Ask the owners to share them, then check again.`;
}

// Where one file is: for a file in the library, how its reading is going; otherwise what the
// check did with it.
export function fileStatus(
  file: Pick<DriveFileInfo, "state" | "document_status" | "queue_position">,
): Shown {
  if (file.state === "synced") {
    if (file.document_status === "queued")
      return {
        label: file.queue_position
          ? `Waiting to be read, ${ordinal(file.queue_position)} in line`
          : "Waiting to be read",
        tone: "active",
        detail: null,
      };
    if (file.document_status === "processing")
      return { label: "Being read now", tone: "active", detail: null };
    if (file.document_status === "failed")
      return {
        label: "Could not be read",
        tone: "bad",
        detail: "Open it in the library to see why.",
      };
    return { label: "Ready", tone: "ok", detail: null };
  }
  const tone: Record<Exclude<DriveFileState, "synced">, Tone> = {
    waiting: "warn",
    failed: "bad",
    skipped: "muted",
    removed: "muted",
    excluded: "muted",
  };
  return {
    label: FILE_STATE_LABEL[file.state],
    tone: tone[file.state],
    detail: null,
  };
}

export type FileFolder = {
  // The subfolder below the link ("BFSI / 2026"), or null for the files at the top.
  path: string | null;
  files: DriveFileInfo[];
};

// A link's files by the subfolder they sit in, top-level files first, then folders by path.
export function fileFolders(files: DriveFileInfo[]): FileFolder[] {
  const byPath = new Map<string | null, DriveFileInfo[]>();
  for (const file of files) {
    const path = file.folder_path ?? null;
    byPath.set(path, [...(byPath.get(path) ?? []), file]);
  }
  return [...byPath]
    .map(([path, list]) => ({
      path,
      files: [...list].sort((a, b) => a.name.localeCompare(b.name)),
    }))
    .sort((a, b) =>
      a.path === null ? -1 : b.path === null ? 1 : a.path.localeCompare(b.path),
    );
}

// "12 files · 9 ready · 2 waiting · 1 failed" for a folder of files.
export function filesLine(files: DriveFileInfo[]): string {
  const counts = new Map<string, number>();
  for (const file of files) {
    const { label } = fileStatus(file);
    const key = label.startsWith("Waiting to be read")
      ? "waiting to be read"
      : label.toLowerCase();
    counts.set(key, (counts.get(key) ?? 0) + 1);
  }
  return [
    `${files.length} ${plural(files.length, "file")}`,
    ...[...counts].map(([label, n]) => `${n} ${label}`),
  ].join(" · ");
}
