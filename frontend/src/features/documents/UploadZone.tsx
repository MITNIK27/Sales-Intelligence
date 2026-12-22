import {
  ChevronRight,
  FileText,
  FileUp,
  Folder,
  FolderUp,
  Loader2,
  X,
} from "lucide-react";
import { useRef, useState, type ComponentRef, type DragEvent } from "react";

import { apiUpload } from "@/api/client";
import type { DocumentsStatusInfo, LibraryDocument } from "@/api/types";
import { Checkbox } from "@/components/Checkbox";
import { FilterButton, type FilterOption } from "@/components/FilterButton";
import { Button } from "@/components/ui/button";
import { Card, CardContent } from "@/components/ui/card";
import { Input } from "@/components/ui/input";
import {
  acceptAttribute,
  defaultName,
  dragHasFiles,
  fileSize,
  hasAcceptedExtension,
} from "@/features/documents/documentLabels";
import {
  filesFromDrop,
  filesFromPicker,
  folderName,
  newBatchId,
  type DropEntry,
  type FoundFile,
} from "@/features/documents/folderFiles";
import { plural } from "@/lib/format";
import { cn } from "@/lib/utils";

// `folder`: where the file sits in a chosen or dropped folder ("Case studies/BFSI"), else null.
type Staged = { key: number; file: File; name: string; folder: string | null };

type Result = {
  key: number;
  name: string;
  state: "uploading" | "queued" | "refused";
  message?: string;
  // The top folder it came in, so a folder's files are reported on one line, not forty.
  root?: string | null;
};

function rootOf(folder: string | null): string | null {
  return folder ? folder.split("/")[0] : null;
}

// Staged files: single files one by one, then each chosen or dropped folder as one group.
function stagedGroups(staged: Staged[]): {
  single: Staged[];
  folders: { root: string; items: Staged[] }[];
} {
  const single: Staged[] = [];
  const byRoot = new Map<string, Staged[]>();
  for (const item of staged) {
    const root = rootOf(item.folder);
    if (root === null) single.push(item);
    else byRoot.set(root, [...(byRoot.get(root) ?? []), item]);
  }
  return {
    single,
    folders: [...byRoot].map(([root, items]) => ({ root, items })),
  };
}

// Choosing or dropping files (or whole folders) only lines them up. Nothing is uploaded or read until you press Read,
// so you can rename them, say which offerings they are about, and decide whether pictures should be
// described by AI (which spends model quota) before anything starts. Each file is then sent on its
// own, so one refusal never stops the others. Everything sent with one press of Read shares one
// batch id, so the server reads the files one at a time, in order; a folder keeps its subfolders,
// and the library groups its documents by them.
export function UploadZone({
  status,
  offeringOptions,
  onUploaded,
}: {
  status: DocumentsStatusInfo;
  offeringOptions: FilterOption[];
  onUploaded: () => void;
}) {
  const [dragging, setDragging] = useState(false);
  const [staged, setStaged] = useState<Staged[]>([]);
  const [offerings, setOfferings] = useState<string[]>([]);
  const [describe, setDescribe] = useState(false);
  const [results, setResults] = useState<Result[]>([]);
  const input = useRef<ComponentRef<"input">>(null);
  const folderInput = useRef<ComponentRef<"input"> | null>(null);
  const counter = useRef(0);
  const busy = results.some((r) => r.state === "uploading");

  function stage(found: FoundFile[], cut = false) {
    const refused: Result[] = [];
    const accepted: Staged[] = [];
    // In a folder, files that cannot be read (pictures, spreadsheets, system files) are summed up
    // on one line per folder instead of one line each.
    const leftOut = new Map<string, { count: number; types: Set<string> }>();
    for (const { file, folder } of found) {
      const root = rootOf(folder);
      const unsupported = !hasAcceptedExtension(
        file.name,
        status.accepted_extensions,
      );
      const tooLarge = file.size > status.max_upload_mb * 1024 * 1024;
      if ((unsupported || tooLarge) && root !== null) {
        const entry = leftOut.get(root) ?? { count: 0, types: new Set() };
        entry.count += 1;
        entry.types.add(
          tooLarge
            ? `over ${status.max_upload_mb} MB`
            : (/\.[^.]+$/.exec(file.name.toLowerCase())?.[0] ?? "no type"),
        );
        leftOut.set(root, entry);
      } else if (unsupported) {
        refused.push({
          key: counter.current++,
          name: file.name,
          state: "refused",
          message: `This type of file is not supported. Use ${status.accepted_extensions.join(", ")}.`,
        });
      } else if (tooLarge) {
        refused.push({
          key: counter.current++,
          name: file.name,
          state: "refused",
          message: `This file is ${fileSize(file.size)}, over the ${status.max_upload_mb} MB limit.`,
        });
      } else if (
        !staged.some(
          (s) =>
            s.file.name === file.name &&
            s.file.size === file.size &&
            s.folder === folder,
        )
      ) {
        accepted.push({
          key: counter.current++,
          file,
          name: defaultName(file.name),
          folder,
        });
      }
    }
    for (const [root, { count, types }] of leftOut) {
      refused.push({
        key: counter.current++,
        name: root,
        state: "refused",
        message: `${count} ${plural(count, "file")} in this folder ${count === 1 ? "is" : "are"} left out (${[...types].join(", ")}). Only ${status.accepted_extensions.join(", ")} up to ${status.max_upload_mb} MB are read.`,
      });
    }
    if (cut) {
      refused.push({
        key: counter.current++,
        name: "Dropped folder",
        state: "refused",
        message:
          "Only the first 1000 files were taken. Drop the rest as a separate folder.",
      });
    }
    if (accepted.length > 0) setStaged((current) => [...current, ...accepted]);
    if (refused.length > 0) setResults((current) => [...refused, ...current]);
  }

  function patchResult(key: number, change: Partial<Result>) {
    setResults((current) =>
      current.map((r) => (r.key === key ? { ...r, ...change } : r)),
    );
  }

  async function readStaged() {
    const batch = staged;
    const chosen = offerings;
    const describePictures = describe;
    // One id for everything sent now: the server reads these files one at a time, in order.
    const batchId = newBatchId();
    setStaged([]);
    setResults((current) => [
      ...batch.map((s): Result => ({
        key: s.key,
        name: s.name,
        state: "uploading",
        root: rootOf(s.folder),
      })),
      ...current,
    ]);
    for (const item of batch) {
      const form = new FormData();
      form.append("file", item.file);
      if (item.name.trim()) form.append("name", item.name.trim());
      if (item.folder) form.append("folder", item.folder);
      form.append("batch", batchId);
      for (const id of chosen) form.append("product_ids", id);
      if (status.vision_enabled)
        form.append("describe_pictures", describePictures ? "true" : "false");
      try {
        await apiUpload<LibraryDocument>("/documents", form);
        patchResult(item.key, { state: "queued" });
        onUploaded();
      } catch (err) {
        patchResult(item.key, {
          state: "refused",
          message: err instanceof Error ? err.message : "Upload failed.",
        });
      }
    }
  }

  function onDrop(event: DragEvent) {
    event.preventDefault();
    setDragging(false);
    // A dropped folder is only reachable through its entry; plain files work either way.
    const entries = Array.from(event.dataTransfer.items ?? [])
      .map((item) =>
        (
          item as unknown as { webkitGetAsEntry?: () => DropEntry | null }
        ).webkitGetAsEntry?.(),
      )
      .filter((entry): entry is DropEntry => Boolean(entry));
    if (entries.some((entry) => entry.isDirectory)) {
      void filesFromDrop(entries)
        .then(({ found, cut }) => stage(found, cut))
        .catch(() =>
          setResults((current) => [
            {
              key: counter.current++,
              name: "Dropped folder",
              state: "refused",
              message:
                "This folder could not be opened. Use Choose a folder instead.",
            },
            ...current,
          ]),
        );
      return;
    }
    const files = Array.from(event.dataTransfer.files);
    if (files.length > 0) stage(files.map((file) => ({ file, folder: null })));
  }

  const groups = stagedGroups(staged);

  return (
    <Card>
      <CardContent className="flex flex-col gap-4">
        <div
          onDragOver={(e) => {
            if (!dragHasFiles(Array.from(e.dataTransfer.types))) return;
            e.preventDefault();
            setDragging(true);
          }}
          onDragLeave={() => setDragging(false)}
          onDrop={onDrop}
          className={cn(
            "flex flex-col items-center gap-3 border-2 border-dashed px-6 py-8 text-center transition-colors",
            dragging
              ? "border-primary bg-primary/5"
              : "border-border bg-card hover:border-primary/60",
          )}
        >
          <FileUp className="size-8 text-muted-foreground" aria-hidden="true" />
          <div>
            <p className="text-base font-bold">
              Drop files or a folder here, or choose them
            </p>
            <p className="text-sm text-muted-foreground">
              Decks, PDFs, Word and Markdown or text files, up to{" "}
              {status.max_upload_mb} MB each. A folder keeps its subfolders, and
              its files are read one at a time. Nothing is read until you
              confirm, and the app keeps what the file says, not the file
              itself.
            </p>
          </div>
          <input
            ref={input}
            type="file"
            multiple
            accept={acceptAttribute(status.accepted_extensions)}
            className="sr-only"
            aria-label="Choose files to upload"
            onChange={(e) => {
              const files = Array.from(e.target.files ?? []);
              e.target.value = "";
              if (files.length > 0)
                stage(files.map((file) => ({ file, folder: null })));
            }}
          />
          <input
            ref={(node) => {
              folderInput.current = node;
              // Not a typed React attribute: it makes the picker choose a whole folder.
              node?.setAttribute("webkitdirectory", "");
            }}
            type="file"
            multiple
            className="sr-only"
            aria-label="Choose a folder to upload"
            onChange={(e) => {
              const files = Array.from(e.target.files ?? []);
              e.target.value = "";
              if (files.length > 0) stage(filesFromPicker(files));
            }}
          />
          <div className="flex flex-wrap justify-center gap-2">
            <Button
              type="button"
              variant="action"
              onClick={() => input.current?.click()}
            >
              Choose files
            </Button>
            <Button
              type="button"
              variant="outline"
              onClick={() => folderInput.current?.click()}
            >
              <FolderUp aria-hidden="true" />
              Choose a folder
            </Button>
          </div>
        </div>

        {staged.length > 0 && (
          <section
            aria-label="Ready to read"
            className="flex flex-col gap-4 border-t border-border pt-5"
          >
            <div>
              <h3 className="text-base font-bold">
                Ready to read
                <span className="ml-2 text-sm font-normal text-muted-foreground">
                  {staged.length} {plural(staged.length, "file")}
                </span>
              </h3>
              <p className="text-sm text-muted-foreground">
                Check the names and settings, then press Read. Nothing has been
                uploaded yet. Files sent together are read one at a time.
              </p>
            </div>

            {groups.folders.map((group) => (
              <details
                key={group.root}
                className="group w-full max-w-2xl border border-border"
              >
                <summary className="flex cursor-pointer list-none items-center gap-3 p-3 focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary [&::-webkit-details-marker]:hidden">
                  <ChevronRight
                    className="size-4 shrink-0 transition-transform group-open:rotate-90 motion-reduce:transition-none"
                    aria-hidden="true"
                  />
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-primary/10">
                    <Folder
                      className="size-5 text-primary-text"
                      aria-hidden="true"
                    />
                  </span>
                  <span className="min-w-0 flex-1">
                    <span className="block truncate font-semibold">
                      {group.root}
                    </span>
                    <span className="block text-xs text-muted-foreground">
                      {folderSummary(group.items)} · open to rename files
                    </span>
                  </span>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove the folder ${group.root}`}
                    onClick={(e) => {
                      e.preventDefault();
                      setStaged((current) =>
                        current.filter((s) => rootOf(s.folder) !== group.root),
                      );
                    }}
                  >
                    <X aria-hidden="true" />
                  </Button>
                </summary>
                <ul className="flex max-h-96 flex-col gap-2 overflow-y-auto border-t border-border p-3">
                  {group.items.map((item) => (
                    <li key={item.key} className="flex items-center gap-3">
                      <div className="flex min-w-0 flex-1 flex-col gap-1">
                        <Input
                          aria-label={`Name for ${item.file.name}`}
                          value={item.name}
                          maxLength={255}
                          onChange={(e) =>
                            setStaged((current) =>
                              current.map((s) =>
                                s.key === item.key
                                  ? { ...s, name: e.target.value }
                                  : s,
                              ),
                            )
                          }
                          className="h-9 w-full max-w-sm"
                        />
                        <span className="truncate text-xs text-muted-foreground">
                          {item.folder ? `${folderName(item.folder)} · ` : ""}
                          {item.file.name} · {fileSize(item.file.size)}
                        </span>
                      </div>
                      <Button
                        type="button"
                        variant="ghost"
                        size="icon"
                        aria-label={`Remove ${item.file.name}`}
                        onClick={() =>
                          setStaged((current) =>
                            current.filter((s) => s.key !== item.key),
                          )
                        }
                      >
                        <X aria-hidden="true" />
                      </Button>
                    </li>
                  ))}
                </ul>
              </details>
            ))}

            <ul className="flex flex-col gap-2">
              {groups.single.map((item) => (
                <li
                  key={item.key}
                  className="flex w-fit max-w-full items-center gap-3 border border-border p-3"
                >
                  <span className="flex size-10 shrink-0 items-center justify-center rounded-md bg-primary/10">
                    <FileText
                      className="size-5 text-primary-text"
                      aria-hidden="true"
                    />
                  </span>
                  <div className="flex w-72 min-w-0 max-w-full flex-col gap-1 sm:w-96">
                    <Input
                      aria-label={`Name for ${item.file.name}`}
                      value={item.name}
                      maxLength={255}
                      onChange={(e) =>
                        setStaged((current) =>
                          current.map((s) =>
                            s.key === item.key
                              ? { ...s, name: e.target.value }
                              : s,
                          ),
                        )
                      }
                      className="h-9 w-full max-w-sm"
                    />
                    <span className="truncate text-xs text-muted-foreground">
                      {item.file.name} · {fileSize(item.file.size)}
                    </span>
                  </div>
                  <Button
                    type="button"
                    variant="ghost"
                    size="icon"
                    aria-label={`Remove ${item.file.name}`}
                    onClick={() =>
                      setStaged((current) =>
                        current.filter((s) => s.key !== item.key),
                      )
                    }
                  >
                    <X aria-hidden="true" />
                  </Button>
                </li>
              ))}
            </ul>

            <div className="flex flex-wrap items-center gap-x-6 gap-y-3">
              <FilterButton
                label="About"
                options={offeringOptions}
                selected={offerings}
                onToggle={(id) =>
                  setOfferings((cur) =>
                    cur.includes(id)
                      ? cur.filter((x) => x !== id)
                      : [...cur, id],
                  )
                }
                onClear={() => setOfferings([])}
                emptyText="General (any offering)"
                note="Tie these files to the offerings they describe, or leave it general for something like a company deck."
              />
              {status.vision_enabled && (
                <label className="flex cursor-pointer items-center gap-2 text-sm">
                  <Checkbox
                    checked={describe}
                    onChange={() => setDescribe((v) => !v)}
                    label="Describe pictures and scanned pages with AI"
                  />
                  <span>
                    Describe pictures and scanned pages with AI{" "}
                    <span className="text-muted-foreground">
                      (uses Gemini quota)
                    </span>
                  </span>
                </label>
              )}
            </div>

            <div className="flex flex-wrap items-center gap-3">
              <Button type="button" onClick={() => void readStaged()}>
                Read{" "}
                {staged.length === 1
                  ? "this file"
                  : `these ${staged.length} files`}
              </Button>
              <Button
                type="button"
                variant="ghost"
                onClick={() => setStaged([])}
              >
                Cancel
              </Button>
            </div>
          </section>
        )}

        {results.length > 0 && (
          <ul className="flex flex-col gap-2" aria-live="polite">
            {folderResults(results).map((line) => (
              <li
                key={`folder-${line.root}`}
                className="flex flex-col gap-1 text-sm"
              >
                <span className="flex items-start gap-2">
                  {line.uploading > 0 && (
                    <Loader2
                      className="mt-0.5 size-4 shrink-0 animate-spin motion-reduce:animate-none"
                      aria-hidden="true"
                    />
                  )}
                  <Folder
                    className="mt-0.5 size-4 shrink-0 text-muted-foreground"
                    aria-hidden="true"
                  />
                  <span className="font-medium">{line.root}</span>
                  <span className="text-muted-foreground">{line.text}</span>
                </span>
                {line.refused.map((row) => (
                  <span key={row.key} className="pl-12 text-destructive">
                    {row.name}: {row.message}
                  </span>
                ))}
              </li>
            ))}
            {results
              .filter((r) => !r.root)
              .map((row) => (
                <li
                  key={row.key}
                  className="flex items-start gap-2 text-sm"
                  data-state={row.state}
                >
                  {row.state === "uploading" && (
                    <Loader2
                      className="mt-0.5 size-4 shrink-0 animate-spin motion-reduce:animate-none"
                      aria-hidden="true"
                    />
                  )}
                  <span className="font-medium">{row.name}</span>
                  <span
                    className={cn(
                      row.state === "refused"
                        ? "text-destructive"
                        : "text-muted-foreground",
                    )}
                  >
                    {row.state === "uploading" && "Uploading…"}
                    {row.state === "queued" &&
                      "Uploaded. The library below shows when it is read."}
                    {row.state === "refused" && row.message}
                  </span>
                </li>
              ))}
          </ul>
        )}
        {results.length > 0 && !busy && (
          <div>
            <Button
              type="button"
              variant="ghost"
              size="sm"
              onClick={() => setResults([])}
            >
              Clear this list
            </Button>
          </div>
        )}
      </CardContent>
    </Card>
  );
}

// "40 files in 3 folders · 12.4 MB" for a staged folder.
function folderSummary(items: Staged[]): string {
  const folders = new Set(items.map((i) => i.folder)).size;
  const bytes = items.reduce((sum, i) => sum + i.file.size, 0);
  return `${items.length} ${plural(items.length, "file")}${
    folders > 1 ? ` in ${folders} folders` : ""
  } · ${fileSize(bytes)}`;
}

// One line per uploaded folder: how far the upload has got, then any file it refused.
function folderResults(results: Result[]): {
  root: string;
  uploading: number;
  text: string;
  refused: Result[];
}[] {
  const byRoot = new Map<string, Result[]>();
  for (const row of results) {
    if (row.root) byRoot.set(row.root, [...(byRoot.get(row.root) ?? []), row]);
  }
  return [...byRoot].map(([root, rows]) => {
    const uploading = rows.filter((r) => r.state === "uploading").length;
    const queued = rows.filter((r) => r.state === "queued").length;
    const refused = rows.filter((r) => r.state === "refused");
    const text =
      uploading > 0
        ? `Uploading ${queued + refused.length + 1} of ${rows.length}…`
        : `${queued} ${plural(queued, "file")} uploaded. They are read one at a time; the library below shows each one's place in line.`;
    return { root, uploading, text, refused };
  });
}
