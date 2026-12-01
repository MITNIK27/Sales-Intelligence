"""The check that tells administrators by email when something is down. It is its own process, run
by the team's scheduler every few minutes, so it still works when the API or the worker is the thing
that has stopped. It remembers what it already told people in a small file (not the database, which
may be the problem), so one outage is one email, one more when it is over, and a reminder every six
hours in between."""

import asyncio
import json
import logging
import socket
import sys
from collections.abc import Callable
from dataclasses import dataclass, field
from datetime import UTC, datetime, timedelta
from pathlib import Path
from typing import Any

import httpx
from sqlalchemy import text

from app.core.config import Settings, get_settings
from app.core.logging import configure_logging
from app.db import models as _models  # noqa: F401 - registers all models with SQLAlchemy
from app.db.session import SessionLocal, use_role
from app.modules.monitor.alerts import evaluate_alerts
from app.modules.monitor.notify import SendResult, email_configured, send_email

logger = logging.getLogger(__name__)

STATE_FILE = "monitor-state.json"
REMIND_EVERY = timedelta(hours=6)
API_CHECK_SECONDS = 10.0


@dataclass(frozen=True)
class Problem:
    key: str
    title: str
    detail: str


@dataclass
class Decision:
    messages: list[tuple[str, str, str]] = field(default_factory=list)  # (key, subject, body)
    state: dict[str, Any] = field(default_factory=dict)


def _iso(moment: datetime) -> str:
    return moment.astimezone(UTC).isoformat(timespec="seconds")


def _when(iso: str) -> str:
    return datetime.fromisoformat(iso).astimezone(UTC).strftime("%Y-%m-%d %H:%M UTC")


def _footer() -> str:
    return (
        f"\nServer: {socket.gethostname()}\n"
        "Administrators can see more in the app: open Monitor in the Configure menu.\n"
    )


def decide(
    state: dict[str, Any],
    problems: list[Problem],
    now: datetime,
    remind_every: timedelta = REMIND_EVERY,
) -> Decision:
    """What to email now, and the state to remember. Pure, so it is tested without a mail server."""
    known: dict[str, dict[str, Any]] = dict(state.get("problems", {}))
    decision = Decision()
    now_iso = _iso(now)
    current = {p.key: p for p in problems}
    new_state: dict[str, dict[str, Any]] = {}

    for key, problem in current.items():
        before = known.get(key)
        if before is None:
            new_state[key] = {"since": now_iso, "last_notified": now_iso, "title": problem.title}
            decision.messages.append(
                (
                    key,
                    f"[Sales Intelligence] PROBLEM: {problem.title}",
                    f"{problem.title}\n\n{problem.detail}\n\nFirst noticed: {_when(now_iso)}\n"
                    + _footer(),
                )
            )
            continue
        new_state[key] = dict(before)
        last = datetime.fromisoformat(before.get("last_notified", before["since"]))
        if now - last >= remind_every:
            new_state[key]["last_notified"] = now_iso
            decision.messages.append(
                (
                    key,
                    f"[Sales Intelligence] STILL A PROBLEM: {problem.title}",
                    f"{problem.title}\n\n{problem.detail}\n\nSince: {_when(before['since'])}\n"
                    + _footer(),
                )
            )

    for key, before in known.items():
        if key not in current:
            title = before.get("title", key)
            decision.messages.append(
                (
                    key,
                    f"[Sales Intelligence] Recovered: {title}",
                    f"{title}\n\nIt is working again as of {_when(now_iso)}. "
                    f"It was a problem since {_when(before['since'])}.\n" + _footer(),
                )
            )
    decision.state = {"problems": new_state}
    return decision


def load_state(path: Path) -> dict[str, Any]:
    try:
        data = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    return data if isinstance(data, dict) else {}


def save_state(path: Path, state: dict[str, Any]) -> None:
    try:
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_text(json.dumps(state, indent=2), encoding="utf-8")
    except OSError as exc:
        logger.warning("could not save the monitor state: %s", type(exc).__name__)


async def collect_problems(settings: Settings) -> list[Problem]:
    """Everything wrong right now: does the API answer, does the database, and the worker and queue
    conditions an administrator sees in the app."""
    problems: list[Problem] = []
    try:
        async with httpx.AsyncClient(timeout=API_CHECK_SECONDS) as client:
            response = await client.get(settings.monitor_api_url)
        if response.status_code != 200:
            raise httpx.HTTPError(f"status {response.status_code}")
    except httpx.HTTPError:
        problems.append(
            Problem(
                "api_down",
                "The Sales Intelligence API is not answering",
                f"{settings.monitor_api_url} did not answer within {API_CHECK_SECONDS:.0f} "
                "seconds. People cannot use the app. Check that the API is running on the server.",
            )
        )
    try:
        async with SessionLocal() as session:
            await session.execute(text("select 1"))
            for alert in await evaluate_alerts(session):
                problems.append(Problem(alert.key, alert.title, alert.detail))
    except Exception as exc:  # noqa: BLE001 - any failure here is the finding
        problems.append(
            Problem(
                "database_down",
                "The database is not answering",
                f"The check could not use the database ({type(exc).__name__}). Check that the "
                "PostgreSQL service is running.",
            )
        )
    return problems


async def run_once(
    settings: Settings | None = None,
    now: datetime | None = None,
    send: Callable[[Settings, str, str], SendResult] = send_email,
) -> Decision:
    settings = settings or get_settings()
    moment = now or datetime.now(UTC)
    state_path = Path(settings.log_dir) / STATE_FILE
    problems = await collect_problems(settings)
    decision = decide(load_state(state_path), problems, moment)

    previous = load_state(state_path).get("problems", {})
    final = dict(decision.state.get("problems", {}))
    for key, subject, body in decision.messages:
        result = send(settings, subject, body)
        if result == "failed":
            # Not told yet: put the old note back so the next check tries again.
            if key in previous:
                final[key] = previous[key]
            else:
                final.pop(key, None)
    decision.state = {"problems": final}
    save_state(state_path, decision.state)
    return decision


def main() -> int:
    configure_logging("monitor")
    use_role("worker")
    decision = asyncio.run(run_once())
    problems = list(decision.state.get("problems", {}))
    configured = "on" if email_configured(get_settings()) else "off (no mail server or address set)"
    print(
        f"{datetime.now(UTC):%Y-%m-%d %H:%M:%S} monitor check: "
        f"{len(problems)} problem(s) {problems if problems else ''}; "
        f"{len(decision.messages)} email(s) due; email {configured}",
        flush=True,
    )
    return 0


if __name__ == "__main__":
    sys.exit(main())
