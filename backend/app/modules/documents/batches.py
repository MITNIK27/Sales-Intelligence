"""Reading a folder one file at a time, and the folder a document came from.

Every file of one import (one Drive link and what it leads to, or one press of Read in the upload
box) carries the same batch key on its version, and every job about that version (reading it,
the meaning index, the summary and cards) carries the key in its payload. The worker never runs two
jobs that share a key (`jobs.lanes`), so a folder of forty files takes one worker slot and is read
in order, and a draft or a Quick Check is never held up behind it. A file uploaded on its own has
no key and is read as before."""

import re
import uuid
from typing import Any

from sqlalchemy.ext.asyncio import AsyncSession

from app.modules.documents.models import DocumentVersion

BATCH_FIELD = "batch"
BATCH_CHARS = 64
FOLDER_CHARS = 500
FOLDER_SEPARATOR = " / "

_CONTROL = re.compile(r"[\x00-\x1f\x7f]")


def drive_batch(source_id: uuid.UUID) -> str:
    return f"drive:{source_id}"


def upload_batch(batch_id: uuid.UUID) -> str:
    return f"upload:{batch_id}"


def with_batch(payload: dict[str, Any], batch_key: str | None) -> dict[str, Any]:
    """The job payload, with the batch key when there is one."""
    return {**payload, BATCH_FIELD: batch_key} if batch_key else payload


async def version_batch(session: AsyncSession, version_id: uuid.UUID) -> str | None:
    version = await session.get(DocumentVersion, version_id)
    return version.batch_key if version is not None else None


def clean_folder(text: str | None) -> str | None:
    """A folder path as people read it: "Case studies / BFSI". Accepts "a/b", "a\\b" or "a / b";
    drops empty parts, "." and "..", and control characters. Cut at a part, never mid-name."""
    if not text:
        return None
    parts = [
        part
        for part in (_CONTROL.sub("", p).strip() for p in re.split(r"\s*[/\\]\s*", text))
        if part and part not in (".", "..")
    ]
    kept: list[str] = []
    for part in parts:
        joined = FOLDER_SEPARATOR.join([*kept, part])
        if len(joined) > FOLDER_CHARS:
            if not kept:
                kept.append(part[:FOLDER_CHARS])
            break
        kept.append(part)
    return FOLDER_SEPARATOR.join(kept) or None


def join_folder(*parts: str | None) -> str | None:
    return clean_folder(FOLDER_SEPARATOR.join(p for p in parts if p))
