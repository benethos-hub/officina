"""New tables and new rows that look like those of the document."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Sequence
from typing import Final

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from word.looks import (
    CELL_LOOK,
    OWN_LOOK,
    ROW_LOOK,
    TABLE_LOOK,
    Look,
    copied,
    drop,
    look_of,
    put_in,
    setting,
)
from word.reader import CELL, PARAGRAPH, ROW, Cell, Table, inside
from word.texts import FORMAT, Element, put

# Gives a paragraph a look, but for the settings whose names it is told.
Dress = Callable[[Element, Look, Sequence[str]], Element]

# How the text of a cell lies, which the text in Markdown can say.
_SIDE: Final = ("w:jc",)
# What holds the row of a table together with those above and below it.
_SPANS: Final = ("gridSpan", "gridBefore", "gridAfter", "wBefore", "wAfter")


def plain_row(table: Table | None, near: int | None = None) -> int | None:
    """Return the number of a row below the head without a joined cell, or ``None``.

    With ``near`` it is the last one up to this row, or else the first one behind it.
    """
    if table is None or table.columns < 2:
        return None
    plain = [
        number
        for number, row in enumerate(table.rows, 1)
        if number > 1
        and len(cells := _cells(table, number)) == table.columns
        and all(cell.row == number and cell.texts for cell in cells)
        and row.find(f"{ROW_LOOK}/{qn('w:tblHeader')}") is None
    ]
    if near is not None:
        plain = [one for one in plain if one <= near][-1:] or plain
    return plain[0] if plain else None


def row_size(table: Table, after: int) -> int:
    """Return how many cells a new row behind a row has."""
    return len(_cells(table, plain_row(table, after) or after))


def joined_across(table: Table, after: int) -> set[int]:
    """Return the columns whose cell reaches from a row into the next one."""
    if after >= len(table.rows):
        return set()
    above, below = table.places[after - 1], table.places[after]
    pairs = enumerate(zip(above, below, strict=False), 1)
    return {at for at, (one, other) in pairs if one is not None and one is other}


def rows_like(
    table: Table, after: int, rows: Iterable[Sequence[str]], dress: Dress
) -> list[Element]:
    """Return new rows with these texts for the place behind a row of a table."""
    like = plain_row(table, after) or after
    goes_on = joined_across(table, after)
    made = []
    for texts in rows:
        row = _row(table, like, *_SPANS)
        for cell, text in zip(_cells(table, like), texts, strict=True):
            new = _cell(cell, [_paragraph(text)], dress, *_SPANS)
            if cell.column in goes_on:
                put_in(new.find(CELL_LOOK), setting("w:vMerge", "continue"))
            row.append(new)
        made.append(row)
    return made


def table_like(made: Element, like: Table, width: int, dress: Dress) -> Element:
    """Return a table with the rows of ``made`` that looks like another one.

    One with more columns becomes wider, but not wider than the text.
    """
    there, count = _width(like.element), max(len(_columns(like.element)), 1)
    own = [int(one.get(qn("w:w")) or "0") for one in _columns(made)]
    total = min(there * max(len(own), count) // count, max(there, width)) or sum(own)
    widths = [one * total // sum(own) for one in own]
    new, columns = OxmlElement("w:tbl"), OxmlElement("w:tblGrid")
    about = copied(like.element.find(TABLE_LOOK))
    size = None if about is None else about.find(qn("w:tblW"))
    if size is not None and size.get(qn("w:type")) == "dxa":
        size.set(qn("w:w"), str(total))
    new.append(OxmlElement("w:tblPr") if about is None else about)
    columns.extend(setting("w:gridCol", w=str(one)) for one in widths)
    new.append(columns)
    for at, row in enumerate(made.iterchildren(ROW)):
        number = (plain_row(like) or 1) if at else 1
        if number == 1:
            # The table that is there says how the letters of a head look.
            for letters in row.iter(FORMAT):
                drop(letters, "b")
        new_row, known = _row(like, number), _cells(like, number)
        if (own_look := new_row.find(OWN_LOOK)) is not None:
            # The new table has a width of its own.
            drop(own_look, "tblW")
        for place, cell in enumerate(inside(row, CELL)):
            paragraphs = list(cell.iterchildren(PARAGRAPH))
            alike = known[_alike(place, len(own), len(known))]
            new_cell = _cell(alike, paragraphs, dress)
            size = setting("w:tcW", w=str(widths[place]), type="dxa")
            put_in(new_cell.find(CELL_LOOK), size)
            new_row.append(new_cell)
        new.append(new_row)
    return new


def _row(table: Table, like: int, *keeps: str) -> Element:
    """Return a row without cells that looks like one of a table."""
    new, row = OxmlElement("w:tr"), table.rows[like - 1]
    if (own := copied(row.find(OWN_LOOK))) is not None:
        new.append(own)
    about = copied(row.find(ROW_LOOK), *keeps)
    if about is not None:
        for height in about.iterchildren(qn("w:trHeight")):
            # A longer text would be cut off.
            height.attrib.pop(qn("w:hRule"), None)
        new.append(about)
    return new


def _cell(
    like: Cell, paragraphs: Iterable[Element], dress: Dress, *keeps: str
) -> Element:
    new = OxmlElement("w:tc")
    about = copied(like.element.find(CELL_LOOK), *keeps)
    new.append(OxmlElement("w:tcPr") if about is None else about)
    look = look_of(like.texts[0]) if like.texts else Look()
    new.extend(dress(one, look, _SIDE) for one in paragraphs)
    return new


def _paragraph(text: str) -> Element:
    paragraph, run, words = (OxmlElement(name) for name in ("w:p", "w:r", "w:t"))
    if text:
        paragraph.append(run)
        run.append(words)
        put(words, 0, 0, text)
    return paragraph


def _cells(table: Table, row: int) -> list[Cell]:
    """Return the cells of a row, each one once."""
    return list(dict.fromkeys(one for one in table.places[row - 1] if one))


def _alike(at: int, count: int, known: int) -> int:
    """Return the cell of a row that another cell takes after, by its place there."""
    return known - 1 if at == count - 1 else min(at, max(known - 2, 0))


def _columns(table: Element) -> list[Element]:
    return list(table.iterfind(f"{qn('w:tblGrid')}/{qn('w:gridCol')}"))


def _width(table: Element) -> int:
    return sum(int(one.get(qn("w:w")) or "0") for one in _columns(table))
