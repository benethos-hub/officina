"""The headings of a document as a table of contents takes them."""

from __future__ import annotations

from dataclasses import dataclass
from typing import Final

from docx.oxml.ns import qn

from word.counted import Count
from word.opened import Numbering, OpenedDocument, Styles, level_of, roots_of
from word.reader import FALLBACK, PAGE_BREAK, PARAGRAPH, Reader, value
from word.switches import Switches
from word.texts import FORMAT, Element, Marks, Text

# What a heading can hold and what no entry repeats.
_LEFT_OUT: Final = (PAGE_BREAK, "[footnote ", "[endnote ", "[comment ")
_PLACE_ON_PAGE: Final = qn("w:ptab")
_HIDDEN: Final = qn("w:vanish")


@dataclass(frozen=True)
class Heading:
    """A heading that a table of contents takes."""

    # As its entry has them.
    words: str
    level: int
    # It holds something that is no text, such as a symbol.
    is_odd: bool
    # The number that Word puts in front, up to the words. Empty without one, and
    # ``None`` when the program does not know it.
    number: str | None
    # Headings of one kind have the same style and the same level by hand.
    kind: tuple[str | None, str | None]

    @property
    def is_numbered(self) -> bool:
        return self.number != ""


class Rules:
    """Which paragraphs a table of contents takes, as the document is now."""

    def __init__(self, opened: OpenedDocument, switches: Switches) -> None:
        document = opened.document
        self.paragraphs = [
            one
            for one in opened.body.iter(PARAGRAPH)
            # Word writes a text box twice.
            if next(one.iterancestors(FALLBACK), None) is None
        ]
        # A change can bring new styles, so they are read each time.
        self.styles = Styles(roots_of(document, "styles"))
        numbering = Numbering(roots_of(document, "numbering"), self.styles)
        # The number of each paragraph that has one, also of plain text.
        self.numbers = Count(numbering).numbers(self.paragraphs)
        self._switches = switches
        self._named = {
            self.styles.id_of(name): level for name, level in switches.styles
        }

    def headings(self) -> dict[Element, Heading]:
        """Return the headings in their order, also those in tables and boxes."""
        found = {}
        for paragraph in self.paragraphs:
            level = self._level(paragraph)
            if level is None:
                continue
            words, is_odd = words_of(paragraph)
            if words or is_odd:
                found[paragraph] = Heading(
                    words,
                    level,
                    is_odd,
                    self.numbers.get(paragraph, ""),
                    (_style(paragraph), _by_hand(paragraph)),
                )
        return found

    def _level(self, paragraph: Element) -> int | None:
        """Return the level that the table gives to a paragraph, or ``None``."""
        style, switches = _style(paragraph), self._switches
        if style is not None and style in self._named:
            return self._named[style]
        level = level_of(self.styles.sources(paragraph)[1:])
        if level is None and switches.by_hand:
            level = level_of([paragraph])
        return level if level in switches.levels else None


def words_of(paragraph: Element) -> tuple[str, bool]:
    """Return the words that an entry has for a heading.

    Behind them stands whether the heading holds something that is no text.
    """
    marks = Marks()
    text: Text = Reader(marks, {}).text(paragraph, "")
    words, is_odd = "", False
    for piece in text.pieces:
        if piece.element.tag == _PLACE_ON_PAGE or _is_hidden(piece.run):
            continue
        if not piece.is_mark:
            words += piece.text.replace("\n", " ")
        elif not marks.shown(piece.text).startswith(_LEFT_OUT):
            is_odd = True
    return words.strip(" "), is_odd


def _is_hidden(run: Element) -> bool:
    look = run.find(FORMAT)
    hidden = None if look is None else look.find(_HIDDEN)
    return hidden is not None and hidden.get(qn("w:val")) not in ("0", "false", "off")


def _style(paragraph: Element) -> str | None:
    return value([paragraph], "w:pPr/w:pStyle")


def _by_hand(paragraph: Element) -> str | None:
    return value([paragraph], "w:pPr/w:outlineLvl")
