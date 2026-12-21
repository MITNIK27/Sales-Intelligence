import logging
import logging.handlers
from pathlib import Path

from app.core.config import get_settings

# ANSI color codes, kept minimal (no colorama/rich dependency) — supported by Windows Terminal,
# PowerShell 5.1+, and every common Unix terminal. Only the level name is colored; timestamp,
# logger name, and message stay plain so the color doesn't fight with terminal themes.
_LEVEL_COLORS = {
    logging.DEBUG: "\033[36m",  # cyan
    logging.INFO: "\033[32m",  # green
    logging.WARNING: "\033[33m",  # yellow
    logging.ERROR: "\033[31m",  # red
    logging.CRITICAL: "\033[41m",  # red background
}
_RESET = "\033[0m"

# Third-party loggers that are useful when actively debugging that specific layer, but otherwise
# drown out application log lines (job lifecycle, request handling, our own errors) — quieted
# regardless of the configured app log level. SQLAlchemy's query echo is controlled separately by
# Settings.sql_echo; this only covers the case where something else enables it.
_QUIET_LOGGERS = ["sqlalchemy.engine", "sqlalchemy.pool", "httpx", "httpcore"]

# google_genai logs a static "AFC is enabled..." INFO line plus a "not recommended, use
# AsyncChat instead" WARNING on every single call — neither is actionable (we're not switching
# to its chat-session API), so this one is quieted a level further than the others above.
_SILENT_LOGGERS = ["google_genai"]


class _HumanFormatter(logging.Formatter):
    """`color` is for a person watching a terminal. Written to a file (the server's log files, which
    the Monitor tab reads) there are no colour codes, and the date is included."""

    def __init__(self, fmt: str, datefmt: str, color: bool) -> None:
        super().__init__(fmt, datefmt)
        self._color = color

    def format(self, record: logging.LogRecord) -> str:
        color = _LEVEL_COLORS.get(record.levelno, "") if self._color else ""
        reset = _RESET if self._color else ""
        record.levelname = f"{color}{record.levelname:<8}{reset}"
        # Drop the "app." prefix every one of our own loggers shares — the level/message carry
        # the signal, the full dotted module path rarely adds anything at a glance.
        record.name = record.name.removeprefix("app.")
        return super().format(record)


# One log line is at most this long: a net for anything that logs a big value (a page of text, a
# whole response). The cause of a failure fits well within it.
LOG_MESSAGE_MAX = 2000


class _ShortenLongMessages(logging.Filter):
    """Cuts a message over `LOG_MESSAGE_MAX` characters, so a log file keeps what went wrong and
    where, never pages of data."""

    def filter(self, record: logging.LogRecord) -> bool:
        message = record.getMessage()
        if len(message) > LOG_MESSAGE_MAX:
            record.msg = message[:LOG_MESSAGE_MAX] + " … shortened"
            record.args = None
        return True


# The loggers uvicorn sets up for itself (they do not pass their records on to the root logger).
# `uvicorn.error` passes its records up to `uvicorn`, so it needs none of its own.
_UVICORN_LOGGERS = ("uvicorn", "uvicorn.access")
_FILE_HANDLER_TAG = "si_file_handler"
LOG_FILE_BYTES = 10 * 1024 * 1024
LOG_FILE_BACKUPS = 5


def _file_handler(name: str, directory: str) -> logging.Handler | None:
    """A rotating log file `<directory>/<name>.log`, in the format the Monitor tab reads: the full
    date, no colour codes. None (with a note on the console) when the file cannot be made: logging
    to a file must never stop a program from starting."""
    try:
        Path(directory).mkdir(parents=True, exist_ok=True)
        handler = logging.handlers.RotatingFileHandler(
            Path(directory) / f"{name}.log",
            maxBytes=LOG_FILE_BYTES,
            backupCount=LOG_FILE_BACKUPS,
            encoding="utf-8",
            delay=True,  # opened on the first line, so an unused name leaves no empty file
        )
    except OSError as exc:
        logging.getLogger(__name__).warning("could not set up the log file %s.log: %s", name, exc)
        return None
    handler.setFormatter(
        _HumanFormatter(
            "%(asctime)s %(levelname)s %(name)s: %(message)s",
            datefmt="%Y-%m-%d %H:%M:%S",
            color=False,
        )
    )
    handler.addFilter(_ShortenLongMessages())
    setattr(handler, _FILE_HANDLER_TAG, True)
    return handler


def configure_logging(name: str | None = None) -> None:
    """Sets up logging for a program. With a `name` ("api", "worker", "monitor") and LOG_TO_FILE on,
    everything is also written to `<LOG_DIR>/<name>.log`, which is what the Monitor tab's Console
    shows. Calling it again does not add a second file handler."""
    settings = get_settings()
    handler = logging.StreamHandler()
    on_terminal = bool(getattr(handler.stream, "isatty", lambda: False)())
    formatter = _HumanFormatter(
        "%(asctime)s %(levelname)s %(name)s: %(message)s",
        datefmt="%H:%M:%S" if on_terminal else "%Y-%m-%d %H:%M:%S",
        color=on_terminal,
    )
    handler.setFormatter(formatter)
    handler.addFilter(_ShortenLongMessages())

    root = logging.getLogger()
    root.setLevel(settings.log_level)
    root.handlers = [handler]

    if name and settings.log_to_file:
        file_handler = _file_handler(name, settings.log_dir)
        if file_handler is not None:
            root.addHandler(file_handler)
            for logger_name in _UVICORN_LOGGERS:
                logger = logging.getLogger(logger_name)
                logger.handlers = [
                    h for h in logger.handlers if not getattr(h, _FILE_HANDLER_TAG, False)
                ]
                # Only a logger that does not pass its records up needs the handler itself; one
                # that does reaches the root's, and would otherwise be written twice.
                if not logger.propagate:
                    logger.addHandler(file_handler)

    for logger_name in _QUIET_LOGGERS:
        logging.getLogger(logger_name).setLevel(logging.WARNING)
    for logger_name in _SILENT_LOGGERS:
        logging.getLogger(logger_name).setLevel(logging.ERROR)
