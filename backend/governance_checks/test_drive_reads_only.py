"""G1 and the read-only promise for Google Drive links (Phase 11, ADR 0021).

Text read from Drive may reach a model only through the documents pipeline, whose model calls are
Gemini only (checked in `test_documents_reach_gemini_only.py`). So the Drive module itself must
never call a model, and it must hand what it reads to `create_document` / `add_version`. And the
access it reads with (a person's, given from the browser, or the server's own account) must be
read-only, and it must never send a request that changes Drive.
No key, no network."""

import re
from pathlib import Path

from app.modules.drive import client

DRIVE = Path(__file__).resolve().parent.parent / "app" / "modules" / "drive"

# Anything that reaches a model: our LLM layer, the vendor SDKs and clients.
_MODEL_IMPORTS = re.compile(
    r"^\s*(from|import)\s+(app\.modules\.(llm|ai_recommendation)|google\.genai|groq|openai)",
    re.MULTILINE,
)


def _sources() -> dict[str, str]:
    return {path.name: path.read_text(encoding="utf-8") for path in DRIVE.glob("*.py")}


def test_the_drive_module_never_calls_a_model() -> None:
    offenders = sorted(name for name, text in _sources().items() if _MODEL_IMPORTS.search(text))
    assert not offenders, (
        f"{offenders} import a model client. Drive text must reach a model only through the "
        "documents pipeline (docs/ai-governance.md, G1)."
    )


def test_what_drive_reads_goes_into_the_documents_pipeline() -> None:
    sync = _sources()["sync.py"]
    assert "create_document(" in sync and "add_version(" in sync


def test_the_account_asks_for_read_only_scopes_only() -> None:
    assert client.SCOPES
    assert all(scope.endswith(".readonly") for scope in client.SCOPES), client.SCOPES


def test_the_browser_asks_people_for_read_only_scopes_only() -> None:
    """With DRIVE_ACCESS=user a manager gives their own Google access from the browser: it must ask
    for exactly the read-only scopes the server uses, never more."""
    browser = DRIVE.parents[2].parent / "frontend" / "src" / "auth" / "googleDrive.ts"
    text = browser.read_text("utf-8")
    asked = set(re.findall(r"https://www\.googleapis\.com/auth/[\w.]+", text))
    assert asked == set(client.SCOPES), asked


def test_the_server_accepts_access_that_only_reads() -> None:
    """A person's access is refused when it carries anything beyond the read-only scopes and who
    the person is (G3): the allowed set is exactly that, and identity grants no file access."""
    assert client.ALLOWED_SCOPES == frozenset(client.SCOPES) | client.IDENTITY_SCOPES
    for scope in client.IDENTITY_SCOPES:
        assert scope in ("openid", "email", "profile") or scope.startswith(
            "https://www.googleapis.com/auth/userinfo."
        ), scope
    text = _sources()["client.py"]
    assert "granted - ALLOWED_SCOPES" in text, "check_user_access must refuse extra scopes"


def test_the_client_never_sends_a_request_that_changes_drive() -> None:
    text = _sources()["client.py"]
    writes = re.findall(r"\.(put|patch|delete)\(", text)
    posts = re.findall(r"\.post\(\s*([A-Z_]+)", text)
    assert not writes, writes
    # The only POSTs go to Google's sign-in endpoints, never to Drive, Sheets or Slides: getting
    # access (the service account, a person's one-time code, renewing a kept permission), checking
    # whose it is, and cancelling a kept permission.
    assert set(posts) == {"_TOKENINFO_URL", "_TOKEN_URL", "_REVOKE_URL"}, posts


def test_a_kept_permission_is_encrypted_and_never_shown_or_logged() -> None:
    """A person's lasting Google permission (DRIVE_ACCESS=user) is stored only encrypted, and no
    log line, API answer or job payload carries it."""
    text = _sources()["connection.py"]
    assert "permission=encrypted" in text and ".encrypt(" in text
    assert not re.search(r"logger\.\w+\([^)]*permission\b(?!\s+for)", text), (
        "connection.py must never log the permission"
    )
    schemas = _sources()["schemas.py"]
    assert "permission" not in re.sub(r'"""[\s\S]*?"""|#.*', "", schemas), (
        "no API answer may carry the permission"
    )
    service = _sources()["service.py"]
    assert 'payload["reader_user_id"]' in service and "permission" not in re.sub(
        r'"""[\s\S]*?"""|#.*', "", service.split("def start_sync")[1].split("\ndef ")[0]
    ), "the job payload holds who checks, never the permission"
