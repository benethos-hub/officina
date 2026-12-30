"""One entry of a table of contents as the file holds it, and the field around all."""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from copy import deepcopy
from dataclasses import dataclass, field
from typing import Final

from docx.oxml import OxmlElement
from docx.oxml.ns import qn

from word.block_order import RANGE_MARKS
from word.looks import LOOK, drop, look_with, put_in, setting
from word.reader import Reader, value
from word.texts import (
    FIELD_SIGN,
    FORMAT,
    LINK,
    Edit,
    Element,
    Letter,
    Marks,
    edits_between,
)

_INSTRUCTION: Final = qn("w:instrText")
_ANCHOR: Final = qn("w:anchor")
# What tells one paragraph from all others.
_OWN_NAMES: Final = ("rsid", "paraId", "textId")


@dataclass
class Signs:
    """The elements of a field: those in front of its result, and its end.

    In a part of the file a field can have its end alone, or none.
    """

    head: list[Element] = field(default_factory=list)
    end: Element | None = None
    shows: bool = False

    @property
    def parts(self) -> list[Element]:
        """Return the elements that hold the instruction. Word can cut it."""
        return [one for one in self.head if one.tag == _INSTRUCTION]

    @property
    def instruction(self) -> str:
        return "".join(one.text or "" for one in self.parts)

    @property
    def name(self) -> str:
        return "".join(self.instruction.split()[:1]).upper()


def fields_in(root: Element) -> list[Signs]:
    """Return the fields in a part of the file, the outer ones first."""
    found: list[Signs] = []
    opened: list[Signs] = []
    for one in root.iter(FIELD_SIGN, _INSTRUCTION):
        kind = one.get(qn("w:fldCharType"))
        if kind == "begin":
            opened.append(Signs([one]))
            found.append(opened[-1])
        elif kind == "end":
            if not opened:
                found.append(Signs())
            (opened.pop() if opened else found[-1]).end = one
        elif opened and not opened[-1].shows:
            opened[-1].head.append(one)
            opened[-1].shows = kind == "separate"
    return found


class Entry:
    """A line of a table of contents: perhaps a number, the words and the page."""

    def __init__(self, paragraph: Element) -> None:
        self.paragraph = paragraph
        self.marks = Marks()
        self.text = Reader(self.marks, {}).text(paragraph, "")
        raw = self.text.raw
        # The page stands behind the last tab, or it has none.
        self.end = max(raw.rfind("\t"), 0)
        # Where the words begin and end, and whether they are those of the heading.
        self.begin, self.end_of_words, self.is_sound = 0, self.end, False
        # The paragraph of the heading, when there is one.
        self.heading: Element | None = None
        # What changes in the text.
        self.edits: list[Edit] = []

    @property
    def is_blank(self) -> bool:
        return not self.text.raw.strip()

    @property
    def style(self) -> str | None:
        return value([self.paragraph], "w:pPr/w:pStyle")

    @property
    def pointer(self) -> str | None:
        """Return the name of the place that it points to, unless there are several."""
        names = {one.get(_ANCHOR) for one in self.paragraph.iter(LINK)}
        for one in fields_in(self.paragraph):
            words = one.instruction.replace('"', " ").split()
            if one.name == "PAGEREF":
                names.update(words[1:2])
            elif one.name == "HYPERLINK" and words[1:2] == ["\\l"]:
                names.update(words[2:3])
        names.discard(None)
        return names.pop() if len(names) == 1 else None

    @property
    def words(self) -> str:
        """Return the words as they are after the changes."""
        text, behind = self.text, len(self.text.raw) - self.end
        inside = [one for one in self.edits if self.begin <= one.begin <= self.end]
        now = text.with_edits(inside)
        return self.marks.shown(now[self.begin : len(now) - behind])

    @property
    def page(self) -> str:
        return self.text.raw[self.end + 1 :]

    def find(self, words: str, *, is_numbered: bool) -> None:
        """Find the words of the heading. In front of them its number can stand."""
        raw = self.text.raw
        end = len(raw[: self.end].rstrip(" "))
        begin = end - len(words)
        if words and raw[:end].endswith(words) and (is_numbered or not begin):
            self.begin, self.end_of_words, self.is_sound = begin, end, True
            return
        if is_numbered and "\t" in raw[: self.end]:
            self.begin = raw.index("\t") + 1

    def reword(self, words: str) -> None:
        """Take other words. What stays of them keeps its format."""
        raw = self.text.raw[self.begin : self.end_of_words]
        old = [
            Letter(
                self.marks.shown(one[0]),
                self.begin + one.start(),
                self.begin + one.end(),
                raw=one[0],
            )
            for one in re.finditer(r"\s+|.", raw, re.DOTALL)
        ]
        self.edits += edits_between(old, words, self.marks)

    @property
    def number(self) -> str:
        """Return what stands in front of the words."""
        return self.text.raw[: self.begin]

    def renumber(self, number: str) -> None:
        """Take another number. What stands between it and the words stays."""
        self.edits.append(self._edit_of_number(number))

    def _edit_of_number(self, number: str) -> Edit:
        return Edit(0, len(self.number.rstrip("\t ")), number.rstrip("\t "))

    def copy_for(
        self, number: str, words: str, page: str, name: str, style: str | None
    ) -> Entry:
        """Return a new entry that looks like this one and points to another place."""
        new = _bare_copy(self.paragraph)
        _point_to(new, self.pointer or "", name)
        look = new.find(LOOK)
        if look is not None:
            drop(look, "sectPr", "pPrChange", "framePr", "pageBreakBefore")
        if style != self.style and style is not None:
            if look is None:
                look = look_with()
                new.insert(0, look)
            put_in(look, setting("w:pStyle", style))
        edits = [Edit(self.begin, self.end_of_words, words)]
        if self.page and self.page != page:
            edits.append(Edit(self.end + 1, len(self.text.raw), page))
        if self.number:
            edits.append(self._edit_of_number(number))
        Entry(new).text.change(edits)
        made = Entry(new)
        made.begin, made.is_sound = len(number), True
        made.end_of_words = made.begin + len(words)
        return made


def _bare_copy(paragraph: Element) -> Element:
    """Copy an entry without what it alone has, and without the field around all."""
    new = deepcopy(paragraph)
    for name in list(new.attrib):
        if name.rpartition("}")[2].startswith(_OWN_NAMES):
            del new.attrib[name]
    for one in fields_in(new):
        if one.name == "TOC" or not one.head:
            cut_out([*one.head, *(() if one.end is None else (one.end,))])
    for mark in list(new.iter(*RANGE_MARKS)):
        mark.getparent().remove(mark)
    return new


def _point_to(paragraph: Element, old: str, new: str) -> None:
    for link in paragraph.iter(LINK):
        if link.get(_ANCHOR) == old:
            link.set(_ANCHOR, new)
    for one in fields_in(paragraph):
        if old in one.instruction:
            now = one.instruction.replace(old, new)
            for part in one.parts:
                part.text = ""
            one.parts[0].text = now


def cut_out(signs: Iterable[Element]) -> list[Element]:
    """Take signs of a field out of a paragraph. Return them in runs of their own."""
    runs = []
    for sign in signs:
        old, run = sign.getparent(), OxmlElement("w:r")
        look = old.find(FORMAT)
        if look is not None:
            run.append(deepcopy(look))
        run.append(sign)
        if all(one.tag == FORMAT for one in old):
            old.getparent().remove(old)
        runs.append(run)
    return runs


def put_first(paragraph: Element, runs: Sequence[Element]) -> None:
    """Put runs in front of the text of a paragraph."""
    at = 0 if paragraph.find(LOOK) is None else 1
    paragraph[at:at] = runs


def leave(paragraph: Element) -> None:
    """Take a paragraph out. A range that begins or ends in it alone stays whole."""
    marks = list(paragraph.iter(*RANGE_MARKS))
    names = [one.get(qn("w:id")) for one in marks]
    for mark, name in zip(marks, names, strict=True):
        if names.count(name) == 1:
            paragraph.addprevious(mark)
    paragraph.getparent().remove(paragraph)
