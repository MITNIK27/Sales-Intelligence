// Folders chosen or dropped in the upload box: every file inside (subfolders too), each with the
// folder it sits in ("Case studies/BFSI"), so the library keeps the folder's shape. The files are
// still sent one by one; one id for the whole press of Read makes the server read them one at a
// time.

export type FoundFile = { file: File; folder: string | null };

// The folder part of a path inside a chosen folder: "Case studies/BFSI/deck.pptx" ->
// "Case studies/BFSI"; a file chosen on its own has none.
export function folderOf(relativePath: string): string | null {
  const parts = relativePath.split(/[/\\]/).filter(Boolean);
  return parts.length > 1 ? parts.slice(0, -1).join("/") : null;
}

// Files from the folder picker (`webkitdirectory`): the browser gives each its path in the folder.
export function filesFromPicker(files: File[]): FoundFile[] {
  return files.map((file) => ({
    file,
    folder: folderOf(
      (file as File & { webkitRelativePath?: string }).webkitRelativePath ?? "",
    ),
  }));
}

// The browser's view of a dropped item. Only what is used here, so no browser type is needed.
export type DropEntry = {
  isFile: boolean;
  isDirectory: boolean;
  name: string;
  file?: (ok: (file: File) => void, fail: (err: unknown) => void) => void;
  createReader?: () => {
    readEntries: (
      ok: (entries: DropEntry[]) => void,
      fail: (err: unknown) => void,
    ) => void;
  };
};

// The most files taken from one drop, so a drop of a whole drive cannot freeze the page.
export const MAX_DROPPED_FILES = 1000;

// Every file under the dropped entries, walking into folders. A folder's reader hands entries out
// in batches, so it is read until it gives none.
export async function filesFromDrop(
  entries: DropEntry[],
  limit = MAX_DROPPED_FILES,
): Promise<{ found: FoundFile[]; cut: boolean }> {
  const found: FoundFile[] = [];
  let cut = false;

  async function walk(entry: DropEntry, folder: string | null): Promise<void> {
    if (found.length >= limit) {
      cut = true;
      return;
    }
    if (entry.isFile && entry.file) {
      const read = entry.file;
      const file = await new Promise<File>((ok, fail) => read(ok, fail));
      found.push({ file, folder });
      return;
    }
    if (entry.isDirectory && entry.createReader) {
      const reader = entry.createReader();
      const path = folder ? `${folder}/${entry.name}` : entry.name;
      for (;;) {
        const batch = await new Promise<DropEntry[]>((ok, fail) =>
          reader.readEntries(ok, fail),
        );
        if (batch.length === 0) break;
        for (const child of batch) await walk(child, path);
      }
    }
  }

  for (const entry of entries) await walk(entry, null);
  return { found, cut };
}

// One id for all the files sent with one press of Read. Not `crypto.randomUUID`: that exists only
// on https or localhost, and the server may be opened over plain http.
export function newBatchId(): string {
  const bytes = new Uint8Array(16);
  window.crypto.getRandomValues(bytes);
  bytes[6] = (bytes[6] & 0x0f) | 0x40; // version 4
  bytes[8] = (bytes[8] & 0x3f) | 0x80; // variant
  const hex = [...bytes].map((b) => b.toString(16).padStart(2, "0")).join("");
  return `${hex.slice(0, 8)}-${hex.slice(8, 12)}-${hex.slice(12, 16)}-${hex.slice(16, 20)}-${hex.slice(20)}`;
}

// The folder a set of files came from, as a person reads it: "Case studies / BFSI".
export function folderName(folder: string): string {
  return folder.split("/").join(" / ");
}
