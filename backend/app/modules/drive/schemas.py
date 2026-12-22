import uuid
from datetime import datetime
from typing import Any, Literal

from pydantic import BaseModel, ConfigDict, Field


class DriveStatus(BaseModel):
    """Whether the server can read Drive, whose access reads it ("user": the person who presses
    Check now; "service_account": the server's own account, whose address links are shared with),
    and the last check, with whose access it read."""

    enabled: bool
    access: Literal["user", "service_account"]
    ready: bool
    account_email: str | None
    problem: str | None
    business_units: dict[str, str]
    running: bool
    # A person pressed Stop: the check ends after the file it is on.
    stop_requested: bool
    job_id: uuid.UUID | None
    progress: dict[str, Any] | None
    last_checked_at: datetime | None
    last_result: dict[str, Any] | None
    last_read_as: str | None
    last_error: str | None
    # DRIVE_ACCESS=user: the signed-in person has given their read-only Google permission (kept by
    # the server), so Check starts at once; and the app's Google ID, to open the window when not.
    connected: bool = False
    google_client_id: str | None = None


class DriveSourceOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    url: str
    kind: str
    business_unit: str
    title: str | None
    enabled: bool
    access_state: str
    last_checked_at: datetime | None
    last_status: str | None
    depth: int
    found_via_id: uuid.UUID | None
    # Who added it (a rep may check only their own links).
    created_by: uuid.UUID | None
    created_at: datetime
    # How many of its files are in each state: synced, skipped, failed, removed, excluded, waiting.
    files: dict[str, int] = Field(default_factory=dict)
    # Phase 13: how many of its documents are still being read: "queued" (waiting their turn) and
    # "processing" (being read now).
    reading: dict[str, int] = Field(default_factory=dict)


class DriveSourceIn(BaseModel):
    url: str = Field(min_length=1, max_length=1000)
    business_unit: str


class DriveSourceUpdate(BaseModel):
    business_unit: str | None = None
    enabled: bool | None = None


class DriveFileOut(BaseModel):
    model_config = ConfigDict(from_attributes=True)

    id: uuid.UUID
    drive_id: str
    name: str
    mime_type: str
    state: str
    reason: str | None
    modified_time: datetime | None
    last_checked_at: datetime | None
    document_id: uuid.UUID | None
    web_links: list[str] | None
    # Phase 13: the subfolder it sits in below the link ("BFSI / 2026"), and, once it is in the
    # library, how its document's reading is going: queued (with its place in line), processing,
    # ready or failed.
    folder_path: str | None = None
    document_status: str | None = None
    queue_position: int | None = None


class ConnectRequest(BaseModel):
    """The one-time code from the person's Google window. Turned into a kept permission on the
    server; never stored as it is and never sent back."""

    code: str = Field(min_length=1, max_length=2048)


class ConnectedOut(BaseModel):
    """Whose Google account the kept permission belongs to. Never the permission itself."""

    email: str


class SyncStarted(BaseModel):
    job_id: uuid.UUID


class SyncStopped(BaseModel):
    """What Stop did: "withdrawn" (it had not started), "stopping" (ends after the file it is on),
    "closed" (its worker was gone) or "none" (nothing was running)."""

    outcome: Literal["none", "withdrawn", "stopping", "closed"]


class SourceRemoved(BaseModel):
    documents_removed: int
