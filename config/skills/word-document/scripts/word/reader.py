"""Read the texts of a Word document: its paragraphs, its tables and its text boxes."""

from __future__ import annotations

from collections.abc import Iterator, Sequence
from dataclasses import dataclass, field
from typing import Final

from docx.oxml.ns import nsmap, qn

from word.texts import FIELD_SIGN, RUN, TEXT, CannotChangeError, Element, Marks, Text

PARAGRAPH: Final = qn("w:p")
TABLE: Final = qn("w:tbl")
ROW: Final = qn("w:tr")
CELL: Final = qn("w:tc")
BOX: Final = qn("w:txbxContent")
_COMPATIBLE: Final = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
# Word writes a newer form and an older one of the same thing.
EITHER: Final = f"{_COMPATIBLE}AlternateContent"
FALLBACK: Final = f"{_COMPATIBLE}Fallback"

# What Word puts around other parts. The first two hold a change that nobody accepted.
_TRACKED: Final = set(map(qn, ("w:ins", "w:moveTo")))
_GONE: Final = set(map(qn, ("w:del", "w:moveFrom")))
_CONTROL: Final = qn("w:sdt")
_SIMPLE_FIELD: Final = qn("w:fldSimple")
_AROUND: Final = {
    *_TRACKED,
    *(_CONTROL, _SIMPLE_FIELD, EITHER, f"{_COMPATIBLE}Choice"),
    *map(qn, ("w:sdtContent", "w:hyperlink", "w:customXml", "w:smartTag")),
    # A writing direction of its own, and signs that say how a word is spoken.
    *map(qn, ("w:dir", "w:bdo", "w:ruby", "w:rubyBase")),
}
_SIGNS: Final = {
    **dict.fromkeys(map(qn, ("w:tab", "w:ptab")), "\t"),
    **dict.fromkeys(map(qn, ("w:br", "w:cr")), "\n"),
    qn("w:noBreakHyphen"): "-",
}
_NOTES: Final = {
    qn(f"w:{kind}Reference"): kind for kind in ("footnote", "endnote", "comment")
}
_FORMULAS: Final = set(map(qn, ("m:oMath", "m:oMathPara")))
_DRAWINGS: Final = set(map(qn, ("w:drawing", "w:pict", "w:object")))
# What a drawing can be. Without one of these it is made of lines and shapes.
_KINDS: Final = {
    qn("pic:pic"): "Picture",
    "{urn:schemas-microsoft-com:vml}imagedata": "Picture",
    qn("c:chart"): "Chart",
}
# A sign of a font of signs, such as an arrow.
_SYMBOL: Final = qn("w:sym")
_INSTRUCTION: Final = qn("w:instrText")
PAGE_BREAK: Final = "[page break]"
# The fields whose text a person writes.
_BY_HAND: Final = {"HYPERLINK", "FORMTEXT"}
IN_CHANGE: Final = "in a change that nobody has accepted yet"
IN_FIELD: Final = "in a field that Word fills by itself"
IN_PROPERTY: Final = "in a field that shows a property of the file"
IN_COMMENT: Final = "in a comment, which belongs to the person who wrote it"


@dataclass
class Field:
    """A text that Word makes, such as a number of a page or a table of contents."""

    # The blocks in which it begins and ends.
    begins: int
    ends: int = 0
    instruction: str = ""
    # Its result has begun.
    shows: bool = False
    # The fields that it lies in, the outermost first.
    inside: tuple[Field, ...] = ()

    @property
    def name(self) -> str:
        words = self.instruction.split()
        return (
            "=" if self.instruction.strip()[:1] == "=" else "".join(words[:1]).upper()
        )

    @property
    def closed(self) -> str:
        return "" if self.name in _BY_HAND else IN_FIELD


@dataclass(eq=False)
class Cell:
    """A cell of a table, and the row and the column in which it begins."""

    element: Element
    row: int
    column: int
    # Its own paragraphs, without those of a table inside of it.
    texts: list[Text] = field(default_factory=list)
    tables: list[Table] = field(default_factory=list)


class Table:
    """A table as a reader sees it. Cells that are joined are one cell."""

    def __init__(self, element: Element) -> None:
        self.element = element
        self.rows: list[Element] = []
        # The cell at each place, row by row.
        self.places: list[list[Cell | None]] = []
        # The paragraphs of all cells, also those of a table inside of one.
        self.texts: list[Text] = []

    @property
    def columns(self) -> int:
        return max(map(len, self.places), default=0)

    def cell(self, row: int, column: int) -> Cell:
        """Return the cell that begins at a place, or say why there is none."""
        if not 1 <= row <= len(self.rows) or not 1 <= column <= self.columns:
            raise CannotChangeError(
                f"The table has {len(self.rows)} rows and {self.columns} columns. There"
                f" is no row {row} with a column {column}."
            )
        places = self.places[row - 1]
        cell = places[column - 1] if column <= len(places) else None
        if cell is None:
            raise CannotChangeError(f"Row {row} has no cell in column {column}.")
        if (cell.row, cell.column) != (row, column):
            raise CannotChangeError(
                f"Row {row}, column {column} belongs to a joined cell. It begins in row"
                f" {cell.row}, column {cell.column}. Name that place."
            )
        return cell


class Reader:
    """Reads the paragraphs of one part of the file in their order."""

    def __init__(self, marks: Marks, counted: dict[str, dict[str, int]]) -> None:
        self._marks = marks
        # The number of each note, by its kind and its id.
        self._counted = counted
        # The block that is read.
        self.block = 0
        self._open: list[Field] = []
        self.fields: list[Field] = []
        # The drawings with a text, each with the place where it stands.
        self.boxes: list[tuple[str, Element]] = []

    def text(self, paragraph: Element, where: str, closed: str = "") -> Text:
        text = Text(paragraph, where)
        self._read(paragraph, paragraph, closed, text)
        return text

    def texts(self, parent: Element, where: str, closed: str = "") -> list[Text]:
        """Return the paragraphs in a part of the file, also those of its tables."""
        texts: list[Text] = []
        for element, why in blocks_in(parent, closed):
            if element.tag == TABLE:
                texts += self.table(element, where, why).texts
            else:
                texts.append(self.text(element, where, why))
        return texts

    def table(self, element: Element, where: str, closed: str = "") -> Table:
        table = Table(element)
        for row in inside(element, ROW):
            before = int(value([row], "w:trPr/w:gridBefore") or "0")
            places: list[Cell | None] = [None] * before
            for cell in inside(row, CELL):
                wide = int(value([cell], "w:tcPr/w:gridSpan") or "1")
                places += [self._cell(table, cell, len(places), where, closed)] * wide
            table.rows.append(row)
            table.places.append(places)
        return table

    def _cell(
        self, table: Table, element: Element, column: int, where: str, closed: str
    ) -> Cell | None:
        """Read one more cell, or return the one above that it is joined with."""
        joined = element.find("w:tcPr/w:vMerge", nsmap)
        if joined is not None and joined.get(qn("w:val")) != "restart" and table.places:
            above = table.places[-1]
            return above[column] if column < len(above) else None
        cell = Cell(element, len(table.rows) + 1, column + 1)
        if " row " not in where:
            # What lies in a table inside of a cell is named by that cell.
            where += f" row {cell.row} column {cell.column}"
        for one, why in blocks_in(element, closed):
            if one.tag == TABLE:
                cell.tables.append(self.table(one, where, why))
                table.texts += cell.tables[-1].texts
            else:
                cell.texts.append(self.text(one, where, why))
                table.texts.append(cell.texts[-1])
        return cell

    def _read(self, parent: Element, run: Element, closed: str, text: Text) -> None:
        for child in parent:
            if child.tag == RUN:
                self._read(child, child, closed, text)
            elif child.tag in _AROUND:
                self._read(child, run, closed or self._why_closed(child), text)
            elif child.tag in _GONE:
                text.deleted += "".join(child.itertext(TEXT, qn("w:delText")))
            elif child.tag in (FIELD_SIGN, _INSTRUCTION):
                self._field(child, run, text)
            elif all(one.shows for one in self._open):
                by_word = next((one.closed for one in self._open if one.closed), "")
                text.add(self._words(child, text), child, run, closed or by_word)

    def _why_closed(self, element: Element) -> str:
        if element.tag in _TRACKED:
            return IN_CHANGE
        if element.tag == _SIMPLE_FIELD:
            field = Field(
                self.block,
                self.block,
                element.get(qn("w:instr"), ""),
                inside=tuple(self._open),
            )
            self.fields.append(field)
            return field.closed
        return IN_PROPERTY if _shows_property(element) else ""

    def _field(self, element: Element, run: Element, text: Text) -> None:
        """Take note of where a field begins and ends. Fields can lie in fields."""
        kind = element.get(qn("w:fldCharType"))
        if element.tag == _INSTRUCTION:
            if self._open and not self._open[-1].shows:
                self._open[-1].instruction += element.text or ""
        elif kind == "begin":
            if not self._open:
                text.add("", element, run, "")
            self._open.append(Field(self.block, inside=tuple(self._open)))
            self.fields.append(self._open[-1])
        elif self._open and kind == "separate":
            self._open[-1].shows = True
        elif self._open and kind == "end":
            self._open.pop().ends = self.block
            if not self._open:
                text.add("", element, run, "")

    def _words(self, element: Element, text: Text) -> str:
        """Return the text of an element, or a sign for a thing that is no text."""
        if element.tag == TEXT:
            return element.text or ""
        if element.get(qn("w:type")) in ("page", "column"):
            return self._marks.add(PAGE_BREAK)
        if kind := _NOTES.get(element.tag):
            known = self._counted.setdefault(kind, {})
            number = known.setdefault(element.get(qn("w:id")), len(known) + 1)
            return self._marks.add(f"[{kind} {number}]")
        if element.tag in _FORMULAS:
            signs = "".join(element.itertext(qn("m:t")))
            return self._marks.add(f"[Formula: {signs}]")
        if element.tag in _DRAWINGS:
            return self._marks.add(self._drawing(element, text.where))
        if element.tag == _SYMBOL:
            return self._marks.add("[symbol]")
        return _SIGNS.get(element.tag, "")

    def _drawing(self, element: Element, where: str) -> str:
        if next(element.iter(BOX), None) is not None:
            boxes = self._counted.setdefault("box", {})
            name = f"box {len(boxes) + 1}"
            boxes[name] = len(boxes) + 1
            self.boxes.append((name, element))
            return f"[{name}]"
        kind = next((_KINDS[one.tag] for one in element.iter(*_KINDS)), "Drawing")
        about = next(element.iter(qn("wp:docPr")), None)
        words = "" if about is None else about.get("descr") or about.get("title") or ""
        return f"[{kind}: {' '.join(words.split())}]" if words else f"[{kind}]"


def blocks_in(parent: Element, closed: str = "") -> Iterator[tuple[Element, str]]:
    """Return the paragraphs and the tables, also inside of what Word puts around them.

    Behind each one stands why its text cannot be changed, if so.
    """
    for child in parent:
        if child.tag in (PARAGRAPH, TABLE):
            yield child, closed
        elif child.tag in _AROUND:
            why = IN_PROPERTY if _shows_property(child) else ""
            yield from blocks_in(child, closed or why)


def inside(parent: Element, tag: str) -> Iterator[Element]:
    """Return the rows of a table or the cells of a row."""
    for child in parent:
        if child.tag == tag:
            yield child
        elif child.tag in _AROUND:
            yield from inside(child, tag)


def _shows_property(element: Element) -> bool:
    """Say whether an element is a control that Word fills with stored data."""
    about = element.iterchildren(qn("w:sdtPr"))
    return any("dataBinding" in str(one.tag) for each in about for one in each)


def value(sources: Sequence[Element], path: str) -> str | None:
    """Return a setting from the first place that has it."""
    for source in sources:
        found = source.find(path, nsmap)
        if found is not None and (text := found.get(qn("w:val"))) is not None:
            return str(text)
    return None
