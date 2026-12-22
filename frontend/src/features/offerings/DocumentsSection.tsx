import {
  ChevronDown,
  ChevronRight,
  ExternalLink,
  FileText,
  Folder,
  HardDrive,
} from "lucide-react";
import { Fragment, useState } from "react";
import { useSearchParams } from "react-router-dom";

import { apiPost } from "@/api/client";
import type { LibraryDocument } from "@/api/types";
import { useAuth } from "@/auth/AuthProvider";
import { ACTIONS } from "@/auth/types";
import { EmptyState } from "@/components/EmptyState";
import { ErrorState } from "@/components/ErrorState";
import { NoMatches, SearchBox, useListSearch } from "@/components/ListSearch";
import { SkeletonLines } from "@/components/Skeleton";
import { Button } from "@/components/ui/button";
import { Card } from "@/components/ui/card";
import {
  Table,
  TableBody,
  TableCell,
  TableHead,
  TableHeader,
  TableRow,
} from "@/components/ui/table";
import { DocumentDetailDialog } from "@/features/documents/DocumentDetailDialog";
import { DrivePanel } from "@/features/drive/DrivePanel";
import { BUSINESS_UNIT_LABEL, driveLine } from "@/features/drive/driveLabels";
import { UploadZone } from "@/features/documents/UploadZone";
import {
  STATUS_CLASS,
  TYPE_LABEL,
  cardsSummary,
  contentSummary,
  fileSize,
  folderLine,
  indexingSummary,
  libraryGroups,
  pictureSummary,
  statusText,
  type LibraryGroup,
} from "@/features/documents/documentLabels";
import { useDocuments } from "@/features/documents/useDocuments";
import { useOfferingOptions } from "@/features/brief/useOfferingOptions";
import { timeAgo } from "@/lib/format";
import { matchesSearch } from "@/lib/search";
import { cn } from "@/lib/utils";

// The library of decks, PDFs and notes about what we sell. What is read from them is kept (the
// files themselves are not) and is what the app uses when it matches a company to our offerings and
// answers the search at the top of the page.
export function DocumentsSection() {
  const { status, documents, error, refresh } = useDocuments();
  const { can } = useAuth();
  const { options } = useOfferingOptions();
  // The open document lives in the address (?document=), so a citation anywhere in the app, or
  // on this same page, opens it, and closing it tidies the address.
  const [params, setParams] = useSearchParams();
  const openId = params.get("document");
  function setOpenId(id: string | null) {
    const next = new URLSearchParams(params);
    if (id) next.set("document", id);
    else next.delete("document");
    setParams(next, { replace: true });
  }
  const [rowError, setRowError] = useState<string | null>(null);
  // Finds documents in this library: name, file name, folder, area, linked offerings or summary.
  // While searching, folders with a match are shown open. (The header search covers offerings too.)
  const search = useListSearch();
  const found = (documents ?? []).filter((doc) =>
    matchesSearch(search.query, [
      doc.name,
      doc.original_filename,
      doc.folder,
      doc.business_unit ? BUSINESS_UNIT_LABEL[doc.business_unit] : null,
      doc.summary,
      ...doc.offerings.map((offering) => offering.name),
    ]),
  );

  async function readAgain(id: string) {
    setRowError(null);
    try {
      await apiPost(`/documents/${id}/reprocess`);
      await refresh();
    } catch (err) {
      setRowError(err instanceof Error ? err.message : "That did not work.");
    }
  }

  return (
    <div>
      {error && <ErrorState message={error} onRetry={() => void refresh()} />}
      {!error && !status && <SkeletonLines lines={5} />}

      {status && !status.enabled && (
        <Card>
          <EmptyState
            icon={FileText}
            title="Documents are switched off"
            description="Set DOCUMENTS_ENABLED=true in backend/.env, then restart the API and the worker."
          />
        </Card>
      )}

      {status?.enabled && (
        <div className="flex flex-col gap-6">
          <p className="text-sm text-muted-foreground">
            Decks, PDFs and notes about what we sell. The app reads them and
            uses what they say to answer the search above and to match companies
            to our offerings.
          </p>

          <UploadZone
            status={status}
            offeringOptions={options}
            onUploaded={() => void refresh()}
          />

          {can(ACTIONS.documentsAddDriveLink) && (
            <DrivePanel onChanged={() => void refresh()} />
          )}

          {rowError && (
            <p className="text-sm text-destructive" role="alert">
              {rowError}
            </p>
          )}

          {documents && documents.length > 0 && (
            <div className="-mb-3 flex flex-wrap items-center justify-between gap-2">
              <h2 className="text-lg font-bold">
                Library{" "}
                <span className="font-normal text-muted-foreground">
                  {search.query
                    ? `${found.length} of ${documents.length}`
                    : documents.length}
                </span>
              </h2>
              <SearchBox
                search={search}
                label="Search the library"
                placeholder="Name, folder, area, offering or summary"
                compact
                shortcut={false}
              />
            </div>
          )}

          <Card>
            {!documents && (
              <div className="p-6">
                <SkeletonLines lines={4} />
              </div>
            )}
            {documents && documents.length === 0 && (
              <EmptyState
                icon={FileText}
                title="No documents yet"
                description="Drop a pitch deck, a capability PDF or a case study above. Nothing is kept except what it says."
              />
            )}
            {documents && documents.length > 0 && found.length === 0 && (
              <NoMatches
                query={search.query}
                what="documents"
                onClear={search.close}
              />
            )}
            {found.length > 0 && (
              <Library
                groups={libraryGroups(found)}
                allOpen={!!search.query}
                meaningSearch={status.meaning_search_enabled}
                onOpen={setOpenId}
                onReadAgain={(id) => void readAgain(id)}
              />
            )}
          </Card>
        </div>
      )}

      <DocumentDetailDialog
        documentId={openId}
        offeringOptions={options}
        onClose={() => setOpenId(null)}
        onChanged={() => void refresh()}
      />
    </div>
  );
}

// Single files as rows; each folder as one row with a count line ("12 files · 9 ready · 3 waiting
// to be read") that opens to its documents. Folders start closed, so forty files are one line.
function Library({
  groups,
  allOpen,
  meaningSearch,
  onOpen,
  onReadAgain,
}: {
  groups: LibraryGroup[];
  // Every folder shown open (while searching, so each match is in view).
  allOpen: boolean;
  meaningSearch: boolean;
  onOpen: (id: string) => void;
  onReadAgain: (id: string) => void;
}) {
  const [openFolders, setOpenFolders] = useState<Set<string>>(new Set());
  function toggle(folder: string) {
    setOpenFolders((current) => {
      const next = new Set(current);
      if (next.has(folder)) next.delete(folder);
      else next.add(folder);
      return next;
    });
  }
  const row = (doc: LibraryDocument, nested: boolean) => (
    <DocumentRow
      key={doc.id}
      doc={doc}
      nested={nested}
      meaningSearch={meaningSearch}
      onOpen={onOpen}
      onReadAgain={onReadAgain}
    />
  );
  return (
    <Table>
      <TableHeader>
        <TableRow>
          <TableHead>Document</TableHead>
          <TableHead>Status</TableHead>
          <TableHead>Contents</TableHead>
          <TableHead>About</TableHead>
          <TableHead>Updated</TableHead>
          <TableHead className="w-10">
            <span className="sr-only">Open</span>
          </TableHead>
        </TableRow>
      </TableHeader>
      <TableBody>
        {groups.map((group) => {
          if (group.folder === null)
            return (
              <Fragment key="single">
                {group.documents.map((doc) => row(doc, false))}
              </Fragment>
            );
          const folder = group.folder;
          const open = allOpen || openFolders.has(folder);
          return (
            <Fragment key={folder}>
              <TableRow className="bg-muted/40 hover:bg-muted">
                <TableCell colSpan={6} className="whitespace-normal p-0">
                  <button
                    type="button"
                    onClick={() => toggle(folder)}
                    aria-expanded={open}
                    className="flex w-full items-center gap-2 px-2 py-2.5 text-left focus-visible:outline-2 focus-visible:-outline-offset-2 focus-visible:outline-primary"
                  >
                    {open ? (
                      <ChevronDown
                        className="size-4 shrink-0"
                        aria-hidden="true"
                      />
                    ) : (
                      <ChevronRight
                        className="size-4 shrink-0"
                        aria-hidden="true"
                      />
                    )}
                    <Folder
                      className="size-4 shrink-0 text-muted-foreground"
                      aria-hidden="true"
                    />
                    <span className="font-semibold">{folder}</span>
                    <span className="text-xs text-muted-foreground">
                      {folderLine(group.documents)}
                    </span>
                  </button>
                </TableCell>
              </TableRow>
              {open && group.documents.map((doc) => row(doc, true))}
            </Fragment>
          );
        })}
      </TableBody>
    </Table>
  );
}

function DocumentRow({
  doc,
  nested,
  meaningSearch,
  onOpen,
  onReadAgain,
}: {
  doc: LibraryDocument;
  // Inside an open folder: indented under its folder row.
  nested: boolean;
  meaningSearch: boolean;
  onOpen: (id: string) => void;
  onReadAgain: (id: string) => void;
}) {
  const pictures = pictureSummary(doc.assets);
  const indexing = indexingSummary(doc, meaningSearch);
  const cardCount = cardsSummary(doc);
  return (
    <TableRow
      onClick={() => onOpen(doc.id)}
      className="group cursor-pointer hover:bg-muted"
    >
      <TableCell
        className={cn("max-w-80 whitespace-normal", nested && "pl-10")}
      >
        <button
          type="button"
          className="text-left font-semibold hover:text-primary-text focus-visible:outline-2 focus-visible:outline-offset-2 focus-visible:outline-primary"
          onClick={(e) => {
            e.stopPropagation();
            onOpen(doc.id);
          }}
        >
          {doc.name}
        </button>
        <div className="text-xs text-muted-foreground">
          {TYPE_LABEL[doc.media_type]} · {fileSize(doc.size_bytes)}
          {doc.version_count > 1 && ` · version ${doc.version}`}
        </div>
        {doc.source === "drive" && (
          <div className="mt-0.5 flex flex-wrap items-center gap-x-2 text-xs text-muted-foreground">
            <span className="inline-flex items-center gap-1 font-semibold text-foreground">
              <HardDrive className="size-3" aria-hidden="true" />
              {driveLine(doc)}
            </span>
            {doc.source_url && (
              <a
                href={doc.source_url}
                target="_blank"
                rel="noreferrer"
                onClick={(e) => e.stopPropagation()}
                className="inline-flex items-center gap-1 font-semibold text-primary-text hover:underline"
              >
                Open in Drive
                <ExternalLink className="size-3" aria-hidden="true" />
              </a>
            )}
          </div>
        )}
        {doc.summary && (
          <p className="mt-1 line-clamp-2 text-xs text-muted-foreground">
            {doc.summary}
          </p>
        )}
        {doc.status === "failed" && doc.error && (
          <p className="mt-1 text-xs text-destructive">{doc.error}</p>
        )}
      </TableCell>
      <TableCell>
        <span
          className={cn(
            "px-2 py-0.5 text-xs font-semibold",
            STATUS_CLASS[doc.status],
          )}
        >
          {statusText(doc)}
        </span>
        {doc.can_reprocess && (
          <div className="mt-1">
            <Button
              type="button"
              variant="link"
              size="xs"
              className="h-auto px-0"
              onClick={(e) => {
                e.stopPropagation();
                onReadAgain(doc.id);
              }}
            >
              Read it again
            </Button>
          </div>
        )}
      </TableCell>
      <TableCell className="whitespace-normal">
        <div className="text-sm">{contentSummary(doc)}</div>
        {pictures && (
          <div className="text-xs text-muted-foreground">{pictures}</div>
        )}
        {indexing && (
          <div className="text-xs text-muted-foreground">{indexing}</div>
        )}
        {cardCount && (
          <div className="text-xs text-muted-foreground">{cardCount}</div>
        )}
      </TableCell>
      <TableCell className="max-w-56 whitespace-normal text-sm">
        {doc.offerings.length === 0 ? (
          <span className="text-muted-foreground">General</span>
        ) : (
          doc.offerings.map((o) => o.name).join(", ")
        )}
      </TableCell>
      <TableCell className="whitespace-nowrap text-sm text-muted-foreground">
        {timeAgo(doc.updated_at)}
      </TableCell>
      <TableCell>
        <ChevronRight
          className="size-4 text-muted-foreground transition-transform group-hover:translate-x-0.5 motion-reduce:transition-none"
          aria-hidden="true"
        />
      </TableCell>
    </TableRow>
  );
}
