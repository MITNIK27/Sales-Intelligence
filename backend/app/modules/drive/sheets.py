"""A Google Sheet as text a document reader can use, and the links found in it.

The plain CSV export of a sheet gives its first tab only and drops the links hidden behind cell
text, so the sheet is read cell by cell (see `client.py`) and rendered here to Markdown: one
section per tab, one paragraph per row, each value written with the header of its column
("Client: Acme | Industry: Banking"). That is what makes a row a passage that makes sense on its
own, and it needs no new file reader. Pure code: no network, no database."""

from dataclasses import dataclass, field

from app.modules.drive.links import urls_in_text

SEPARATOR = " | "


@dataclass(frozen=True)
class Cell:
    text: str = ""
    # The addresses behind the cell text (hyperlinks), when there are any.
    links: tuple[str, ...] = ()


@dataclass
class Tab:
    title: str
    rows: list[list[Cell]] = field(default_factory=list)


def _clean(value: str) -> str:
    return " ".join((value or "").split())


def _value(cell: Cell) -> str:
    text = _clean(cell.text)
    hidden = [link for link in cell.links if link not in text]
    if not hidden:
        return text
    shown = ", ".join(hidden)
    return f"{text} ({shown})" if text else shown


def _column_name(header: list[Cell], index: int) -> str:
    name = _clean(header[index].text) if index < len(header) else ""
    return name or f"Column {_letter(index)}"


def _letter(index: int) -> str:
    letters = ""
    number = index + 1
    while number:
        number, remainder = divmod(number - 1, 26)
        letters = chr(65 + remainder) + letters
    return letters


def _is_empty(row: list[Cell]) -> bool:
    return not any(_clean(cell.text) or cell.links for cell in row)


def render_tab(tab: Tab) -> str:
    """One tab: a heading, then one paragraph per non-empty row. The first non-empty row names the
    columns. Row numbers are the sheet's own, so a person can find the row."""
    numbered = [(number, row) for number, row in enumerate(tab.rows, start=1) if not _is_empty(row)]
    heading = f"# {_clean(tab.title) or 'Sheet'}"
    if not numbered:
        return ""
    header_number, header = numbered[0]
    body = numbered[1:]
    if not body:
        # A tab with one row is notes, not a table: write its values as they are.
        values = [_value(cell) for cell in header if _value(cell)]
        return f"{heading}\n\n" + SEPARATOR.join(values)
    paragraphs = []
    for number, row in body:
        pairs = []
        for index, cell in enumerate(row):
            value = _value(cell)
            if value:
                pairs.append(f"{_column_name(header, index)}: {value}")
        if pairs:
            paragraphs.append(f"Row {number}: " + SEPARATOR.join(pairs))
    if not paragraphs:
        return ""
    return f"{heading}\n\n" + "\n\n".join(paragraphs)


def render_markdown(tabs: list[Tab]) -> str:
    """The whole sheet, every tab that has something in it. Empty when nothing does."""
    sections = [section for section in (render_tab(tab) for tab in tabs) if section]
    return "\n\n".join(sections)


def links_in(tabs: list[Tab]) -> list[str]:
    """Every address in the sheet, once each and in reading order: hyperlinks behind cell text, and
    addresses typed out in a cell."""
    found: list[str] = []
    for tab in tabs:
        for row in tab.rows:
            for cell in row:
                candidates = [*cell.links, *urls_in_text(cell.text)]
                for url in candidates:
                    if url not in found:
                        found.append(url)
    return found
