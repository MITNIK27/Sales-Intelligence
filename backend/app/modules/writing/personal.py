"""Finding personal details in emails a person pastes as examples of how they write.

Example emails are real emails, so they carry the recipient's name, the writer's own name, email
addresses and phone numbers. They are sent to Gemini (cleared for personal data, G1), but a style
needs none of that, so the person is shown what was found and can replace it with placeholders
before saving. This is a plain-text check in code: it finds the usual places (addresses, numbers,
the name after a greeting, the name under a sign-off) and can miss a name written elsewhere, which
is why the person sees the text and decides."""

import re
from dataclasses import dataclass

EMAIL = re.compile(r"\b[\w.+-]+@[\w-]+(?:\.[\w-]+)+\b")
# Seven or more digits, allowing spaces, dots, dashes, brackets and a leading +.
PHONE = re.compile(r"(?<![\w])\+?\(?\d[\d\s().-]{5,}\d(?![\w])")
# Up to three capitalised words on one line.
_NAME = r"[A-Z][a-zA-Z'’-]+(?:[ \t]+[A-Z][a-zA-Z'’-]+){0,2}"
_DATE = re.compile(r"^\d{4}-\d{2}-\d{2}$|^\d{1,2}[./-]\d{1,2}[./-]\d{2,4}$")
# Only the greeting word ignores case; a name must start with a capital letter.
GREETING = re.compile(
    rf"^(\s*(?i:hi|hello|hey|dear|good morning|good afternoon)\s+)({_NAME})", re.M
)
SIGN_OFFS = (
    "best",
    "best regards",
    "kind regards",
    "regards",
    "warm regards",
    "thanks",
    "thank you",
    "many thanks",
    "cheers",
    "sincerely",
    "yours sincerely",
)
SIGN_OFF = re.compile(
    rf"^\s*(?i:{'|'.join(re.escape(s) for s in SIGN_OFFS)})\s*,?[ \t]*\n+[ \t]*({_NAME})[ \t]*$",
    re.M,
)

NAME_PLACEHOLDER = "[name]"
EMAIL_PLACEHOLDER = "[email]"
PHONE_PLACEHOLDER = "[phone]"


@dataclass(frozen=True)
class Found:
    kind: str  # name | email | phone
    text: str


def _is_phone(candidate: str) -> bool:
    """Seven or more digits that are not a date."""
    return sum(ch.isdigit() for ch in candidate) >= 7 and not _DATE.match(candidate.strip())


def find_personal_details(text: str) -> list[Found]:
    """Each distinct name, email address and phone number found, in the order first seen."""
    found: list[Found] = []
    seen: set[tuple[str, str]] = set()

    def add(kind: str, value: str) -> None:
        value = value.strip()
        if value and (kind, value) not in seen:
            seen.add((kind, value))
            found.append(Found(kind, value))

    for match in EMAIL.finditer(text):
        add("email", match.group(0))
    for match in PHONE.finditer(text):
        if _is_phone(match.group(0)):
            add("phone", match.group(0))
    for match in GREETING.finditer(text):
        add("name", match.group(2))
    for match in SIGN_OFF.finditer(text):
        add("name", match.group(1))
    return found


def replace_personal_details(text: str) -> str:
    """The same text with every detail `find_personal_details` finds replaced by a placeholder."""
    text = EMAIL.sub(EMAIL_PLACEHOLDER, text)
    text = PHONE.sub(lambda m: PHONE_PLACEHOLDER if _is_phone(m.group(0)) else m.group(0), text)
    text = GREETING.sub(lambda m: m.group(1) + NAME_PLACEHOLDER, text)

    def sign_off(match: re.Match[str]) -> str:
        whole = match.group(0)
        start = match.start(1) - match.start(0)
        return whole[:start] + NAME_PLACEHOLDER + whole[start + len(match.group(1)) :]

    return SIGN_OFF.sub(sign_off, text)
