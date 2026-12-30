"""A Word document that exists: its blocks, what stands beside them, and its file."""

from __future__ import annotations

import re
from collections.abc import Callable, Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from datetime import UTC, datetime
from io import BytesIO
from typing import Final
from zipfile import ZIP_DEFLATED, BadZipFile, ZipFile, ZipInfo

from docx import Document
from docx.document import Document as WordDocument
from docx.opc.constants import RELATIONSHIP_TYPE
from docx.opc.oxml import serialize_part_xml
from docx.oxml import parse_xml
from docx.oxml.ns import qn
from docx.shared import Emu, Length, Twips
from lxml import etree

from word.markdown_blocks import TEXT_WIDTH
from word.reader import (
    BOX,
    EITHER,
    FALLBACK,
    IN_COMMENT,
    PAGE_BREAK,
    TABLE,
    Field,
    Reader,
    Table,
    blocks_in,
    value,
)
from word.switches import switches_of
from word.texts import CannotChangeError, Element, Marks, Text

SECTION: Final = qn("w:sectPr")
CONTENTS: Final = "TOC"
# The fields that stay as they are until a person has Word bring them up to date.
_BY_REQUEST: Final = {
    CONTENTS: "a list of captions",
    "INDEX": "an index",
    "TOA": "a table of authorities",
    **dict.fromkeys(("REF", "PAGEREF", "NOTEREF"), "cross references"),
    "SEQ": "numbers of captions",
    "=": "calculated values",
}
_HEADING: Final = re.compile(r"heading ([1-9])")
# The deepest level of the outline is the plain text.
_DEEPEST: Final = 9
# A style builds on another one. A broken file can hold a circle.
_MOST_STYLES: Final = 20
_OFF: Final = ("0", "false", "off")
_LEVEL: Final = qn("w:ilvl")


@dataclass
class Block:
    """A paragraph or a table of the text."""

    number: int
    element: Element
    kind: str
    level: int = 0
    # Word counts it by itself, so its number stands in no text.
    is_numbered: bool = False
    texts: list[Text] = field(default_factory=list)
    table: Table | None = None

    @property
    def name(self) -> str:
        """Return what it is, in words."""
        if self.table is not None:
            return f"table, {len(self.table.rows)} rows, {self.table.columns} columns"
        if self.kind == "list":
            name = "numbered list" if self.is_numbered else "list"
            return name if self.level == 1 else f"{name}, level {self.level}"
        name = f"heading {self.level}" if self.kind == "heading" else self.kind
        return f"{name}, numbered by Word" if self.is_numbered else name


@dataclass
class Place:
    """A part of the document beside its blocks, such as a header."""

    name: str
    texts: list[Text]


class Styles:
    """The styles of the paragraphs and what each one builds on."""

    def __init__(self, roots: Iterable[Element]) -> None:
        self._by_id = {
            one.get(qn("w:styleId")): one
            for root in roots
            for one in root.iterchildren(qn("w:style"))
        }

    def sources(self, paragraph: Element) -> list[Element]:
        """Return where the settings of a paragraph stand, the nearest place first."""
        sources = [paragraph]
        name = value(sources, "w:pPr/w:pStyle")
        while name in self._by_id and len(sources) <= _MOST_STYLES:
            sources.append(self._by_id[name])
            name = value(sources[-1:], "w:basedOn")
        return sources

    def names(self, paragraph: Element) -> list[str]:
        """Return the names of the styles of a paragraph, its own first.

        Word keeps the English name of its own styles in every language.
        """
        found = (value([one], "w:name") for one in self.sources(paragraph)[1:])
        return [name.lower() for name in found if name]

    def one(self, number: str | None) -> Element | None:
        """Return a style by what the file calls it."""
        return self._by_id.get(number)

    def id_of(self, name: str) -> str | None:
        """Return what the file calls a style that a person knows by this name.

        A field has the name in the language of the person. The file has it in English
        for the styles of Word, and the id is made of the name.
        """
        for number, one in self._by_id.items():
            names = (value([one], "w:name") or "", value([one], "w:aliases") or "")
            if name.lower() in ",".join(names).lower().split(","):
                return number
        plain = re.sub(r"[^a-z0-9]", "", name, flags=re.IGNORECASE).lower()
        return next((one for one in self._by_id if one and one.lower() == plain), None)


class Numbering:
    """The rules by which Word counts lists."""

    def __init__(self, roots: Sequence[Element], styles: Styles) -> None:
        self._styles = styles
        self._rules, self._kinds = (
            {
                one.get(qn(name)): one
                for root in roots
                for one in root.iterchildren(qn(tag))
            }
            for tag, name in (
                ("w:num", "w:numId"),
                ("w:abstractNum", "w:abstractNumId"),
            )
        )

    def of(self, paragraph: Element) -> tuple[str, int] | None:
        """Return the list that a paragraph belongs to, and its level from 0 on."""
        sources = self._styles.sources(paragraph)
        number = value(sources, "w:pPr/w:numPr/w:numId")
        # With 0 a paragraph is taken out of the list of its style.
        if number is None or number == "0":
            return None
        return number, int(value(sources, "w:pPr/w:numPr/w:ilvl") or "0")

    def kind(self, number: str) -> str | None:
        """Return the number of the kind that a list is of."""
        rule = self._rules.get(number)
        return None if rule is None else value([rule], "w:abstractNumId")

    def rule(self, number: str, level: int) -> Element | None:
        """Return how one level of a list is counted and set."""
        own = self._rules.get(number)
        if own is None:
            return None
        for one in own.iterchildren(qn("w:lvlOverride")):
            changed = one.find(qn("w:lvl"))
            if one.get(_LEVEL) == str(level) and changed is not None:
                return changed
        kind = self._kinds.get(self.kind(number))
        # A kind can leave its levels to the one that belongs to a style.
        style = None if kind is None else value([kind], "w:numStyleLink")
        for one in self._kinds.values() if style else ():
            if value([one], "w:styleLink") == style:
                kind = one
        levels = () if kind is None else kind.iterchildren(qn("w:lvl"))
        return next((one for one in levels if one.get(_LEVEL) == str(level)), None)

    def begins_anew(self, number: str, level: int) -> str | None:
        """Return with what a list begins that does not go on from others."""
        own = self._rules.get(number)
        for one in () if own is None else own.iterchildren(qn("w:lvlOverride")):
            if one.get(_LEVEL) == str(level):
                return value([one], "w:startOverride")
        return None

    def form(self, number: str, level: int) -> str | None:
        """Return how a level of a list is counted, such as "bullet" or "decimal"."""
        rule = self.rule(number, level)
        return None if rule is None else value([rule], "w:numFmt") or "decimal"


class OpenedDocument:
    """A document that exists, with every place where a text can stand in it."""

    def __init__(self, content: bytes) -> None:
        self._content = content
        self.document = _opened(content)
        # As the library writes it before anything has changed.
        self._as_it_was = _saved(self.document)
        self.styles = Styles(roots_of(self.document, "styles"))
        self.numbering = Numbering(roots_of(self.document, "numbering"), self.styles)
        self.marks = Marks()
        self.blocks: list[Block] = []
        self.beside: list[Place] = []
        # The parts with the footnotes, the endnotes and the comments.
        self.notes: dict[str, Element] = {}
        # The fields of the text, not of the headers and the notes.
        self.fields: list[Field] = []
        self._counted: dict[str, dict[str, int]] = {}
        # What the library does not parse, with its form before anything has changed.
        self._parsed: list[tuple[Element, Element, bytes]] = []
        self._read()

    @property
    def body(self) -> Element:
        return self.document.element.body

    def texts(self) -> Iterator[Text]:
        """Return every paragraph in the order in which the list shows it."""
        for one in (*self.blocks, *self.beside):
            yield from one.texts

    def nearest(self, to: int, fits: Callable[[Block], bool]) -> Block | None:
        """Return the block that lies nearest to another one, of those that fit."""
        found = filter(fits, self.blocks)
        return min(found, key=lambda one: abs(one.number - to), default=None)

    def is_blank(self, block: Block) -> bool:
        """Say whether a block shows nothing. It can hold the end of a page."""
        text = "".join(self.marks.shown(one.raw) for one in block.texts)
        return block.table is None and not text.replace(PAGE_BREAK, "").strip()

    def item_beside(self, after: int, like: Block | None) -> Block | None:
        """Return the item that a text behind a block goes on from, if there is one.

        That is the one in front of the text, or ``like`` when the two are parts of one
        list.
        """
        if not after or self.blocks[after - 1].kind != "list":
            return None
        if like is None or like.kind != "list":
            return self.blocks[after - 1]
        first, last = sorted((like.number, after))
        between = self.blocks[first - 1 : last]
        return like if all(one.kind == "list" for one in between) else None

    def field_around(self, number: int) -> Field | None:
        """Return a field over several blocks that holds this one, such as an index."""
        spans = (one for one in self.fields if one.begins <= number <= one.ends)
        return next((one for one in spans if one.begins < one.ends), None)

    def is_in_contents(self, text: Text) -> bool:
        """Say whether a paragraph belongs to a table of contents."""
        number = next((one.number for one in self.blocks if text in one.texts), 0)
        return any(
            one.name == CONTENTS and one.begins <= number <= one.ends
            for one in self.fields
        )

    def text_width(self, after: int) -> Length:
        """Return how wide the text is behind a block, in the section of that place."""
        # Behind the last text of a section one is still in it. An empty paragraph has
        # only the end of the section.
        is_text = after > 0 and self.blocks[after - 1].kind != "empty"
        first = after - 1 if is_text else after
        later = (one.element for one in self.blocks[first:])
        ends = (one.find(f"{qn('w:pPr')}/{SECTION}") for one in later)
        section = next((one for one in ends if one is not None), None)
        if section is None:
            section = self.body.find(SECTION)
        size = None if section is None else section.find(qn("w:pgSz"))
        sides = None if section is None else section.find(qn("w:pgMar"))
        if size is None or sides is None:
            return TEXT_WIDTH
        width = _twips(size, "w") - _twips(sides, "left") - _twips(sides, "right")
        columns = section.find(qn("w:cols"))
        if columns is not None and (count := _twips(columns, "num")) > 1:
            width = (width - (count - 1) * _twips(columns, "space", "720")) // count
        return Emu(Twips(width)) if width > 0 else TEXT_WIDTH

    def remarks(self) -> Iterator[str]:
        """Say what the program does not do for this document, or what it cannot."""
        names = (
            _BY_REQUEST.get(one.name)
            for one in self.fields
            # A table of contents refers to pages. That is no remark of its own.
            if not any(around.name in _BY_REQUEST for around in one.inside)
            # What there is to say about a table of contents says its own module.
            and not (
                one.name == CONTENTS and switches_of(one.instruction).takes_headings
            )
        )
        if fields := list(dict.fromkeys(name for name in names if name)):
            yield (
                f"The document has {', '.join(fields)}. The program does not bring that"
                " up to date. Word does when a person marks the whole text and presses"
                " F9."
            )
        settings = roots_of(self.document, "settings")
        for root in settings:
            if _is_on(root.find(qn("w:trackRevisions"))):
                yield (
                    "Word records who changes what in this document. What this program"
                    " changes is not marked there."
                )
            protection = root.find(qn("w:documentProtection"))
            if _is_on(protection, "w:enforcement", without="0"):
                yield "A person protected this document against changes in Word."
        if any("digital-signature" in one for one in self._kinds_of_package()):
            yield (
                "The document carries a digital signature. It does not hold any more"
                " when the document changes."
            )

    def content(self) -> bytes:
        """Return the file as it is now. What did not change stays, byte for byte."""
        for part, root, before in self._parsed:
            after = serialize_part_xml(root)
            if after != before:
                part._blob = after
        if RELATIONSHIP_TYPE.CORE_PROPERTIES in self._kinds_of_package():
            # Nobody else than this program saved it last.
            about = self.document.core_properties
            about.modified, about.last_modified_by = datetime.now(UTC), ""
        made = BytesIO()
        with (
            ZipFile(BytesIO(self._content)) as old,
            ZipFile(BytesIO(self._as_it_was)) as before_all,
            ZipFile(BytesIO(_saved(self.document))) as new,
            ZipFile(made, "w") as file,
        ):
            known = {*old.namelist()} & {*before_all.namelist()}
            for name in new.namelist():
                data = new.read(name)
                if name in known and data == before_all.read(name):
                    data = old.read(name)
                file.writestr(ZipInfo(name), data, ZIP_DEFLATED)
        return made.getvalue()

    def _kinds_of_package(self) -> set[str]:
        return {one.reltype for one in self.document.part.package.rels.values()}

    def _read(self) -> None:
        reader = Reader(self.marks, self._counted)
        for element, closed in blocks_in(self.body):
            reader.block = number = len(self.blocks) + 1
            where = f"block {number}"
            if element.tag == TABLE:
                table = reader.table(element, where, closed)
                block = Block(number, element, "table", texts=table.texts, table=table)
            else:
                block = self._paragraph(number, reader.text(element, where, closed))
            self.blocks.append(block)
        self.fields = reader.fields
        self._add_boxes(reader)
        self._read_beside()

    def _paragraph(self, number: int, text: Text) -> Block:
        block = Block(number, text.element, "text", texts=[text])
        names = self.styles.names(text.element)
        counted = self.numbering.of(text.element)
        form = None if counted is None else self.numbering.form(*counted)
        block.is_numbered = form not in (None, "bullet", "none")
        if not text.raw:
            block.kind, block.is_numbered = "empty", False
        elif level := level_of(self.styles.sources(text.element)):
            block.kind, block.level = "heading", level
        elif names and names[0] in ("title", "subtitle", "caption"):
            block.kind = names[0]
        elif counted is not None:
            block.kind, block.level = "list", counted[1] + 1
        return block

    def _read_beside(self) -> None:
        """Read the headers and the footers, the notes and the comments."""
        for kind in ("header", "footer"):
            names = [
                one.get(qn("r:id")) for one in self.body.iter(qn(f"w:{kind}Reference"))
            ]
            for number, name in enumerate(dict.fromkeys(names), 1):
                self._add_place(
                    f"{kind} {number}", self.document.part.related_parts[name].element
                )
        for kind in ("footnote", "endnote", "comment"):
            for part in parts_of(self.document, f"{kind}s"):
                self.notes[kind] = self._root(part)
                self._add_notes(kind, self.notes[kind])

    def _root(self, part: Element) -> Element:
        """Return the content of a part. The library itself knows no footnotes."""
        if hasattr(part, "element"):
            return part.element
        root = parse_xml(part.blob)
        self._parsed.append((part, root, serialize_part_xml(root)))
        return root

    def _add_notes(self, kind: str, root: Element) -> None:
        notes = {one.get(qn("w:id")): one for one in root.iterchildren(qn(f"w:{kind}"))}
        for name, number in list(self._counted.get(kind, {}).items()):
            if name in notes:
                closed = IN_COMMENT if kind == "comment" else ""
                self._add_place(f"{kind} {number}", notes[name], closed)

    def _add_place(self, name: str, root: Element, closed: str = "") -> None:
        reader = Reader(self.marks, self._counted)
        self.beside.append(Place(name, reader.texts(root, name, closed)))
        self._add_boxes(reader)

    def _add_boxes(self, reader: Reader) -> None:
        for name, element in reader.boxes:
            texts = _in_boxes(reader, name, [element])
            around = next(element.iterancestors(EITHER), None)
            older = [] if around is None else around.findall(FALLBACK)
            copies = _in_boxes(reader, name, older)
            if len(copies) == len(texts):
                for text, copy in zip(texts, copies, strict=True):
                    if self.marks.shown(text.raw) == self.marks.shown(copy.raw):
                        text.copies = [copy]
            self.beside.append(Place(name, texts))


def _in_boxes(reader: Reader, name: str, parents: Sequence[Element]) -> list[Text]:
    boxes = [box for one in parents for box in one.iter(BOX)]
    return [text for box in boxes for text in reader.texts(box, name)]


def _opened(content: bytes) -> WordDocument:
    if content.startswith(b"\xd0\xcf\x11\xe0"):
        raise CannotChangeError(
            "The document is protected with a password, or it is of the old kind .doc."
        )
    try:
        return Document(BytesIO(content))
    except (BadZipFile, KeyError, ValueError, etree.XMLSyntaxError):
        raise CannotChangeError("The document cannot be opened as a .docx.") from None


def _saved(document: WordDocument) -> bytes:
    file = BytesIO()
    document.save(file)
    return file.getvalue()


def parts_of(document: WordDocument, kind: str) -> list[Element]:
    """Return the parts of the file of a kind, such as the footnotes."""
    return [
        one.target_part
        for one in document.part.rels.values()
        if not one.is_external and one.reltype.endswith(f"/{kind}")
    ]


def roots_of(document: WordDocument, kind: str) -> list[Element]:
    return [part.element for part in parts_of(document, kind)]


def level_of(sources: Sequence[Element]) -> int | None:
    """Return the level of a heading, or ``None`` for plain text."""
    for source in sources:
        level = value([source], "w:pPr/w:outlineLvl")
        if level is not None:
            return None if int(level) >= _DEEPEST else int(level) + 1
        if found := _HEADING.fullmatch((value([source], "w:name") or "").lower()):
            return int(found[1])
    return None


def _is_on(setting: Element | None, name: str = "w:val", *, without: str = "1") -> bool:
    return setting is not None and setting.get(qn(name), without) not in _OFF


def _twips(setting: Element, name: str, without: str = "0") -> int:
    """Return a length of the page. Some programs write it with a fraction."""
    return int(float(setting.get(qn(f"w:{name}")) or without))
