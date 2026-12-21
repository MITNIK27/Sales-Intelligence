"""Which jobs may run side by side in the worker, and which must not.

A long job (a website check, a whole Market Discovery run, a bulk step, a document being read) must
never hold up a quick one a person is waiting for (a draft, a recommendation, a single company), so
the worker runs a few jobs at once and caps how many of them may be long: a quick job always has a
free slot. Two jobs about the same company, or the same run, never run together, so they cannot
trip over each other."""

from typing import Any

# Jobs that take minutes, or an unbounded amount of work. Everything else is quick.
LONG_JOB_TYPES = frozenset(
    {
        "sync_offerings",
        "market_discovery",
        "auto_pipeline",
        "bulk_qualify",
        "bulk_confirm",
        "verify_contacts",
        "ingest_csv",
        "ingest_document",
        "embed_document",
        "summarise_document",
        "sync_drive",
    }
)

# Payload fields that name what a job works on.
_KEY_FIELDS = (("company_id", "company"), ("ingestion_run_id", "run"))


def is_long(job_type: str) -> bool:
    return job_type in LONG_JOB_TYPES


def conflict_keys(payload: dict[str, Any] | None) -> frozenset[str]:
    """What this job works on, as keys: two jobs sharing a key must not run at the same time."""
    found: set[str] = set()
    for field, label in _KEY_FIELDS:
        value = (payload or {}).get(field)
        if value:
            found.add(f"{label}:{value}")
    return frozenset(found)
