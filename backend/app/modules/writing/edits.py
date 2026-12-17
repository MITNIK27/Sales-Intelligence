"""How much a person changed the AI's email before sending it (Phase 1, 4/4). Code only, no model.

The measures are deliberately simple, so a person can trust them: the share of words changed
(0 = sent as written, 1 = rewritten completely) and how many lines were added and removed. Blank
lines and spacing do not count, so re-wrapping a paragraph is not an edit."""

from dataclasses import dataclass
from difflib import SequenceMatcher


@dataclass(frozen=True)
class EditMeasures:
    share: float
    lines_added: int
    lines_removed: int


def _lines(text: str) -> list[str]:
    return [" ".join(line.split()) for line in text.splitlines() if line.strip()]


def edit_measures(generated: str, sent: str) -> EditMeasures:
    """The share of words changed is one minus how much of the two texts matches, word by word
    (difflib's ratio: twice the matched words over the words in both)."""
    before, after = generated.split(), sent.split()
    if not before and not after:
        share = 0.0
    else:
        share = 1 - SequenceMatcher(None, before, after, autojunk=False).ratio()
    old_lines, new_lines = _lines(generated), _lines(sent)
    added = removed = 0
    matcher = SequenceMatcher(None, old_lines, new_lines, autojunk=False)
    for tag, i1, i2, j1, j2 in matcher.get_opcodes():
        if tag in ("replace", "delete"):
            removed += i2 - i1
        if tag in ("replace", "insert"):
            added += j2 - j1
    return EditMeasures(round(share, 3), added, removed)
