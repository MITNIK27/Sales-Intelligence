"""Turning a pasted link into what it points to: a Google Doc, Slides deck, Sheet, a Drive file or
a Drive folder. Anything else (a Google Site, a web page, a Form) is said to be unsupported, with a
reason a person can read. Pure code: no network, no database."""

import re
from dataclasses import dataclass
from urllib.parse import parse_qs, urlparse

# What a link points to. `file` is a Drive file whose type is only known once it is looked up
# (a PDF, a Word file, a PowerPoint file); the three Google kinds are known from the link alone.
KIND_DOC = "doc"
KIND_SLIDES = "slides"
KIND_SHEET = "sheet"
KIND_FILE = "file"
KIND_FOLDER = "folder"
KIND_UNSUPPORTED = "unsupported"
LINK_KINDS = (KIND_DOC, KIND_SLIDES, KIND_SHEET, KIND_FILE, KIND_FOLDER, KIND_UNSUPPORTED)

# The business units a source can be labelled with (a tag for now, not tied to offerings): the five
# units, and "other" for material that belongs to none of them (owner, 2026-12-22).
BUSINESS_UNITS = ("storage", "servicenow", "salesforce", "bfsi", "aile", "other")
BUSINESS_UNIT_LABEL = {
    "storage": "Storage",
    "servicenow": "ServiceNow",
    "salesforce": "Salesforce",
    "bfsi": "BFSI",
    "aile": "AI Led Engineering",
    "other": "Other",
}

MAX_URL_LENGTH = 1000

_ID = r"([A-Za-z0-9_-]{10,128})"
_DOCS_HOST = "docs.google.com"
_DRIVE_HOST = "drive.google.com"
_GOOGLE_PATHS: tuple[tuple[str, str], ...] = (
    (rf"^/document/(?:u/\d+/)?d/{_ID}", KIND_DOC),
    (rf"^/presentation/(?:u/\d+/)?d/{_ID}", KIND_SLIDES),
    (rf"^/spreadsheets/(?:u/\d+/)?d/{_ID}", KIND_SHEET),
)
_FILE_PATH = re.compile(rf"^/file/(?:u/\d+/)?d/{_ID}")
_FOLDER_PATH = re.compile(rf"^/drive/(?:u/\d+/)?folders/{_ID}")
_ID_QUERY = re.compile(r"^[A-Za-z0-9_-]{10,128}$")
_LINK_IN_TEXT = re.compile(r"https?://[^\s<>\"')\]]+")


@dataclass(frozen=True)
class ParsedLink:
    kind: str
    drive_id: str | None
    # Why a link is unsupported, in words for the person who pasted it. None when it is supported.
    reason: str | None = None

    @property
    def supported(self) -> bool:
        return self.kind != KIND_UNSUPPORTED


def _unsupported(reason: str) -> ParsedLink:
    return ParsedLink(KIND_UNSUPPORTED, None, reason)


def parse_link(url: str) -> ParsedLink:
    """What a link points to. Only https links on Google's own Docs and Drive hosts are read."""
    cleaned = (url or "").strip()
    if not cleaned:
        return _unsupported("The link is empty.")
    if len(cleaned) > MAX_URL_LENGTH:
        return _unsupported("The link is too long.")
    try:
        parts = urlparse(cleaned)
    except ValueError:
        return _unsupported("This is not a valid link.")
    if parts.scheme != "https" or not parts.hostname:
        return _unsupported("This is not an https link.")
    host = parts.hostname.lower()
    path = parts.path

    if host == "sites.google.com":
        return _unsupported(
            "This is a Google Site. Sites cannot be read through Drive; share the documents "
            "it links to instead."
        )
    if host == _DOCS_HOST:
        for pattern, kind in _GOOGLE_PATHS:
            found = re.match(pattern, path)
            if found:
                return ParsedLink(kind, found.group(1))
        if path.startswith("/forms"):
            return _unsupported("Google Forms are not read.")
        return _unsupported("This Google link is not a Doc, Slides deck or Sheet.")
    if host == _DRIVE_HOST:
        found = _FILE_PATH.match(path)
        if found:
            return ParsedLink(KIND_FILE, found.group(1))
        found = _FOLDER_PATH.match(path)
        if found:
            return ParsedLink(KIND_FOLDER, found.group(1))
        if path in ("/open", "/uc", "/file/d"):
            identifier = (parse_qs(parts.query).get("id") or [""])[0]
            if _ID_QUERY.match(identifier):
                return ParsedLink(KIND_FILE, identifier)
        return _unsupported("This Drive link is not a file or a folder.")
    return _unsupported("This is not a Google Drive or Google Docs link.")


def drive_links_in(urls: list[str]) -> tuple[list[ParsedLink], list[str]]:
    """Splits links found in a file into the ones Drive can read (once each, in order) and the
    others (kept as text, so they can be listed as not read)."""
    readable: list[ParsedLink] = []
    seen: set[str] = set()
    other: list[str] = []
    for url in urls:
        parsed = parse_link(url)
        if parsed.supported and parsed.drive_id is not None:
            if parsed.drive_id not in seen:
                seen.add(parsed.drive_id)
                readable.append(parsed)
        elif url not in other:
            other.append(url)
    return readable, other


def urls_in_text(text: str) -> list[str]:
    """Web addresses written out in plain text, without the punctuation that follows them."""
    return [match.rstrip(".,;:") for match in _LINK_IN_TEXT.findall(text or "")]
