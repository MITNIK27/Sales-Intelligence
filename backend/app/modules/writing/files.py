"""Reading an example email a person uploads instead of pasting: plain text, a saved email (.eml) or
a Word file. Only the text is kept, and only to fill the box on the page; nothing is stored until
the person saves their style."""

import html
import re
from email import policy
from email.parser import BytesParser

from app.modules.documents.parsers.docx import read_docx
from app.modules.documents.reading import DocumentReadError, ReaderConfig

MAX_FILE_BYTES = 1_000_000
ACCEPTED = (".txt", ".eml", ".docx")


class StyleFileError(Exception):
    """A file that cannot be read, with a message for the person who uploaded it."""


def _from_html(markup: str) -> str:
    markup = re.sub(r"(?is)<(script|style).*?</\1>", " ", markup)
    markup = re.sub(r"(?i)<br\s*/?>|</p>|</div>", "\n", markup)
    return html.unescape(re.sub(r"<[^>]+>", " ", markup))


def _from_eml(data: bytes) -> str:
    message = BytesParser(policy=policy.default).parsebytes(data)
    body = message.get_body(preferencelist=("plain", "html"))
    if body is None:
        raise StyleFileError("This saved email has no text in it.")
    content = body.get_content()
    text = _from_html(content) if body.get_content_type() == "text/html" else content
    subject = message.get("subject")
    return f"Subject: {subject}\n\n{text}" if subject else text


def _tidy(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.replace("\r\n", "\n").split("\n")]
    return re.sub(r"\n{3,}", "\n\n", "\n".join(lines)).strip()


def read_style_file(filename: str, data: bytes) -> str:
    name = filename.lower()
    if len(data) > MAX_FILE_BYTES:
        raise StyleFileError("The file is larger than 1 MB. Paste the email instead.")
    try:
        if name.endswith(".txt"):
            text = data.decode("utf-8", errors="replace")
        elif name.endswith(".eml"):
            text = _from_eml(data)
        elif name.endswith(".docx"):
            parsed = read_docx(data, ReaderConfig(max_pages=20))
            text = "\n\n".join(unit.text for unit in parsed.units)
        else:
            raise StyleFileError("Upload a .txt, .eml or .docx file, or paste the email.")
    except DocumentReadError as exc:
        raise StyleFileError(str(exc)) from exc
    except (UnicodeError, ValueError, LookupError) as exc:
        raise StyleFileError(f"This file could not be read: {exc}") from exc
    text = _tidy(text)
    if not text:
        raise StyleFileError("The file has no text in it.")
    return text
