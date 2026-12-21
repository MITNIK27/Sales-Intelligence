"""What to do with each file Drive shows: read it as it is, export it first, read it as a sheet, or
skip it with a reason. Pure code: no network, no database."""

from dataclasses import dataclass
from datetime import datetime

MIME_DOC = "application/vnd.google-apps.document"
MIME_SLIDES = "application/vnd.google-apps.presentation"
MIME_SHEET = "application/vnd.google-apps.spreadsheet"
MIME_FOLDER = "application/vnd.google-apps.folder"
MIME_SHORTCUT = "application/vnd.google-apps.shortcut"

MIME_DOCX = "application/vnd.openxmlformats-officedocument.wordprocessingml.document"
MIME_PPTX = "application/vnd.openxmlformats-officedocument.presentationml.presentation"
MIME_PDF = "application/pdf"

# What each read plan does with the file.
ACTION_DOWNLOAD = "download"  # a PDF, Word, PowerPoint, Markdown or text file: read as it is
ACTION_EXPORT = "export"  # a Google Doc or Slides deck: exported to Word or PowerPoint first
ACTION_SHEET = "sheet"  # a Google Sheet: read cell by cell
ACTION_FOLDER = "folder"  # its files are read, one level at a time
ACTION_SKIP = "skip"

_DOWNLOAD_BY_MIME = {
    MIME_PDF: ".pdf",
    MIME_DOCX: ".docx",
    MIME_PPTX: ".pptx",
    "text/plain": ".txt",
    "text/markdown": ".md",
    "text/x-markdown": ".md",
}
_DOWNLOAD_EXTENSIONS = (".pdf", ".docx", ".pptx", ".md", ".markdown", ".txt")
_EXPORT = {MIME_DOC: (MIME_DOCX, ".docx"), MIME_SLIDES: (MIME_PPTX, ".pptx")}


@dataclass(frozen=True)
class DriveFileInfo:
    """What Drive says about one file, without its content."""

    id: str
    name: str
    mime_type: str
    modified_time: datetime | None = None
    # Changes whenever the content does, for files that have revisions (not Google's own types).
    revision_id: str | None = None
    md5: str | None = None
    size: int | None = None
    web_link: str | None = None
    # Set on a shortcut: the file it points to.
    shortcut_target_id: str | None = None

    @property
    def version_key(self) -> str:
        """Changes when the file changes: the revision if there is one, else the modified time."""
        if self.revision_id:
            return self.revision_id
        return self.modified_time.isoformat() if self.modified_time else (self.md5 or "")


@dataclass(frozen=True)
class ReadPlan:
    action: str
    # For an export, the type Drive converts it to; for a download or an export, the file name
    # the document reader sees (its extension decides how it is read).
    export_mime: str | None = None
    filename: str | None = None
    reason: str | None = None


def with_extension(name: str, extension: str) -> str:
    return name if name.lower().endswith(extension) else f"{name}{extension}"


def plan_for(info: DriveFileInfo) -> ReadPlan:
    mime = info.mime_type
    if mime == MIME_FOLDER:
        return ReadPlan(ACTION_FOLDER)
    if mime == MIME_SHEET:
        return ReadPlan(ACTION_SHEET, filename=with_extension(info.name, ".md"))
    if mime in _EXPORT:
        export_mime, extension = _EXPORT[mime]
        return ReadPlan(
            ACTION_EXPORT, export_mime=export_mime, filename=with_extension(info.name, extension)
        )
    if mime == MIME_SHORTCUT:
        return ReadPlan(ACTION_SKIP, reason="A shortcut to a file that could not be opened.")
    if mime in _DOWNLOAD_BY_MIME:
        return ReadPlan(
            ACTION_DOWNLOAD, filename=with_extension(info.name, _DOWNLOAD_BY_MIME[mime])
        )
    if info.name.lower().endswith(_DOWNLOAD_EXTENSIONS):
        return ReadPlan(ACTION_DOWNLOAD, filename=info.name)
    if mime.startswith("application/vnd.google-apps."):
        return ReadPlan(
            ACTION_SKIP, reason="This kind of Google file (drawing, form, site) is not read."
        )
    if mime.startswith(("image/", "video/", "audio/")):
        return ReadPlan(ACTION_SKIP, reason="Pictures, video and audio are not read.")
    return ReadPlan(ACTION_SKIP, reason=f"This file type ({mime or 'unknown'}) is not read.")
