"""Return the text of a Word document in the order of its parts."""

from __future__ import annotations

import re
from collections.abc import Iterator, Sequence
from io import BytesIO
from typing import Any, Final, TypeAlias

from docx.opc.package import OpcPackage
from docx.oxml.ns import nsmap, qn
from docx.oxml.parser import parse_xml

from benethos_officina_worker.reading.program.answers import Document
from benethos_officina_worker.reading.program.numbering import BULLET, Numbers
from benethos_officina_worker.reading.program.texts import Room, in_one_line

# An element of the file. The library behind it says nothing of its types.
Element: TypeAlias = Any

_COMPATIBLE: Final = "{http://schemas.openxmlformats.org/markup-compatibility/2006}"
# What Word puts around other parts, such as a field to fill in or a change that nobody
# accepted yet. The library for documents leaves out what lies in most of them.
_AROUND: Final = {
    *map(qn, ("w:r", "w:hyperlink", "w:sdt", "w:sdtContent", "w:customXml", "w:ins")),
    *map(qn, ("w:smartTag", "w:fldSimple", "w:moveTo")),
    # Word writes a newer form and an older one of the same thing.
    *(f"{_COMPATIBLE}AlternateContent", f"{_COMPATIBLE}Choice"),
}
_SIGNS: Final = {
    **dict.fromkeys(map(qn, ("w:tab", "w:ptab")), "\t"),
    **dict.fromkeys(map(qn, ("w:br", "w:cr")), "\n"),
    qn("w:noBreakHyphen"): "-",
}
_NOTES: Final = ("footnote", "endnote", "comment")
_REFERENCES: Final = {qn(f"w:{kind}Reference"): kind for kind in _NOTES}
_FORMULAS: Final = set(map(qn, ("m:oMath", "m:oMathPara")))
_DRAWINGS: Final = set(map(qn, ("w:drawing", "w:pict", "w:object")))
# What a drawing can be. Without one of these it is made of lines and shapes.
_KINDS: Final = {
    qn("pic:pic"): "Picture",
    "{urn:schemas-microsoft-com:vml}imagedata": "Picture",
    qn("c:chart"): "Chart",
}
_HEADING: Final = re.compile(r"title|heading ([1-9])", re.IGNORECASE)
# The deepest level of the outline is the plain text.
_DEEPEST: Final = 9
# A style builds on another one. A broken file can hold a circle.
_MOST_STYLES: Final = 20


def read(content: bytes) -> tuple[Document, str]:
    """Return the text of a document, or raise what the library raises."""
    room = Room()
    text = "\n".join(room.fill(_Reader(content).texts()))
    return Document("word", None, room.cut), text


class _Reader:
    """Goes through one document from its beginning to its end."""

    def __init__(self, content: bytes) -> None:
        # The library opens a template or a document with macros in this way alone.
        self._file = OpcPackage.open(BytesIO(content)).main_document_part
        self._styles = {
            style.get(qn("w:styleId")): style
            for root in self._related("styles")
            for style in root.iterchildren(qn("w:style"))
        }
        self._numbers = Numbers(next(self._related("numbering"), None))
        # The notes in the order of the text. Word counts them so.
        self._notes: dict[str, dict[str, int]] = {kind: {} for kind in _NOTES}

    def texts(self) -> Iterator[str]:
        """Return the paragraphs and the rows of the tables, each as a text."""
        yield from self._beside("header", "At the top of the pages")
        yield from self._blocks(parse_xml(self._file.blob).find(qn("w:body")))
        yield from self._beside("footer", "At the bottom of the pages")
        for kind in _NOTES:
            yield from self._notes_of(kind)

    def _related(self, kind: str) -> Iterator[Element]:
        """Return the roots of the parts of a kind, such as the footnotes."""
        for relation in self._file.rels.values():
            if relation.reltype.endswith(f"/{kind}"):
                yield parse_xml(relation.target_part.blob)

    def _beside(self, kind: str, where: str) -> Iterator[str]:
        found = [self._in_one_line(root) for root in self._related(kind)]
        # A document can hold the same one for each of its sections.
        for text in dict.fromkeys(filter(None, found)):
            yield f"[{where}: {text}]"

    def _notes_of(self, kind: str) -> Iterator[str]:
        """Return the notes of a kind that the text points to."""
        notes = {
            note.get(qn("w:id")): note
            for root in self._related(f"{kind}s")
            for note in root.iterchildren(qn(f"w:{kind}"))
        }
        for name, number in list(self._notes[kind].items()):
            if name in notes:
                text = self._in_one_line(notes[name])
                yield f"[{kind.capitalize()} {number}: {text}]"

    def _in_one_line(self, parent: Element) -> str:
        return in_one_line("\n".join(self._blocks(parent)))

    def _blocks(self, parent: Element) -> Iterator[str]:
        """Return the texts of what lies in the body, in a cell or in a note."""
        for child in _children(parent):
            if child.tag == qn("w:p"):
                if text := self._paragraph(child):
                    yield text
            elif child.tag == qn("w:tbl"):
                for row in _children(child):
                    if row.tag == qn("w:tr"):
                        yield self._row(row)

    def _row(self, row: Element) -> str:
        cells: list[str] = []
        for cell in _children(row):
            if cell.tag == qn("w:tc"):
                cells.append(self._in_one_line(cell))
                # A cell can be as wide as several columns.
                wide = _value([cell], "w:tcPr/w:gridSpan") or "1"
                cells += [""] * (int(wide) - 1)
        return f"| {' | '.join(cells)} |"

    def _paragraph(self, paragraph: Element) -> str:
        sources = self._sources(paragraph)
        # Word counts a paragraph that is empty too.
        before, level = self._number(sources)
        text = "".join(map(self._word, _children(paragraph))).strip()
        if not text:
            return ""
        if heading := _heading(sources):
            number = "" if before in ("", BULLET) else f"{before} "
            return f"{'#' * heading} {number}{in_one_line(text)}"
        return f"{'  ' * level}{before} {in_one_line(text)}" if before else text

    def _word(self, element: Element) -> str:
        """Return the text of one element in a paragraph."""
        if element.tag == qn("w:t"):
            return element.text or ""
        if element.tag in _DRAWINGS:
            return self._drawing(element)
        if element.tag in _FORMULAS:
            # The signs alone. What is a fraction or a power does not show.
            return f"[Formula: {''.join(element.itertext(qn('m:t')))}]"
        if kind := _REFERENCES.get(element.tag):
            known = self._notes[kind]
            number = known.setdefault(element.get(qn("w:id")), len(known) + 1)
            return f"[{kind} {number}]"
        return _SIGNS.get(element.tag, "")

    def _drawing(self, element: Element) -> str:
        """Name the place of a picture, or return the text of a box."""
        boxes = [self._in_one_line(one) for one in element.iter(qn("w:txbxContent"))]
        if text := " / ".join(filter(None, boxes)):
            return f"[Box: {text}]"
        kind = next((_KINDS[one.tag] for one in element.iter(*_KINDS)), "Drawing")
        about = next(element.iter(qn("wp:docPr")), None)
        words = "" if about is None else about.get("descr") or about.get("title") or ""
        return f"[{kind}: {in_one_line(words)}]" if words else f"[{kind}]"

    def _sources(self, paragraph: Element) -> Sequence[Element]:
        """Return where the settings of a paragraph stand, the nearest place first."""
        sources = [paragraph]
        name = _value(sources, "w:pPr/w:pStyle")
        while name in self._styles and len(sources) <= _MOST_STYLES:
            sources.append(self._styles[name])
            name = _value(sources[-1:], "w:basedOn")
        return sources

    def _number(self, sources: Sequence[Element]) -> tuple[str, int]:
        """Return what stands before a paragraph of a list, and how deep it is."""
        number = _value(sources, "w:pPr/w:numPr/w:numId")
        level = int(_value(sources, "w:pPr/w:numPr/w:ilvl") or "0")
        # With 0 a paragraph is taken out of the list of its style.
        if number is None or number == "0":
            return "", 0
        return self._numbers.next(number, level), level


def _heading(sources: Sequence[Element]) -> int | None:
    """Return the level of a heading, or ``None`` for plain text."""
    for source in sources:
        level = _value([source], "w:pPr/w:outlineLvl")
        if level is not None:
            return None if int(level) >= _DEEPEST else int(level) + 1
        # Word keeps the English name of its own styles in every language.
        if found := _HEADING.fullmatch(_value([source], "w:name") or ""):
            return int(found[1] or 1)
    return None


def _children(parent: Element) -> Iterator[Element]:
    """Return what lies in an element, also inside of what Word puts around it."""
    for child in parent:
        if child.tag in _AROUND:
            yield from _children(child)
        else:
            yield child


def _value(sources: Sequence[Element], path: str) -> str | None:
    """Return a setting from the first place that has it."""
    for source in sources:
        found = source.find(path, nsmap)
        if found is not None and (value := found.get(qn("w:val"))) is not None:
            return str(value)
    return None
