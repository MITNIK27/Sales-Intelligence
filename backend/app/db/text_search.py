"""The search boxes above long lists (Companies, Outreach drafts): a plain word match, no model.

Every word typed must appear, in any case, in at least one of the given columns. `%` and `_` in
what was typed are matched as themselves, not as wildcards. The frontend's `lib/search.ts` filters
the lists it holds whole the same way.
"""

from sqlalchemy import ColumnElement, or_
from sqlalchemy.orm import InstrumentedAttribute

# At most this many words are used (the frontend keeps to the same number).
MAX_SEARCH_WORDS = 8
_ESCAPE = "\\"


def like_pattern(word: str) -> str:
    """`%word%` for ILIKE, with the wildcard characters in the word matched literally."""
    escaped = (
        word.replace(_ESCAPE, _ESCAPE * 2).replace("%", _ESCAPE + "%").replace("_", _ESCAPE + "_")
    )
    return f"%{escaped}%"


def words_match(
    text: str | None, columns: list[InstrumentedAttribute[str | None]]
) -> list[ColumnElement[bool]]:
    """One condition per word typed: the word appears in one of `columns`. Empty text adds none."""
    words = (text or "").split()[:MAX_SEARCH_WORDS]
    return [
        or_(*(column.ilike(like_pattern(word), escape=_ESCAPE) for column in columns))
        for word in words
    ]
