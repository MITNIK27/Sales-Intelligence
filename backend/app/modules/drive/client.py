"""Talking to Google Drive and Sheets, read-only.

`DriveClient` is the small interface the sync needs; `GoogleDriveClient` is the real one (plain
HTTPS through httpx) and tests use a fake. Whose access it reads with is a `TokenSource`:
- `KeptUserAccess`: a person's lasting read-only permission, given once in a Google window and kept
  (encrypted) by the server (ADR 0021). An hour's access is made from it when needed, and renewed.
- `UserAccessToken`: an hour's access given for one check (checks queued before the kept permission
  existed); never renewed, so when Google stops accepting it the check stops.
- `ServiceAccountToken`: a Google account of the server's own, signed in with its key.
Nothing here writes to Drive: only the read-only scopes are ever asked for.

Google answers "not found" for a file that exists but is not shared with the account, so the two
cannot be told apart; both become `NotSharedError`, and the screen says what to do about it."""

import asyncio
import json
import logging
import time
from dataclasses import dataclass
from datetime import UTC, datetime
from typing import Any, Protocol

import httpx
from google.auth import crypt as google_crypt
from google.auth import jwt as google_jwt

from app.modules.drive.files import DriveFileInfo
from app.modules.drive.sheets import Cell, Tab
from app.modules.drive.slides import Slide, deck_slides

logger = logging.getLogger(__name__)

SCOPES = (
    "https://www.googleapis.com/auth/drive.readonly",
    "https://www.googleapis.com/auth/spreadsheets.readonly",
    "https://www.googleapis.com/auth/presentations.readonly",
)
_TOKEN_URL = "https://oauth2.googleapis.com/token"
_REVOKE_URL = "https://oauth2.googleapis.com/revoke"
# Says whose a user's access token is, which scopes it carries and how long it has left. The token
# goes in the body, not the address: addresses are written to logs.
_TOKENINFO_URL = "https://oauth2.googleapis.com/tokeninfo"
_DRIVE = "https://www.googleapis.com/drive/v3"
_SHEETS = "https://sheets.googleapis.com/v4/spreadsheets"
_SLIDES = "https://slides.googleapis.com/v1/presentations"
_FILE_FIELDS = (
    "id,name,mimeType,modifiedTime,headRevisionId,md5Checksum,size,webViewLink,shortcutDetails"
)
_TIMEOUT = httpx.Timeout(60.0, connect=15.0)
_RETRY_STATUSES = (429, 500, 502, 503, 504)
# Google answers 403 for being asked too fast too; those are asked again, unlike a real refusal.
_BUSY_REASONS = ("userRateLimitExceeded", "rateLimitExceeded", "backendError")


class DriveError(Exception):
    """Drive could not be read for a reason a person may need to know."""


class NotConfiguredError(DriveError):
    """No service account is set up on this server."""


class NotSharedError(DriveError):
    """The file is not shared with the account reading it, or the link is wrong."""


class AccessExpiredError(DriveError):
    """Google no longer accepts the access the check was started with. Not about one file: the
    check stops, keeping what it has read so far."""


class AccessRefusedError(DriveError):
    """The Google access a person sent cannot be used (not theirs, run out, or not read-only Drive
    and Sheets)."""


class PermissionEndedError(AccessExpiredError):
    """The kept permission no longer works (revoked in Google, or unused for months). It is
    forgotten; the next check asks for it again."""


class TooLargeError(DriveError):
    """The file is larger than the limit."""


class ExportTooLargeError(TooLargeError):
    """Google itself refuses to turn a Doc or deck into a file when the result is over 10 MB
    (a deck full of photos). Not our limit, so it is worded differently."""


class DriveClient(Protocol):
    @property
    def account_email(self) -> str | None: ...

    async def get_file(self, file_id: str) -> DriveFileInfo: ...

    async def list_folder(self, folder_id: str) -> list[DriveFileInfo]: ...

    async def download(self, file_id: str, *, max_bytes: int) -> bytes: ...

    async def export(self, file_id: str, mime_type: str, *, max_bytes: int) -> bytes: ...

    async def read_sheet(self, file_id: str) -> tuple[str, list[Tab]]: ...

    async def read_slides(self, file_id: str) -> tuple[str, list[Slide]]: ...


def _google_reason(response: httpx.Response) -> str:
    """The reason Google gives in an error body (for example `exportSizeLimitExceeded`), or ""."""
    try:
        error = response.json().get("error") or {}
    except (ValueError, AttributeError):
        return ""
    if not isinstance(error, dict):
        return ""
    for item in error.get("errors") or []:
        if isinstance(item, dict) and item.get("reason"):
            return str(item["reason"])
    for item in error.get("details") or []:
        if isinstance(item, dict) and item.get("reason"):
            return str(item["reason"])
    return str(error.get("status") or "")


def parse_time(value: str | None) -> datetime | None:
    if not value:
        return None
    try:
        parsed = datetime.fromisoformat(value.replace("Z", "+00:00"))
    except ValueError:
        return None
    return parsed if parsed.tzinfo else parsed.replace(tzinfo=UTC)


def file_info(data: dict[str, Any]) -> DriveFileInfo:
    size = data.get("size")
    shortcut = data.get("shortcutDetails") or {}
    return DriveFileInfo(
        id=str(data["id"]),
        name=str(data.get("name") or "Untitled"),
        mime_type=str(data.get("mimeType") or ""),
        modified_time=parse_time(data.get("modifiedTime")),
        revision_id=data.get("headRevisionId"),
        md5=data.get("md5Checksum"),
        size=int(size) if size is not None else None,
        web_link=data.get("webViewLink"),
        shortcut_target_id=shortcut.get("targetId"),
    )


def sheet_tabs(data: dict[str, Any]) -> tuple[str, list[Tab]]:
    """A spreadsheet's title and its visible tabs from the Sheets API's grid data. A cell's text
    is what a person sees; its links are the cell's own hyperlink and any link inside its text."""
    title = str((data.get("properties") or {}).get("title") or "Sheet")
    tabs: list[Tab] = []
    for sheet in data.get("sheets") or []:
        properties = sheet.get("properties") or {}
        if properties.get("hidden"):
            continue
        rows: list[list[Cell]] = []
        for grid in sheet.get("data") or []:
            for row in grid.get("rowData") or []:
                cells: list[Cell] = []
                for value in row.get("values") or []:
                    links: list[str] = []
                    if value.get("hyperlink"):
                        links.append(str(value["hyperlink"]))
                    for run in value.get("textFormatRuns") or []:
                        uri = ((run.get("format") or {}).get("link") or {}).get("uri")
                        if uri and uri not in links:
                            links.append(str(uri))
                    cells.append(Cell(str(value.get("formattedValue") or ""), tuple(links)))
                rows.append(cells)
        tabs.append(Tab(str(properties.get("title") or "Sheet"), rows))
    return title, tabs


class TokenSource(Protocol):
    """Whose access a client reads with."""

    @property
    def email(self) -> str | None: ...

    async def get(self) -> str: ...


class UserAccessToken:
    """A person's own read-only access, given for one check. Kept in memory only."""

    def __init__(self, token: str, email: str) -> None:
        self._token = token
        self._email = email

    @property
    def email(self) -> str | None:
        return self._email

    async def get(self) -> str:
        return self._token


class KeptUserAccess:
    """Access made from a person's kept permission: fetched when first needed and again a minute
    before it runs out, so a long check is not cut off after an hour. Memory only."""

    def __init__(
        self,
        permission: str,
        email: str,
        client_id: str,
        client_secret: str,
        http: httpx.AsyncClient,
    ) -> None:
        self._permission = permission
        self._email = email
        self._client = {"client_id": client_id, "client_secret": client_secret}
        self._http = http
        self._token: str | None = None
        self._expires = 0.0
        self._lock = asyncio.Lock()

    @property
    def email(self) -> str | None:
        return self._email

    async def get(self) -> str:
        async with self._lock:
            if self._token and time.time() < self._expires - 60:
                return self._token
            try:
                response = await self._http.post(
                    _TOKEN_URL,
                    data={
                        **self._client,
                        "refresh_token": self._permission,
                        "grant_type": "refresh_token",
                    },
                )
            except httpx.HTTPError as exc:
                raise DriveError("Google could not be reached to start reading.") from exc
            if response.status_code != 200:
                if _oauth_error(response) == "invalid_grant":
                    raise PermissionEndedError(
                        "Your Google permission for Drive has ended. Press Check to allow it again."
                    )
                raise DriveError("Google did not accept this app's sign-in settings.")
            body = response.json()
            self._token = str(body["access_token"])
            self._expires = time.time() + int(body.get("expires_in", 3600))
            return self._token


def _oauth_error(response: httpx.Response) -> str:
    try:
        return str(response.json().get("error") or "")
    except ValueError:
        return ""


@dataclass(frozen=True)
class GivenPermission:
    """What Google gave for a one-time code: the lasting permission (None when Google gave none,
    because one was given before) and an hour's access to check it with."""

    permission: str | None
    access_token: str


async def exchange_code(
    code: str, client_id: str, client_secret: str, http: httpx.AsyncClient | None = None
) -> GivenPermission:
    """Turns the one-time code from the person's Google window into a permission. The code came
    from Google's popup, so the redirect address is Google's "postmessage"."""
    client = http or httpx.AsyncClient(timeout=_TIMEOUT)
    try:
        response = await client.post(
            _TOKEN_URL,
            data={
                "code": code,
                "client_id": client_id,
                "client_secret": client_secret,
                "redirect_uri": "postmessage",
                "grant_type": "authorization_code",
            },
        )
    except httpx.HTTPError as exc:
        raise DriveError("Google could not be reached to finish allowing access.") from exc
    finally:
        if http is None:
            await client.aclose()
    if response.status_code != 200:
        raise AccessRefusedError("Google did not finish allowing access. Press Check again.")
    body = response.json()
    permission = body.get("refresh_token")
    return GivenPermission(str(permission) if permission else None, str(body["access_token"]))


async def revoke_permission(permission: str, http: httpx.AsyncClient | None = None) -> bool:
    """Cancels a kept permission at Google. False when Google could not be reached or refused (it
    was already cancelled); the caller forgets it either way."""
    client = http or httpx.AsyncClient(timeout=_TIMEOUT)
    try:
        response = await client.post(_REVOKE_URL, data={"token": permission})
    except httpx.HTTPError:
        return False
    finally:
        if http is None:
            await client.aclose()
    return response.status_code == 200


class ServiceAccountToken:
    """An access token for a Google service account, fetched with a signed request and kept until a
    minute before it runs out. The key never leaves this object."""

    def __init__(self, info: dict[str, Any], http: httpx.AsyncClient) -> None:
        try:
            self._signer = google_crypt.RSASigner.from_service_account_info(  # type: ignore[no-untyped-call]
                info
            )
            self._email = str(info["client_email"])
        except (KeyError, ValueError) as exc:
            raise NotConfiguredError("The Google service account key is not valid.") from exc
        self._http = http
        self._token: str | None = None
        self._expires = 0.0
        self._lock = asyncio.Lock()

    @property
    def email(self) -> str | None:
        return self._email

    async def get(self) -> str:
        async with self._lock:
            if self._token and time.time() < self._expires - 60:
                return self._token
            now = int(time.time())
            assertion = google_jwt.encode(  # type: ignore[no-untyped-call]
                self._signer,
                {
                    "iss": self._email,
                    "scope": " ".join(SCOPES),
                    "aud": _TOKEN_URL,
                    "iat": now,
                    "exp": now + 3600,
                },
            )
            response = await self._http.post(
                _TOKEN_URL,
                data={
                    "grant_type": "urn:ietf:params:oauth:grant-type:jwt-bearer",
                    "assertion": assertion.decode() if isinstance(assertion, bytes) else assertion,
                },
            )
            if response.status_code != 200:
                raise DriveError("Google did not accept the service account key.")
            body = response.json()
            self._token = str(body["access_token"])
            self._expires = time.time() + int(body.get("expires_in", 3600))
            return self._token


class GoogleDriveClient:
    """The real client. `http` is passed in so tests can answer with canned responses."""

    def __init__(
        self,
        auth: TokenSource,
        http: httpx.AsyncClient | None = None,
        *,
        retry_delay: float = 1.0,
    ) -> None:
        self._http = http or httpx.AsyncClient(timeout=_TIMEOUT)
        self._auth = auth
        self._retry_delay = retry_delay

    @classmethod
    def for_service_account(
        cls, info: dict[str, Any], http: httpx.AsyncClient | None = None, **options: Any
    ) -> "GoogleDriveClient":
        http = http or httpx.AsyncClient(timeout=_TIMEOUT)
        return cls(ServiceAccountToken(info, http), http, **options)

    @classmethod
    def for_user(
        cls, token: str, email: str, http: httpx.AsyncClient | None = None, **options: Any
    ) -> "GoogleDriveClient":
        return cls(UserAccessToken(token, email), http, **options)

    @classmethod
    def for_kept_permission(
        cls,
        permission: str,
        email: str,
        client_id: str,
        client_secret: str,
        http: httpx.AsyncClient | None = None,
        **options: Any,
    ) -> "GoogleDriveClient":
        http = http or httpx.AsyncClient(timeout=_TIMEOUT)
        access = KeptUserAccess(permission, email, client_id, client_secret, http)
        return cls(access, http, **options)

    @property
    def account_email(self) -> str | None:
        return self._auth.email

    async def _request(
        self, url: str, params: dict[str, Any] | None = None, *, max_bytes: int | None = None
    ) -> httpx.Response:
        for attempt in range(3):
            headers = {"Authorization": f"Bearer {await self._auth.get()}"}
            response = await self._http.get(url, params=params, headers=headers)
            busy = response.status_code in _RETRY_STATUSES or (
                response.status_code == 403 and _google_reason(response) in _BUSY_REASONS
            )
            if busy and attempt < 2:
                await asyncio.sleep(self._retry_delay * (attempt + 1))
                continue
            break
        if response.status_code == 401:
            raise AccessExpiredError(
                "Google stopped accepting the access this check was started with (it lasts about "
                "an hour). Press Check now again to read the rest."
            )
        if response.status_code >= 400:
            raise self._refusal(response)
        if max_bytes is not None and len(response.content) > max_bytes:
            raise TooLargeError("This file is larger than the limit.")
        return response

    def _refusal(self, response: httpx.Response) -> DriveError:
        """The error for a failed request, worded for what Google said went wrong. Google answers
        403 or 404 both for a file that is not shared and for a link that is wrong, but 403 also
        carries other reasons that must not be shown as "not shared"."""
        status, reason = response.status_code, _google_reason(response)
        logger.warning("drive request failed: %s %s", status, reason or "-")
        if reason == "exportSizeLimitExceeded":
            return ExportTooLargeError(
                "Google cannot turn this file into a download because the result would be over "
                "10 MB (usually a deck with many large photos). Shrink the images in Drive, or "
                "upload a smaller copy by hand."
            )
        if reason in ("accessNotConfigured", "SERVICE_DISABLED"):
            return DriveError(
                "A Google API this needs (Drive, Sheets or Slides) is not switched on in the "
                "Google Cloud project, or was switched on a moment ago. Check them and try "
                "again in a minute."
            )
        if reason in ("insufficientPermissions", "ACCESS_TOKEN_SCOPE_INSUFFICIENT"):
            return AccessRefusedError(
                "The Google access given does not cover reading Drive, Sheets and Slides. Press "
                "Check now again and allow all three."
            )
        if status in (403, 404) and reason not in _BUSY_REASONS:
            who = self._auth.email or "the account reading it"
            return NotSharedError(
                f"Google could not open this file with {who}'s access. It is not shared with "
                "that account, or the link is wrong."
            )
        return DriveError(f"Google answered with an error ({status}).")

    async def get_file(self, file_id: str) -> DriveFileInfo:
        response = await self._request(
            f"{_DRIVE}/files/{file_id}", {"fields": _FILE_FIELDS, "supportsAllDrives": "true"}
        )
        return file_info(response.json())

    async def list_folder(self, folder_id: str) -> list[DriveFileInfo]:
        found: list[DriveFileInfo] = []
        page: str | None = None
        while True:
            params: dict[str, Any] = {
                "q": f"'{folder_id}' in parents and trashed = false",
                "fields": f"nextPageToken,files({_FILE_FIELDS})",
                "pageSize": 200,
                "supportsAllDrives": "true",
                "includeItemsFromAllDrives": "true",
            }
            if page:
                params["pageToken"] = page
            body = (await self._request(f"{_DRIVE}/files", params)).json()
            found.extend(file_info(item) for item in body.get("files") or [])
            page = body.get("nextPageToken")
            if not page:
                return found

    async def download(self, file_id: str, *, max_bytes: int) -> bytes:
        response = await self._request(
            f"{_DRIVE}/files/{file_id}",
            {"alt": "media", "supportsAllDrives": "true"},
            max_bytes=max_bytes,
        )
        return response.content

    async def export(self, file_id: str, mime_type: str, *, max_bytes: int) -> bytes:
        response = await self._request(
            f"{_DRIVE}/files/{file_id}/export", {"mimeType": mime_type}, max_bytes=max_bytes
        )
        return response.content

    async def read_sheet(self, file_id: str) -> tuple[str, list[Tab]]:
        fields = (
            "properties.title,sheets(properties(title,hidden),data(rowData(values("
            "formattedValue,hyperlink,textFormatRuns(format(link))))))"
        )
        response = await self._request(
            f"{_SHEETS}/{file_id}", {"includeGridData": "true", "fields": fields}
        )
        return sheet_tabs(response.json())

    async def read_slides(self, file_id: str) -> tuple[str, list[Slide]]:
        """A deck through the Slides API: text, tables and speaker notes, with no 10 MB limit."""
        response = await self._request(f"{_SLIDES}/{file_id}")
        return deck_slides(response.json())


def load_service_account(raw_json: str | None, path: str | None) -> dict[str, Any] | None:
    """The service account key from the setting (the JSON itself) or from a file, or None when
    neither is set. Raises `NotConfiguredError` for one that cannot be read."""
    text = (raw_json or "").strip()
    if not text and path:
        try:
            with open(path, encoding="utf-8") as handle:
                text = handle.read()
        except OSError as exc:
            raise NotConfiguredError("The Google service account key file cannot be read.") from exc
    if not text:
        return None
    try:
        info = json.loads(text)
    except json.JSONDecodeError as exc:
        raise NotConfiguredError("The Google service account key is not valid JSON.") from exc
    if not isinstance(info, dict):
        raise NotConfiguredError("The Google service account key is not valid.")
    return info


# What a Google sign-in always carries besides our three read-only scopes: who the person is.
IDENTITY_SCOPES = frozenset(
    {
        "openid",
        "email",
        "profile",
        "https://www.googleapis.com/auth/userinfo.email",
        "https://www.googleapis.com/auth/userinfo.profile",
    }
)
# Everything an access given for a Drive check may carry. Anything more (to change or delete
# files, to read mail) is refused, even though this app would never use it.
ALLOWED_SCOPES = frozenset(SCOPES) | IDENTITY_SCOPES


async def check_user_access(
    token: str, client_id: str, http: httpx.AsyncClient | None = None
) -> tuple[str, int]:
    """Whose a person's access token is and how many seconds it has left, from Google itself.
    Refuses one given to another app than ours (`client_id`), one that does not carry all three
    read-only scopes (a person can untick one on Google's consent screen), one that carries
    anything beyond reading and who the person is, and one that has run out."""
    client = http or httpx.AsyncClient(timeout=_TIMEOUT)
    try:
        response = await client.post(_TOKENINFO_URL, data={"access_token": token})
    except httpx.HTTPError as exc:
        raise DriveError("Google could not be reached to check the access.") from exc
    finally:
        if http is None:
            await client.aclose()
    if response.status_code != 200:
        raise AccessRefusedError("Google did not accept this access. Press Check now again.")
    body = response.json()
    issued_to = {str(body.get(field) or "").strip() for field in ("azp", "aud")} - {""}
    if not client_id.strip() or issued_to != {client_id.strip()}:
        raise AccessRefusedError(
            "This Google access was given to another app, not Sales Intelligence."
        )
    granted = set(str(body.get("scope") or "").split())
    if any(scope not in granted for scope in SCOPES):
        raise AccessRefusedError(
            "Read-only access to Drive, Sheets and Slides is needed. Press Check now again "
            "and allow all three."
        )
    if granted - ALLOWED_SCOPES:
        raise AccessRefusedError(
            "This Google access allows more than reading. Press Check now again and allow "
            "only reading."
        )
    email = str(body.get("email") or "").strip().lower()
    if not email:
        raise AccessRefusedError("Google did not say whose access this is.")
    try:
        seconds = int(body.get("expires_in") or 0)
    except (TypeError, ValueError):
        seconds = 0
    if seconds <= 60:
        raise AccessRefusedError("This access has run out. Press Check now again.")
    return email, seconds
