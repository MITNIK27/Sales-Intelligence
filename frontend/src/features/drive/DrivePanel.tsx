import {
  ChevronDown,
  ChevronRight,
  ExternalLink,
  FileText,
  Folder,
  HardDrive,
  Loader2,
  Pause,
  Play,
  RefreshCw,
  Square,
  Trash2,
} from "lucide-react";
import {
  useCallback,
  useEffect,
  useRef,
  useState,
  type FormEvent,
} from "react";

import type {
  BusinessUnit,
  DriveAccessMode,
  DriveFileInfo,
  DriveSourceInfo,
  DriveStatusInfo,
} from "@/api/types";
import { ApiError } from "@/api/client";
import { useAuth } from "@/auth/AuthProvider";
import { askDrivePermission, loadGoogleScript } from "@/auth/googleDrive";
import { ACTIONS } from "@/auth/types";
import { SimpleSelect } from "@/components/SimpleSelect";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  addDriveSource,
  connectDrive,
  excludeDriveFile,
  getDriveStatus,
  includeDriveFile,
  listDriveFiles,
  listDriveSources,
  removeDriveSource,
  startDriveSync,
  stopDriveSync,
  updateDriveSource,
} from "@/features/drive/api";
import {
  BUSINESS_UNITS,
  BUSINESS_UNIT_LABEL,
  KIND_LABEL,
  TONE_CLASS,
  fileFolders,
  fileStatus,
  filesLine,
  filesSummary,
  foundSummary,
  groupSources,
  linkState,
  nextStep,
  resultSummary,
  sharingNote,
  sourceName,
  type Shown,
  type SourceGroup,
} from "@/features/drive/driveLabels";
import { timeAgo } from "@/lib/format";
import { cn } from "@/lib/utils";

const POLL_MS = 3000;

function message(err: unknown): string {
  return err instanceof Error ? err.message : "That did not work.";
}

// Google Drive links as a source of documents. Each link (a file, a folder or a sheet) is read by
// the worker; what it leads to appears in the library below with a Drive label. Links found inside
// a sheet are listed under it. With DRIVE_ACCESS=user (ADR 0021) a check first asks the person for
// read-only Google access, and the check reads with it. Everyone adds links and checks the ones
// they added; managers and admins check all, stop, pause, change the business unit and remove.
export function DrivePanel({ onChanged }: { onChanged: () => void }) {
  const { can, me } = useAuth();
  const lead = can(ACTIONS.documentsManageDrive);
  const myId = me?.user?.id ?? null;
  const [status, setStatus] = useState<DriveStatusInfo | null>(null);
  const [sources, setSources] = useState<DriveSourceInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      const [nextStatus, nextSources] = await Promise.all([
        getDriveStatus(),
        listDriveSources(),
      ]);
      setStatus(nextStatus);
      setSources(nextSources);
      setError(null);
    } catch (err) {
      setError(message(err));
    }
  }, []);

  useEffect(() => {
    void load();
  }, [load]);

  // While a check runs, poll; when it ends, the library may have new documents too.
  const running = status?.running ?? false;
  useEffect(() => {
    if (!running) return;
    const timer = window.setInterval(() => void load(), POLL_MS);
    return () => window.clearInterval(timer);
  }, [running, load]);
  const wasRunning = useRef(false);
  const changed = useRef(onChanged);
  useEffect(() => {
    changed.current = onChanged;
  }, [onChanged]);
  useEffect(() => {
    if (wasRunning.current && !running) changed.current();
    wasRunning.current = running;
  }, [running]);

  async function act(work: () => Promise<unknown>) {
    setError(null);
    try {
      await work();
      await load();
      onChanged();
    } catch (err) {
      setError(message(err));
    }
  }

  const labels = status?.business_units ?? BUSINESS_UNIT_LABEL;
  const groups = sources ? groupSources(sources) : [];
  // The link the running check is on, so its row can say so.
  const checkingId = running ? (status?.progress?.current ?? null) : null;
  const userAccess = status?.access === "user";
  // Asked once: until this person's read-only permission is kept, Check opens Google's window.
  const needsPermission =
    userAccess && Boolean(status?.ready) && !status?.connected;
  useEffect(() => {
    if (needsPermission) void loadGoogleScript().catch(() => undefined);
  }, [needsPermission]);
  const reader = {
    access: (status?.access ?? "user") as DriveAccessMode,
    email: userAccess
      ? (status?.last_read_as ?? null)
      : (status?.account_email ?? null),
  };

  // The first time (no permission kept yet) Google's window opens straight from the click (browsers
  // block windows opened later); the permission is kept by the server and the check starts. After
  // that Check just starts.
  // `sourceId`: check just that link (and what is found inside it); without it, every link.
  function check(sourceId?: string) {
    void act(async () => {
      if (needsPermission && status?.google_client_id) {
        const code = await askDrivePermission(
          status.google_client_id,
          me?.email ?? null,
        );
        await connectDrive(code);
      }
      try {
        await startDriveSync(sourceId);
      } catch (err) {
        // The kept permission is gone (it stopped working): the next Check asks for it again.
        if (err instanceof ApiError && err.status === 409) await load();
        throw err;
      }
    });
  }

  return (
    <Card>
      <CardContent className="flex flex-col gap-4">
        <div className="flex flex-wrap items-start justify-between gap-3">
          <div>
            <h2 className="flex items-center gap-2 text-base font-semibold">
              <HardDrive className="size-4" aria-hidden="true" />
              Google Drive links
            </h2>
            <p className="mt-1 max-w-2xl text-sm text-muted-foreground">
              {userAccess
                ? "Decks, folders and sheets in Drive, read with your own Google access when you press Check now."
                : "Decks, folders and sheets in Drive, read every day and when you press Check now."}
            </p>
          </div>
          <div className="flex flex-col items-end gap-1">
            <div className="flex items-center gap-2">
              {lead && running && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={status?.stop_requested}
                  onClick={() => void act(() => stopDriveSync())}
                >
                  <Square aria-hidden="true" />
                  {status?.stop_requested ? "Stopping…" : "Stop"}
                </Button>
              )}
              {lead && (
                <Button
                  type="button"
                  variant="outline"
                  size="sm"
                  disabled={!status?.ready || running || !sources?.length}
                  onClick={() => check()}
                >
                  {running ? (
                    <Loader2 className="animate-spin" aria-hidden="true" />
                  ) : (
                    <RefreshCw aria-hidden="true" />
                  )}
                  {running ? "Checking…" : "Check all"}
                </Button>
              )}
            </div>
          </div>
        </div>

        <SetupLine status={status} />
        <AddLink
          labels={labels}
          onAdd={(url, unit) => act(() => addDriveSource(url, unit))}
        />

        {error && (
          <p className="text-sm text-destructive" role="alert">
            {error}
          </p>
        )}

        {sources && sources.length > 0 && (
          <ul className="divide-y divide-border border border-border">
            {groups.map((group) => (
              <GroupRow
                key={group.source.id}
                group={group}
                labels={labels}
                reader={reader}
                lead={lead}
                checkingId={checkingId}
                canCheck={(source) =>
                  Boolean(status?.ready) &&
                  !running &&
                  (lead || (myId !== null && source.created_by === myId))
                }
                onCheck={(source) => check(source.id)}
                checkedAt={status?.last_checked_at ?? null}
                onAct={act}
                onFilesChanged={onChanged}
              />
            ))}
          </ul>
        )}
        {sources && sources.length === 0 && (
          <p className="text-sm text-muted-foreground">
            No links yet. Paste the first one above.
          </p>
        )}
      </CardContent>
    </Card>
  );
}

function SetupLine({ status }: { status: DriveStatusInfo | null }) {
  if (!status) return null;
  if (!status.ready) {
    return (
      <p className="border border-border bg-muted px-3 py-2 text-sm">
        <span className="font-semibold">Not reading Drive yet.</span>{" "}
        {status.problem}
      </p>
    );
  }
  const progress = status.progress;
  const line = status.running
    ? status.stop_requested
      ? "Stopping after this file…"
      : progress?.total
        ? `Checking link ${progress.done ?? 0} of ${progress.total}…`
        : "Waiting to start…"
    : status.last_checked_at
      ? `Last checked ${timeAgo(status.last_checked_at)}${
          status.last_result ? ` · ${resultSummary(status.last_result)}` : ""
        }`
      : null;
  return (
    <div className="flex flex-col gap-1 text-sm text-muted-foreground">
      {status.access === "service_account" && status.account_email && (
        <p>
          Share every link with{" "}
          <span className="font-semibold text-foreground">
            {status.account_email}
          </span>{" "}
          (Viewer).
        </p>
      )}
      {line && (
        <p
          title={
            status.access === "user" && status.last_read_as
              ? `Read with ${status.last_read_as}'s access`
              : undefined
          }
        >
          {line}
        </p>
      )}
      {status.last_error && (
        <p className="text-destructive">{status.last_error}</p>
      )}
    </div>
  );
}

function AddLink({
  labels,
  onAdd,
}: {
  labels: Record<BusinessUnit, string>;
  onAdd: (url: string, unit: BusinessUnit) => Promise<void>;
}) {
  const [url, setUrl] = useState("");
  const [unit, setUnit] = useState<BusinessUnit | "">("");
  const [saving, setSaving] = useState(false);

  async function submit(event: FormEvent) {
    event.preventDefault();
    if (!url.trim() || !unit) return;
    setSaving(true);
    await onAdd(url.trim(), unit);
    setSaving(false);
    setUrl("");
  }

  return (
    <form
      className="flex flex-wrap items-center gap-2"
      onSubmit={(e) => void submit(e)}
    >
      <Input
        type="url"
        value={url}
        onChange={(e) => setUrl(e.target.value)}
        placeholder="https://docs.google.com/presentation/d/…"
        aria-label="Drive link"
        className="h-9 min-w-72 flex-1"
      />
      <SimpleSelect
        value={unit}
        onChange={(v) => setUnit(v as BusinessUnit)}
        label="Business unit"
        placeholder="Business unit"
        tall
        className="w-48"
        options={BUSINESS_UNITS.map((u) => ({ value: u, label: labels[u] }))}
      />
      <Button type="submit" size="sm" disabled={!url.trim() || !unit || saving}>
        {saving && <Loader2 className="animate-spin" aria-hidden="true" />}
        Add link
      </Button>
    </form>
  );
}

function StateBadge({ shown }: { shown: Shown }) {
  return (
    <span
      className={cn(
        "shrink-0 px-2 py-0.5 text-xs font-semibold",
        TONE_CLASS[shown.tone],
      )}
    >
      {shown.label}
    </span>
  );
}

type RowProps = {
  labels: Record<BusinessUnit, string>;
  reader: { access: DriveAccessMode; email: string | null };
  // A manager or admin: pause, change the business unit, remove, take files out.
  lead: boolean;
  // The link the running check is on.
  checkingId: string | null;
  // When the last check finished: an open file list reloads when it changes.
  checkedAt: string | null;
  onAct: (work: () => Promise<unknown>) => Promise<void>;
  onFilesChanged: () => void;
};

// A person's own link, and folded under it the links found inside its sheets: one line saying how
// many and in what state, opened to a compact list. The sharing explanation is given once for the
// group, not under every link.
function GroupRow({
  group,
  canCheck,
  onCheck,
  ...row
}: RowProps & {
  group: SourceGroup;
  canCheck: (source: DriveSourceInfo) => boolean;
  onCheck: (source: DriveSourceInfo) => void;
}) {
  const [open, setOpen] = useState(false);
  const { source, found } = group;
  const note = sharingNote(found, row.reader);
  return (
    <li>
      <SourceRow
        {...row}
        source={source}
        canCheck={canCheck(source)}
        onCheck={() => onCheck(source)}
      />
      {found.length > 0 && (
        <div className="mx-3 mb-3 ml-9 border border-border">
          <button
            type="button"
            onClick={() => setOpen((v) => !v)}
            aria-expanded={open}
            className="flex w-full items-center gap-2 bg-muted/40 px-3 py-2 text-left text-sm hover:bg-muted focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary"
          >
            {open ? (
              <ChevronDown className="size-4 shrink-0" aria-hidden="true" />
            ) : (
              <ChevronRight className="size-4 shrink-0" aria-hidden="true" />
            )}
            <span className="font-semibold">Links found in this sheet</span>
            <span className="text-muted-foreground">
              {foundSummary(found, row.checkingId)}
            </span>
          </button>
          {open && (
            <>
              {note && (
                <p className="border-t border-border px-3 py-2 text-sm text-destructive">
                  {note}
                </p>
              )}
              <ul className="divide-y divide-border border-t border-border">
                {found.map((child) => (
                  <SourceRow
                    key={child.id}
                    {...row}
                    source={child}
                    compact
                    canCheck={canCheck(child)}
                    onCheck={() => onCheck(child)}
                  />
                ))}
              </ul>
            </>
          )}
        </div>
      )}
    </li>
  );
}

function SourceRow({
  source,
  labels,
  reader,
  lead,
  checkingId,
  canCheck,
  onCheck,
  checkedAt,
  onAct,
  onFilesChanged,
  compact = false,
}: RowProps & {
  source: DriveSourceInfo;
  // This person may check this link now (Drive is ready, none is running, and it is a lead or the
  // rep who added the link).
  canCheck: boolean;
  onCheck: () => void;
  // A link found in a sheet: a smaller row, no business unit of its own (it takes the sheet's),
  // and no sharing paragraph (the group says it once).
  compact?: boolean;
}) {
  const [open, setOpen] = useState(false);
  const shown = linkState(source, checkingId);
  const step = compact
    ? source.access_state === "not_shared"
      ? null
      : nextStep(source, reader)
    : nextStep(source, reader);
  const summary = filesSummary(source.files);

  function remove() {
    const what = compact
      ? "this link found in a sheet"
      : "this link and the links found inside it";
    if (
      window.confirm(
        `Remove ${what}? Its documents leave the library unless another link still leads to them.`,
      )
    ) {
      void onAct(() => removeDriveSource(source.id));
    }
  }

  const meta = [
    KIND_LABEL[source.kind],
    source.last_checked_at
      ? `checked ${timeAgo(source.last_checked_at)}`
      : null,
    summary || null,
  ]
    .filter(Boolean)
    .join(" · ");

  return (
    <li className={cn(compact ? "px-3 py-2" : "px-3 py-3")}>
      <div className="flex flex-wrap items-start justify-between gap-3">
        {/* A paused link's details are dimmed; its controls stay at full strength. */}
        <div
          className={cn(
            "min-w-0 flex-1 basis-80",
            !source.enabled && "opacity-60",
          )}
        >
          <div className="flex min-w-0 items-center gap-2">
            <button
              type="button"
              title={source.url}
              className={cn(
                "flex min-w-0 items-center gap-1 text-left hover:text-primary-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary",
                compact ? "text-sm font-medium" : "font-semibold",
              )}
              onClick={() => setOpen((v) => !v)}
              aria-expanded={open}
            >
              {open ? (
                <ChevronDown className="size-4 shrink-0" aria-hidden="true" />
              ) : (
                <ChevronRight className="size-4 shrink-0" aria-hidden="true" />
              )}
              <span className="truncate">{sourceName(source)}</span>
            </button>
            <a
              href={source.url}
              target="_blank"
              rel="noreferrer"
              aria-label={`Open ${sourceName(source)} in Google`}
              className="inline-flex shrink-0 items-center gap-1 text-xs font-semibold text-primary-text hover:underline focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
            >
              Open <ExternalLink className="size-3" aria-hidden="true" />
            </a>
            <StateBadge shown={shown} />
          </div>
          <p className="mt-0.5 pl-5 text-xs text-muted-foreground">{meta}</p>
          {shown.detail && (
            <p className="pl-5 text-xs text-foreground">{shown.detail}</p>
          )}
          {step && <p className="mt-1 pl-5 text-sm text-destructive">{step}</p>}
        </div>
        <div className="flex shrink-0 items-center gap-1">
          {!compact &&
            (lead ? (
              <SimpleSelect
                value={source.business_unit}
                onChange={(v) =>
                  void onAct(() =>
                    updateDriveSource(source.id, {
                      business_unit: v as BusinessUnit,
                    }),
                  )
                }
                label="Business unit"
                className="w-44"
                options={BUSINESS_UNITS.map((u) => ({
                  value: u,
                  label: labels[u],
                }))}
              />
            ) : (
              <span className="text-sm text-muted-foreground">
                {labels[source.business_unit]}
              </span>
            ))}
          {source.kind !== "unsupported" && (canCheck || lead) && (
            <Button
              type="button"
              variant="ghost"
              size="xs"
              disabled={!canCheck || !source.enabled}
              title={
                source.enabled
                  ? "Check only this link"
                  : "Resume this link to check it"
              }
              onClick={onCheck}
            >
              <RefreshCw aria-hidden="true" />
              Check
            </Button>
          )}
          {lead && (
            <>
              <Button
                type="button"
                variant={source.enabled ? "ghost" : "outline"}
                size="xs"
                onClick={() =>
                  void onAct(() =>
                    updateDriveSource(source.id, { enabled: !source.enabled }),
                  )
                }
              >
                {source.enabled ? (
                  <Pause aria-hidden="true" />
                ) : (
                  <Play aria-hidden="true" />
                )}
                {source.enabled ? "Pause" : "Resume"}
              </Button>
              <Button
                type="button"
                variant="ghost"
                size="icon-xs"
                aria-label="Remove link"
                onClick={remove}
              >
                <Trash2 aria-hidden="true" />
              </Button>
            </>
          )}
        </div>
      </div>
      {open && (
        <FileList
          sourceId={source.id}
          lead={lead}
          checkedAt={checkedAt}
          reading={
            (source.reading?.queued ?? 0) + (source.reading?.processing ?? 0)
          }
          onChanged={onFilesChanged}
        />
      )}
    </li>
  );
}

const FILE_POLL_MS = 5000;

// A link's files, by the subfolder they sit in (each folder folds, with a count line), and for
// each file one state: waiting its turn (and its place in line), being read now, ready, found but
// not read, not read and why, failed, gone from Drive, taken out.
function FileList({
  sourceId,
  lead,
  checkedAt,
  reading,
  onChanged,
}: {
  sourceId: string;
  // Only managers and admins take a file out or let it back in.
  lead: boolean;
  checkedAt: string | null;
  // How many of its documents are still being read: while any are, the list refreshes itself.
  reading: number;
  onChanged: () => void;
}) {
  const [files, setFiles] = useState<DriveFileInfo[] | null>(null);
  const [error, setError] = useState<string | null>(null);

  const load = useCallback(async () => {
    try {
      setFiles(await listDriveFiles(sourceId));
      setError(null);
    } catch (err) {
      setError(message(err));
    }
  }, [sourceId]);

  // Again whenever a check finishes, so the list never shows what an earlier check found.
  useEffect(() => {
    void load();
  }, [load, checkedAt]);

  // While its files are being read, keep their places in line current.
  const busy =
    reading > 0 ||
    (files ?? []).some(
      (f) =>
        f.state === "synced" &&
        (f.document_status === "queued" || f.document_status === "processing"),
    );
  useEffect(() => {
    if (!busy) return;
    const timer = window.setInterval(() => void load(), FILE_POLL_MS);
    return () => window.clearInterval(timer);
  }, [busy, load]);

  async function toggle(file: DriveFileInfo) {
    if (
      file.state !== "excluded" &&
      !window.confirm(
        `Take "${file.name}" out of the library? It is not read again until you let it back in.`,
      )
    ) {
      return;
    }
    try {
      if (file.state === "excluded") await includeDriveFile(file.id);
      else await excludeDriveFile(file.id);
      await load();
      onChanged();
    } catch (err) {
      setError(message(err));
    }
  }

  if (error) return <p className="mt-2 text-sm text-destructive">{error}</p>;
  if (!files) return null;
  if (files.length === 0) {
    return (
      <p className="mt-2 pl-5 text-sm text-muted-foreground">
        Nothing read from this link yet.
      </p>
    );
  }
  const folders = fileFolders(files);
  const single = folders.length === 1 && folders[0].path === null;
  const rows = (list: DriveFileInfo[]) => (
    <ul className="flex flex-col divide-y divide-border">
      {list.map((file) => (
        <FileRow
          key={file.id}
          file={file}
          lead={lead}
          onToggle={() => void toggle(file)}
        />
      ))}
    </ul>
  );
  return (
    <div className="mt-2 ml-5 flex flex-col gap-2">
      {!single && (
        <p className="text-xs text-muted-foreground">{filesLine(files)}</p>
      )}
      {single
        ? rows(files)
        : folders.map((folder) => (
            <details
              key={folder.path ?? ""}
              open
              className="group border border-border"
            >
              <summary className="flex cursor-pointer list-none items-center gap-2 bg-muted/40 px-3 py-1.5 text-sm focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary [&::-webkit-details-marker]:hidden">
                <ChevronRight
                  className="size-4 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none"
                  aria-hidden="true"
                />
                <Folder
                  className="size-4 shrink-0 text-muted-foreground"
                  aria-hidden="true"
                />
                <span className="font-medium">
                  {folder.path ?? "Top of the folder"}
                </span>
                <span className="text-xs text-muted-foreground">
                  {filesLine(folder.files)}
                </span>
              </summary>
              <div className="px-3">{rows(folder.files)}</div>
            </details>
          ))}
    </div>
  );
}

function FileRow({
  file,
  lead,
  onToggle,
}: {
  file: DriveFileInfo;
  lead: boolean;
  onToggle: () => void;
}) {
  const shown = fileStatus(file);
  const notes = [
    file.modified_time
      ? `changed in Drive ${timeAgo(file.modified_time)}`
      : null,
    file.reason,
    shown.detail,
    file.web_links && file.web_links.length > 0
      ? `${file.web_links.length} web ${file.web_links.length === 1 ? "link" : "links"} not read`
      : null,
  ].filter(Boolean);
  return (
    <li className="flex flex-wrap items-center gap-x-2 gap-y-0.5 py-1.5 text-sm">
      <FileText
        className="size-4 shrink-0 text-muted-foreground"
        aria-hidden="true"
      />
      <span className="min-w-0 font-medium">{file.name}</span>
      <StateBadge shown={shown} />
      {notes.length > 0 && (
        <span className="basis-full pl-6 text-xs text-muted-foreground">
          {notes.join(" · ")}
        </span>
      )}
      {lead && (file.state === "synced" || file.state === "excluded") && (
        <Button
          type="button"
          variant="link"
          size="xs"
          className="ml-auto h-auto px-0"
          onClick={onToggle}
        >
          {file.state === "excluded" ? "Let it back in" : "Take out"}
        </Button>
      )}
    </li>
  );
}
