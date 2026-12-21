"""What a person is told when a background job fails. The raw exception (SQL, parameters, vendor
responses) goes to the log only; the screen gets a short sentence that says what to do."""

from sqlalchemy.exc import IntegrityError

from app.modules.usage.recorder import short_error

# Exceptions whose own message was written for people, so it is shown as it is.
_READABLE = (ValueError, LookupError)
_MAX_LEN = 200

GENERIC = "Something went wrong while running this. It has been logged; please try again."
DUPLICATE = (
    "This company already exists in your list under another record, so nothing was changed. "
    "Open it from the Companies page."
)
IN_USE = "This could not be saved because other records still depend on it. Nothing was changed."
BUSY = "The AI service is busy right now. Wait a minute and try again."
SLOW = "A data provider did not respond in time. Try again in a moment."


def _is_unique_violation(exc: IntegrityError) -> bool:
    detail = f"{type(exc.orig).__name__} {exc.orig}".lower()
    return "unique" in detail or "duplicate key" in detail


_LOG_MAX = 300
# SQLAlchemy's own notes that come before the database's message and say nothing about the cause.
_NOISE = ("(raised as a result of", "(background on this error")


def error_for_log(exc: BaseException) -> str:
    """One short line for the log: what failed and why, never the data. For a database error it is
    the database's own message (a SQLAlchemy error otherwise starts with an autoflush note and goes
    on to the statement); for anything else its first line. Keys and tokens are masked."""
    source: BaseException = getattr(exc, "orig", None) or exc
    lines = [
        line.strip()
        for line in str(source).splitlines()
        if line.strip() and not line.strip().lower().startswith(_NOISE)
        and not line.strip().startswith(("[SQL", "[parameters"))
    ]
    first = lines[0] if lines else ""
    return short_error(f"{type(source).__name__}: {first}", _LOG_MAX)


def friendly_error(exc: BaseException) -> str:
    text = str(exc)
    lowered = text.lower()
    if isinstance(exc, IntegrityError):
        return DUPLICATE if _is_unique_violation(exc) else IN_USE
    if any(token in lowered for token in ("429", "rate limit", "quota", "resource_exhausted")):
        return BUSY
    if any(token in type(exc).__name__.lower() for token in ("timeout", "connect")):
        return SLOW
    # Our own error types (and GeminiClientError / LLMError) carry readable messages. Anything
    # that looks like SQL or a stack of parameters never does.
    readable = isinstance(exc, _READABLE) or type(exc).__name__ in _READABLE_NAMES
    if readable and "[SQL" not in text and "\n" not in text:
        return text[:_MAX_LEN]
    return GENERIC


_READABLE_NAMES = {
    "GeminiClientError",
    "LLMError",
    "NoCriteriaConfiguredError",
    "CompanyNotFoundError",
    "DocumentReadError",
    # Google Drive (Phase 11): written for the person who manages the links.
    "DriveError",
    "NotConfiguredError",
    "NotSharedError",
}
