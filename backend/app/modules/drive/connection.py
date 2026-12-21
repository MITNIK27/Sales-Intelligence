"""Each person's kept read-only Google permission (DRIVE_ACCESS=user, ADR 0021).

A person allows read-only Drive, Sheets and Slides once, in Google's window; the server turns the
one-time code into a lasting permission and keeps it, encrypted with DRIVE_TOKEN_KEY, so their
later checks never show the window again. Signing out of SI keeps it. It is forgotten (and
cancelled at Google) when the person is switched off, and forgotten when Google says it no longer
works; the next check then asks again.

The permission is decrypted only in `client_for`, which the worker calls at the start of a check;
nothing here logs it or returns it."""

import logging
import uuid
from dataclasses import dataclass
from datetime import UTC, datetime

from cryptography.fernet import Fernet, InvalidToken
from sqlalchemy import delete, select
from sqlalchemy.ext.asyncio import AsyncSession

from app.core.config import Settings
from app.modules.drive.client import (
    ALLOWED_SCOPES,
    AccessRefusedError,
    GoogleDriveClient,
    NotConfiguredError,
    PermissionEndedError,
    check_user_access,
    exchange_code,
    revoke_permission,
)
from app.modules.drive.models import DriveConnection

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Connected:
    """What the screen may know about a person's kept permission: that it exists, and whose."""

    email: str


def _fernet(settings: Settings) -> Fernet:
    key = (settings.drive_token_key or "").strip()
    if not key:
        raise NotConfiguredError("DRIVE_TOKEN_KEY is missing on the server.")
    try:
        return Fernet(key.encode())
    except ValueError as exc:
        raise NotConfiguredError("DRIVE_TOKEN_KEY on the server is not a valid key.") from exc


def setup_problem(settings: Settings) -> str | None:
    """Why kept permissions cannot be used on this server, or None when they can."""
    if not (settings.google_oauth_client_id or "").strip():
        return "GOOGLE_OAUTH_CLIENT_ID is missing on the server."
    if not (settings.google_oauth_client_secret or "").strip():
        return "GOOGLE_OAUTH_CLIENT_SECRET is missing on the server."
    try:
        _fernet(settings)
    except NotConfiguredError as exc:
        return str(exc)
    return None


async def _row(session: AsyncSession, user_id: uuid.UUID) -> DriveConnection | None:
    return (
        await session.execute(select(DriveConnection).where(DriveConnection.user_id == user_id))
    ).scalar_one_or_none()


async def connected(session: AsyncSession, user_id: uuid.UUID) -> Connected | None:
    row = await _row(session, user_id)
    return Connected(row.account_email) if row is not None else None


async def connect(
    session: AsyncSession,
    settings: Settings,
    *,
    organization_id: uuid.UUID,
    user_id: uuid.UUID,
    signed_in_email: str,
    code: str,
) -> Connected:
    """Keeps the permission a person just gave. Refused unless Google confirms it was given to this
    app, by the signed-in person's own account, for reading only (`check_user_access`). When Google
    gives no lasting permission (one was given before and is still kept), the kept one stays."""
    client_id = (settings.google_oauth_client_id or "").strip()
    given = await exchange_code(
        code.strip(), client_id, (settings.google_oauth_client_secret or "").strip()
    )
    email, _ = await check_user_access(given.access_token, client_id)
    if email != signed_in_email.strip().lower():
        if given.permission:
            await revoke_permission(given.permission)
        raise AccessRefusedError(
            f"Use the Google account you are signed in with ({signed_in_email}), not {email}."
        )
    row = await _row(session, user_id)
    if given.permission is None:
        if row is None:
            raise AccessRefusedError(
                "Google did not give a lasting permission. Remove Sales Intelligence in your "
                "Google Account (Security, Third-party access), then press Check again."
            )
        return Connected(row.account_email)
    encrypted = _fernet(settings).encrypt(given.permission.encode()).decode()
    if row is None:
        row = DriveConnection(
            organization_id=organization_id,
            user_id=user_id,
            account_email=email,
            permission=encrypted,
        )
        session.add(row)
    else:
        row.account_email = email
        row.permission = encrypted
    row.scopes = sorted(ALLOWED_SCOPES)
    await session.flush()
    return Connected(email)


async def client_for(
    session: AsyncSession, settings: Settings, user_id: uuid.UUID
) -> GoogleDriveClient:
    """A Drive client reading with this person's kept permission, for the worker. Raises
    `PermissionEndedError` when there is none (the next check asks for it again)."""
    row = await _row(session, user_id)
    if row is None:
        raise PermissionEndedError(
            "There is no Google permission for Drive for this person. Press Check to allow it."
        )
    try:
        permission = _fernet(settings).decrypt(row.permission.encode()).decode()
    except InvalidToken:
        # The key changed: the kept permission cannot be read, so it is asked for again.
        await forget(session, user_id, cancel=False)
        raise PermissionEndedError(
            "The kept Google permission could not be read. Press Check to allow it again."
        ) from None
    row.last_used_at = datetime.now(UTC)
    await session.flush()
    return GoogleDriveClient.for_kept_permission(
        permission,
        row.account_email,
        (settings.google_oauth_client_id or "").strip(),
        (settings.google_oauth_client_secret or "").strip(),
    )


async def forget(
    session: AsyncSession,
    user_id: uuid.UUID,
    *,
    cancel: bool = True,
    settings: Settings | None = None,
) -> bool:
    """Deletes a person's kept permission, and (with `cancel` and the key) cancels it at Google
    first. True when there was one. Cancelling is best effort: it is deleted either way."""
    row = await _row(session, user_id)
    if row is None:
        return False
    if cancel and settings is not None:
        try:
            permission = _fernet(settings).decrypt(row.permission.encode()).decode()
        except (InvalidToken, NotConfiguredError):
            permission = None
        if permission and not await revoke_permission(permission):
            logger.warning("drive permission for user %s could not be cancelled at Google", user_id)
    await session.execute(delete(DriveConnection).where(DriveConnection.user_id == user_id))
    await session.flush()
    return True
