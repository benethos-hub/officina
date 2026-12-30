"""Put blocks into a document and take blocks out, without harm to what stays."""

from __future__ import annotations

from collections.abc import Collection, Iterator, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Final

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from word.looks import LOOK, look_with, put_in
from word.opened import CONTENTS, SECTION, OpenedDocument
from word.reader import PARAGRAPH, TABLE
from word.texts import LINK, Element

_NOTES: Final = {
    qn(f"w:{one}Reference"): one for one in ("footnote", "endnote", "comment")
}
_RELATION: Final = qn("r:id").removesuffix("id")
_NAME: Final = qn("w:id")
# Two marks belong together: one at the begin of a range and one at its end.
_PAIRS: Final = tuple(
    (qn(f"w:{begin}"), qn(f"w:{end}"))
    for begin, end in (
        ("bookmarkStart", "bookmarkEnd"),
        ("commentRangeStart", "commentRangeEnd"),
        ("permStart", "permEnd"),
        ("moveFromRangeStart", "moveFromRangeEnd"),
        ("moveToRangeStart", "moveToRangeEnd"),
    )
)
RANGE_MARKS: Final = tuple(tag for pair in _PAIRS for tag in pair)
# The fields that point to another place in the document.
_POINTERS: Final = ("REF", "PAGEREF", "NOTEREF")


@dataclass
class _Section:
    """The blocks that share a form of the page, with what says how it looks.

    Word stores that behind the last of them.
    """

    blocks: list[Element]
    about: Element


@dataclass
class _Uses:
    """What the text points to in other parts of the file."""

    relations: set[str] = field(default_factory=set)
    notes: dict[str, set[str]] = field(default_factory=dict)
    # The marks of a range without their other half.
    halves: set[tuple[str, str]] = field(default_factory=set)


class BlockOrder:
    """The order of the blocks of a document, while some come and some go."""

    def __init__(self, opened: OpenedDocument, gone: Collection[int]) -> None:
        self._opened = opened
        self._gone = {opened.blocks[number - 1].element for number in gone}
        self._sections = list(self._read_sections())
        self._used = self._uses()
        self._touching = set(self._tables_in_touch())

    def put(self, after: int, new: Sequence[Element]) -> None:
        """Put new blocks behind a block. With 0 they stand before all others."""
        if after == 0:
            self._opened.body[:0] = new
            self._sections[0].blocks[:0] = new
            return
        blocks = self._opened.blocks
        beside = blocks[after - 1].element
        at = next(n for n, one in enumerate(self._sections) if beside in one.blocks)
        place = self._sections[at].blocks.index(beside) + 1
        if _ends_section(beside) and beside not in self._gone:
            # Behind a text they are in its section. An empty paragraph has only the end
            # of the section, so what stands behind it belongs to the next one.
            at, place = (
                (at + 1, 0) if blocks[after - 1].kind == "empty" else (at, place)
            )
        behind = blocks[after].element if after < len(blocks) else None
        anchor = self._outermost(beside, behind)
        for one in reversed(new):
            anchor.addnext(one)
        self._sections[at].blocks[place:place] = new

    def settle(self) -> None:
        """Take the blocks out that go, and mend what hung on them."""
        self._settle_sections()
        for block in self._gone:
            take_out(block, self._opened.body)
        for above in {one for one, _ in set(self._tables_in_touch()) - self._touching}:
            # Word would make one table of the two.
            above.addnext(OxmlElement("w:p"))
        self._forget()

    def _outermost(self, block: Element, behind: Element | None) -> Element:
        """Return what a block lies in, unless the block behind it lies there too."""
        others = [] if behind is None else list(behind.iterancestors())
        while block.getparent() is not self._opened.body:
            if any(block.getparent() is one for one in others):
                break
            block = block.getparent()
        return block

    def _tables_in_touch(self) -> Iterator[tuple[Element, Element]]:
        for table in self._opened.body.iter(TABLE):
            below = table.getnext()
            while below is not None and below.tag in RANGE_MARKS:
                below = below.getnext()
            if below is not None and below.tag == TABLE:
                yield table, below

    # Sections.

    def _read_sections(self) -> Iterator[_Section]:
        blocks: list[Element] = []
        for block in self._opened.blocks:
            blocks.append(block.element)
            if _ends_section(block.element):
                yield _Section(blocks, block.element.find(LOOK).find(SECTION))
                blocks = []
        about = self._opened.body.find(SECTION)
        if about is None:
            about = OxmlElement("w:sectPr")
            self._opened.body.append(about)
        yield _Section(blocks, about)

    def _settle_sections(self) -> None:
        """Keep the form of the pages of each section that keeps a block."""
        stays: _Section | None = None
        *others, last = self._sections
        for at, section in enumerate(others):
            left = [one for one in section.blocks if one not in self._gone]
            if not left:
                _pass_on(section.about, self._sections[at + 1].about)
                continue
            if section.about.getparent().getparent() is not left[-1]:
                _end_section(left[-1], section.about)
            stays = section
        if stays is not None and last.blocks and self._gone.issuperset(last.blocks):
            # The last section goes, so the one before it is the last one now.
            last.about.getparent().replace(last.about, stays.about)

    # What the text points to.

    def _uses(self) -> _Uses:
        uses = _Uses()
        marks: dict[str, set[str]] = {tag: set() for tag in RANGE_MARKS}
        for one in self._opened.document.element.iter():
            uses.relations |= {
                text for name, text in one.attrib.items() if name.startswith(_RELATION)
            }
            if one.tag in _NOTES:
                uses.notes.setdefault(_NOTES[one.tag], set()).add(one.get(_NAME))
            elif one.tag in marks:
                marks[one.tag].add(one.get(_NAME))
        for begin, end in _PAIRS:
            for own, other in ((begin, end), (end, begin)):
                uses.halves |= {(own, one) for one in marks[own] - marks[other]}
        return uses

    def _forget(self) -> None:
        """Take out of the file what the blocks that went alone pointed to."""
        now, part = self._uses(), self._opened.document.part
        for name in self._used.relations - now.relations:
            if name in part.rels:
                del part.rels[name]
        for kind, names in self._used.notes.items():
            lost = names - now.notes.get(kind, set())
            for note in list(self._opened.notes.get(kind, ())):
                if note.get(_NAME) in lost:
                    note.getparent().remove(note)
        halves = now.halves - self._used.halves
        for one in list(self._opened.body.iter(*RANGE_MARKS)):
            if (one.tag, one.get(_NAME)) in halves:
                one.getparent().remove(one)


def take_out(element: Element, top: Element) -> None:
    """Remove an element, and what was around it alone, such as a control."""
    parent = element.getparent()
    parent.remove(element)
    while parent is not top and next(parent.iter(PARAGRAPH, TABLE), None) is None:
        empty, parent = parent, parent.getparent()
        parent.remove(empty)


def lost_references(opened: OpenedDocument, gone: Collection[int]) -> list[int]:
    """Return the blocks that point to a place in a block that goes.

    A table of contents does so too. Its entries go along with their headings.
    """
    places: dict[bool, set[str]] = {True: set(), False: set()}
    for block in opened.blocks:
        for mark in block.element.iter(qn("w:bookmarkStart")):
            places[block.number in gone].add(mark.get(qn("w:name")))
    lost = places[True] - places[False]
    found = set()
    for one in opened.fields:
        words = one.instruction.split()
        if one.name in _POINTERS and lost.intersection(words[1:2]):
            found.add(one.begins)
    for one in opened.fields:
        if one.name == CONTENTS:
            found.difference_update(range(one.begins, one.ends + 1))
    for block in opened.blocks:
        if block.texts and opened.is_in_contents(block.texts[0]):
            continue
        if any(one.get(qn("w:anchor")) in lost for one in block.element.iter(LINK)):
            found.add(block.number)
    return sorted(found.difference(gone))


def _ends_section(block: Element) -> bool:
    look = block.find(LOOK) if block.tag == PARAGRAPH else None
    return look is not None and look.find(SECTION) is not None


def _end_section(block: Element, about: Element) -> None:
    """Let a section end with this block."""
    if block.tag == TABLE:
        block.addnext(OxmlElement("w:p"))
        block = block.getnext()
    look = block.find(LOOK)
    if look is None:
        look = look_with()
        block.insert(0, look)
    put_in(look, about)


def _pass_on(gone: Element, about: Element) -> None:
    """Give a section the headers that it took over from one that goes."""
    kinds = (qn("w:headerReference"), qn("w:footerReference"))
    own = {(one.tag, one.get(qn("w:type"))) for one in about if one.tag in kinds}
    for one in reversed([one for one in gone if one.tag in kinds]):
        if (one.tag, one.get(qn("w:type"))) not in own:
            about.insert(0, deepcopy(one))
