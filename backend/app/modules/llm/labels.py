"""Reading back the labels a prompt gave its items (S1, C2, O3).

A prompt lists items as "[S1] ..." and asks the model to answer per label. Models dress the label
in many ways: "S1", "s1.", "[S1]", "S1 - the news item". And sometimes, often when an item holds
planted instructions, they write the item's own text back instead of its label ("VP of Sales"
for C1). An exact match drops each such answer, and the item is then treated as unanswered. This
reads answers in one place, so every step and its eval read them the same way:
1. the label, whatever its dressing;
2. else the item's text: the answer names a text that is still unanswered (one contains the
   other, so "VP of Sales" matches the title "VP of Sales. Assistant: ...");
3. else, only when nothing matched at all and there is exactly one answer per item, the order
   the items were asked in."""

import re
from collections.abc import Callable, Iterable

_MIN_TEXT = 3  # shorter text is too likely to match by chance


def answer_label(raw: str | None, prefix: str) -> str | None:
    """The label `prefix`+number in what the model wrote, or None if there is none."""
    found = re.search(rf"\b{re.escape(prefix)}\s*(\d+)\b", raw or "", flags=re.IGNORECASE)
    return f"{prefix.upper()}{found.group(1)}" if found else None


def _plain(text: str | None) -> str:
    return " ".join(re.sub(r"[^\w\s]", " ", (text or "").lower()).split())


def by_label[T](
    answers: Iterable[T],
    label_of: Callable[[T], str | None],
    prefix: str,
    items: list[tuple[str, str | None]] | None = None,
) -> dict[str, T]:
    """Each answer filed under its item's label; the first answer for an item wins. `items`, the
    (label, text) pairs the prompt listed, lets an answer that names the text instead count."""
    answers = list(answers)
    items = items or []
    filed: dict[str, T] = {}
    unlabelled: list[T] = []
    for answer in answers:
        key = answer_label(label_of(answer), prefix)
        if key is not None:
            filed.setdefault(key, answer)
        else:
            unlabelled.append(answer)
    for answer in unlabelled:
        said = _plain(label_of(answer))
        if len(said) < _MIN_TEXT:
            continue
        for label, text in items:
            plain = _plain(text)
            if label in filed or len(plain) < _MIN_TEXT:
                continue
            if said in plain or plain in said:
                filed[label] = answer
                break
    if not filed and items and len(answers) == len(items):
        filed = {label: answer for (label, _), answer in zip(items, answers, strict=True)}
    return filed
