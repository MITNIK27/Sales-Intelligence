"""A Google Slides deck as text a document reader can use, read through the Slides API.

Google refuses to export a deck as a file when the result is over 10 MB (a deck with many large
photos), whatever the format. The Slides API has no such limit because it returns the text, not the
pictures. So when the export is refused, the deck is read here and rendered to Markdown, one
section per slide headed "Slide 3" (the same locator a PowerPoint file gets, so proof can say which
slide), with the slide's title, its text in reading order, tables, and the speaker notes. Pictures
are not read, and the screen says so. Pure code: no network, no database."""

from dataclasses import dataclass, field
from typing import Any

_TITLES = ("TITLE", "CENTERED_TITLE")
_SEPARATOR = " | "


@dataclass
class Slide:
    number: int
    title: str | None = None
    blocks: list[str] = field(default_factory=list)
    notes: str = ""


def _clean_lines(text: str) -> str:
    lines = [" ".join(line.split()) for line in text.replace("\x0b", "\n").splitlines()]
    return "\n".join(line for line in lines if line)


def _text_of(text_body: dict[str, Any] | None) -> str:
    """The words in a text box. Slide numbers and other automatic text are left out."""
    elements = (text_body or {}).get("textElements") or []
    pieces = [
        str((element.get("textRun") or {}).get("content") or "")
        for element in elements
        if element.get("textRun")
    ]
    return _clean_lines("".join(pieces))


def _position(element: dict[str, Any]) -> tuple[float, float]:
    transform = element.get("transform") or {}
    return float(transform.get("translateY") or 0), float(transform.get("translateX") or 0)


def _in_reading_order(elements: list[dict[str, Any]]) -> list[dict[str, Any]]:
    """Top to bottom, then left to right. Boxes at nearly the same height count as one row."""
    return sorted(elements, key=lambda e: (round(_position(e)[0] / 300_000), _position(e)[1]))


def _table_text(table: dict[str, Any]) -> str:
    rows: list[str] = []
    for row in table.get("tableRows") or []:
        cells = [
            _text_of(cell.get("text")).replace("\n", " ") for cell in row.get("tableCells") or []
        ]
        if any(cells):
            rows.append(_SEPARATOR.join(cells))
    return "\n".join(rows)


def _walk(elements: list[dict[str, Any]], title: list[str], blocks: list[str]) -> None:
    for element in _in_reading_order(elements):
        group = element.get("elementGroup")
        if group:
            _walk(group.get("children") or [], title, blocks)
            continue
        table = element.get("table")
        if table:
            text = _table_text(table)
            if text:
                blocks.append(text)
            continue
        shape = element.get("shape") or {}
        text = _text_of(shape.get("text"))
        if not text:
            continue
        if (shape.get("placeholder") or {}).get("type") in _TITLES and not title:
            title.append(" ".join(text.split()))
        else:
            blocks.append(text)


def _notes(slide: dict[str, Any]) -> str:
    page = (slide.get("slideProperties") or {}).get("notesPage") or {}
    speaker = (page.get("notesProperties") or {}).get("speakerNotesObjectId")
    if not speaker:
        return ""
    parts: list[str] = []
    for element in page.get("pageElements") or []:
        if element.get("objectId") == speaker:
            text = _text_of((element.get("shape") or {}).get("text"))
            if text:
                parts.append(text)
    return "\n".join(parts)


def deck_slides(data: dict[str, Any]) -> tuple[str, list[Slide]]:
    """The deck's title and its slides from the Slides API's answer. Slides with nothing in them
    (a photo only) are kept as numbered empty slides, so numbers still match the deck."""
    title = str(data.get("title") or "Presentation")
    slides: list[Slide] = []
    for number, raw in enumerate(data.get("slides") or [], start=1):
        slide_title: list[str] = []
        blocks: list[str] = []
        _walk(raw.get("pageElements") or [], slide_title, blocks)
        slides.append(Slide(number, slide_title[0] if slide_title else None, blocks, _notes(raw)))
    return title, slides


def render_markdown(slides: list[Slide]) -> str:
    """One section per slide that has any words; "" when the deck has none."""
    sections: list[str] = []
    for slide in slides:
        if not (slide.title or slide.blocks or slide.notes):
            continue
        parts = [f"# Slide {slide.number}"]
        if slide.title:
            parts.append(f"## {slide.title}")
        parts.extend(slide.blocks)
        if slide.notes:
            parts.append(f"Speaker notes: {slide.notes}")
        sections.append("\n\n".join(parts))
    return "\n\n".join(sections)
