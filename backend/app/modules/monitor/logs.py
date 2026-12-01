"""Reading the API's and the worker's log files for the Monitor tab.

Only the two known files are ever opened (the browser names a source, never a path), reading is
bounded, and every line is cleaned before it leaves the server: colour codes are removed and
anything that looks like a key, a token, a password or an email address is masked. Logs can hold
company and contact names, which is why this is for admins only."""

import re
from dataclasses import dataclass
from pathlib import Path

# source name -> file name inside the log folder. The names are what the start commands write.
LOG_FILES = {"api": "api.log", "worker": "worker.log"}

MAX_LINES = 500
MAX_BYTES = 256 * 1024
BIG_FILE_BYTES = 50 * 1024 * 1024

_ANSI = re.compile(r"\x1b\[[0-9;]*[A-Za-z]")
_PATTERNS: tuple[tuple[re.Pattern[str], str], ...] = (
    # A sign-in token (a JWT), whatever it is used for.
    (re.compile(r"eyJ[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}\.[A-Za-z0-9_\-]{8,}"), "[token]"),
    (re.compile(r"(?i)\bBearer\s+[A-Za-z0-9._~+/=\-]{8,}"), "Bearer [hidden]"),
    # user:password@host inside an address.
    (re.compile(r"(?<=://)[^/\s:@]+:[^/\s@]+@"), "[hidden]@"),
    # The forms of the keys this application uses, and anything that says it is one.
    (re.compile(r"\bgsk_[A-Za-z0-9]{16,}"), "[key]"),
    (re.compile(r"\bAIza[0-9A-Za-z_\-]{16,}"), "[key]"),
    (re.compile(r"\bAQ\.[A-Za-z0-9_\-]{16,}"), "[key]"),
    (re.compile(r"\bsk-[A-Za-z0-9_\-]{16,}"), "[key]"),
    (re.compile(r"\bctxt[A-Za-z0-9_\-]{12,}"), "[key]"),
    (re.compile(r"\b[0-9a-fA-F]{32,}\b"), "[key]"),
    (
        re.compile(r"(?i)\b(api[_-]?key|key|token|secret|password|passwd)=([^&\s\"']+)"),
        r"\1=[hidden]",
    ),
    (re.compile(r"[A-Za-z0-9._%+\-]+@[A-Za-z0-9\-]+(?:\.[A-Za-z0-9\-]+)+"), "[email]"),
)
_LEVEL = re.compile(r"\b(CRITICAL|ERROR|WARNING|WARN|INFO|DEBUG)\b")


def clean(line: str) -> str:
    """One log line as it may be shown: no colour codes, nothing secret."""
    text = _ANSI.sub("", line.rstrip("\r\n"))
    for pattern, replacement in _PATTERNS:
        text = pattern.sub(replacement, text)
    return text


def level_of(line: str) -> str:
    """The level a line was logged at, from the first level word near its start; lines without one
    (a traceback, a continuation) are "other"."""
    found = _LEVEL.search(line[:60])
    if found is None:
        return "other"
    level = found.group(1)
    return "WARNING" if level == "WARN" else level


@dataclass(frozen=True)
class LogLine:
    level: str
    text: str


@dataclass(frozen=True)
class Tail:
    lines: list[LogLine]
    # Where the next request should start reading, so following a file costs only what is new.
    offset: int
    size: int
    exists: bool
    too_big: bool


def log_path(directory: str, source: str) -> Path | None:
    """The file for a known source, or None for anything else."""
    name = LOG_FILES.get(source)
    return Path(directory) / name if name else None


def read_tail(
    path: Path,
    after: int | None = None,
    max_lines: int = MAX_LINES,
    max_bytes: int = MAX_BYTES,
) -> Tail:
    """The end of a log file. With `after` (an offset from an earlier call) only what was added
    since; a file that has shrunk (it was archived and started again) is read from its end."""
    if not path.is_file():
        return Tail([], 0, 0, False, False)
    size = path.stat().st_size
    start = max(0, size - max_bytes)
    if after is not None and 0 <= after <= size:
        start = max(after, size - max_bytes)
    with path.open("rb") as handle:
        handle.seek(start)
        raw = handle.read(max_bytes)
    text = raw.decode("utf-8", errors="replace")
    # A last line still being written is left for the next call, so it is never shown in halves.
    if text.endswith("\n"):
        body, partial = text, ""
    else:
        body, _, partial = text.rpartition("\n")
    consumed = len(raw) - len(partial.encode("utf-8"))
    pieces = body.split("\n")
    if start > 0 and after is None:
        pieces = pieces[1:]  # the first piece of a tail is usually half a line
    cleaned = [clean(p) for p in pieces if p.strip()]
    lines = [LogLine(level_of(p), p) for p in cleaned][-max_lines:]
    return Tail(lines, start + consumed, size, True, size > BIG_FILE_BYTES)


def filter_lines(lines: list[LogLine], level: str | None, query: str | None) -> list[LogLine]:
    """Keeps the lines at or above `level` and (case-insensitively) containing `query`. A line
    without a level of its own (a traceback) stays with the ERROR it belongs to when asked for
    errors or worse."""
    order = {"DEBUG": 0, "INFO": 1, "WARNING": 2, "ERROR": 3, "CRITICAL": 4}
    minimum = order.get((level or "").upper())
    needle = (query or "").lower()
    kept: list[LogLine] = []
    inside_problem = False
    for line in lines:
        if line.level != "other":
            inside_problem = order.get(line.level, 0) >= 3
        ranked = order.get(line.level)
        if minimum is not None:
            if ranked is None:
                if not inside_problem or minimum > 3:
                    continue
            elif ranked < minimum:
                continue
        if needle and needle not in line.text.lower():
            continue
        kept.append(line)
    return kept
