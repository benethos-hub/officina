"""The lists that new items belong to: those of the document, or new ones."""

from __future__ import annotations

from copy import deepcopy
from itertools import takewhile
from typing import Final

from docx.enum.style import WD_STYLE_TYPE
from docx.opc.constants import CONTENT_TYPE, RELATIONSHIP_TYPE
from docx.opc.packuri import PackURI
from docx.oxml import OxmlElement, parse_xml
from docx.oxml.ns import nsdecls, qn
from docx.parts.numbering import NumberingPart

from word.drafts import Draft, Item
from word.lists import Lists
from word.looks import LOOK, Look, look_of, look_with, put_in, setting
from word.opened import Block, OpenedDocument
from word.reader import value
from word.texts import Element

_NUMBER: Final = qn("w:numPr")
_INDENT: Final = qn("w:ind")
_OF_ITEMS: Final = "List Paragraph"
# How far the items stand in for each level, in a list with the rules of the program.
_STEP: Final = 425
_DEEPEST: Final = 8


class NewLists:
    """Gives the items of a draft their place in the lists of a document."""

    def __init__(self, opened: OpenedDocument) -> None:
        self._opened = opened
        self._own: Lists | None = None
        self._after = 0
        # The item that the new ones shall look like.
        self._like: Block | None = None
        # For each level of a list of the draft the number of its list in the document.
        self._numbers: dict[tuple[str, int], str] = {}
        # The items of the document that lists of the draft go on from.
        self._beside: dict[tuple[str, int], Block] = {}
        # How much deeper an item lies in the document than in the draft.
        self._deeper: dict[Element, int] = {}
        # Where the text of the newest item begins.
        self._left = _STEP

    def join(self, draft: Draft, after: int, like: Block | None) -> None:
        """Find out which items of a draft go on with a list of the document."""
        self._after, self._left = after, _STEP
        self._like = like if like is not None and like.kind == "list" else None
        self._numbers, self._beside, self._deeper = {}, {}, {}
        if draft.beside is not None:
            self._go_on_from(draft.beside, draft)
        blocks = self._opened.blocks
        if after < len(blocks) and blocks[after].kind == "list":
            self._lead_to(blocks[after], draft)

    def _go_on_from(self, beside: Block, draft: Draft) -> None:
        """Let the first items of a draft go on from an item in front of them."""
        deeper = beside.level - 1
        self._indent(beside, deeper)
        items = list(takewhile(draft.is_in_list, draft.blocks))
        self._deeper = dict.fromkeys(items, deeper)
        for item in filter(None, map(draft.item, items)):
            if item.level == 0 and item.is_numbered != beside.is_numbered:
                # A list of the other kind takes its place.
                break
            # Word begins to count anew by itself below each item.
            if item.begins in (None, 1):
                self._join(item, beside, item.level + deeper)

    def _lead_to(self, behind: Block, draft: Draft) -> None:
        """Let the last items of a draft be in the list of an item behind them."""
        items = list(takewhile(draft.is_in_list, reversed(draft.blocks)))
        found = (one for one in map(draft.item, items) if one and one.level == 0)
        item, deeper = next(found, None), behind.level - 1
        if item is None or item.is_numbered != behind.is_numbered:
            return
        if self._deeper.get(items[0], self._without(deeper)) == deeper:
            self._deeper |= dict.fromkeys(items, deeper)
            self._join(item, behind, deeper)

    def _join(self, item: Item, beside: Block, level: int) -> None:
        number, _ = self._opened.numbering.of(beside.element) or ("", 0)
        if self._fits(number, level, item):
            self._numbers.setdefault(item.key, number)
            if beside.level == level + 1:
                self._beside.setdefault(item.key, beside)

    def _without(self, deeper: int = 0) -> int:
        """Return how deep a list lies that goes on with no other one."""
        return deeper if self._like is None else self._like.level - 1

    def _fits(self, number: str, level: int, item: Item) -> bool:
        """Say whether a list has a level that is counted as an item wants it."""
        form = self._opened.numbering.form(number, level)
        return form is not None and (form != "bullet") == item.is_numbered

    def look(self, block: Element, item: Item, text: Look) -> Look:
        """Return the look of an item, with its place in a list.

        It takes after the item that it shall look like, that it goes on from, or that
        is the nearest one of its kind. When there is none, or when the list of that one
        has no such level, it gets a list with the rules of the program.
        """
        level = min(item.level + self._deeper.get(block, self._without()), _DEEPEST)
        like = self._alike(item, level)
        number = None if like is None else self._number(like, item, level)
        if like is None or number is None:
            self._left = _STEP * (level + 1)
            place = _place(self._own_number(item, level), level)
            return _with(self._own_look(like, text).without("ind"), place)
        look = look_of(like.texts[0])
        if like.level != level + 1:
            look = look.without("ind")
        indent = self._indent(like, level)
        if self._opened.numbering.of(like.element) == (number, level):
            return look
        return _with(look, _place(number, level), *indent)

    def _own_look(self, like: Block | None, text: Look) -> Look:
        """Return the look of an item in a list with the rules of the program.

        It is that of an item of its kind, or of one of the other kind that a person
        marked by hand. When there is neither, it is that of the ``text`` around, in the
        style that Word has for an item.
        """
        other = like or self._opened.nearest(self._after, _is_marked_by_hand)
        if other is not None:
            return look_of(other.texts[0])
        styles = self._opened.document.styles
        plain = styles.default(WD_STYLE_TYPE.PARAGRAPH)
        of_text = value([] if text.paragraph is None else [text.paragraph], "w:pStyle")
        if _OF_ITEMS in styles and of_text in (None, plain and plain.style_id):
            return _with(text, setting("w:pStyle", styles[_OF_ITEMS].style_id))
        return text

    def look_below(self, text: Look) -> Look:
        """Return the look of a paragraph that goes on with the text of an item."""
        indent = setting("w:ind", left=str(self._left))
        return _with(text.without("ind", "numPr"), indent)

    def _alike(self, item: Item, level: int) -> Block | None:
        """Return the item that a new one takes after, or ``None``."""

        def is_alike(block: Block) -> bool:
            return block.kind == "list" and block.is_numbered == item.is_numbered

        def is_as_deep(block: Block) -> bool:
            return is_alike(block) and block.level == level + 1

        if self._like is not None and item.level == 0 and is_alike(self._like):
            return self._like
        nearest, near = self._opened.nearest, self._after
        there = self._beside.get(item.key) or nearest(near, is_as_deep)
        return there or nearest(near, is_alike)

    def _number(self, like: Block, item: Item, level: int) -> str | None:
        """Return the number of a list like that of a block, or ``None``."""
        if item.key in self._numbers:
            return self._numbers[item.key]
        numbering = self._opened.numbering
        number, _ = numbering.of(like.element) or ("", 0)
        kind = numbering.kind(number)
        if kind is None or not self._fits(number, level, item):
            return None
        if item.begins is not None:
            new = self._rules().add_num(int(kind))
            new.add_lvlOverride(ilvl=level).add_startOverride(item.begins)
            number = str(new.numId)
        self._numbers[item.key] = number
        return number

    def _own_number(self, item: Item, level: int) -> str:
        if item.key not in self._numbers:
            if self._own is None:
                self._rules()
                self._own = Lists(self._opened.document)
            self._numbers[item.key] = str(self._own.begin(level, item.begins))
        return self._numbers[item.key]

    def _indent(self, like: Block, level: int) -> list[Element]:
        """Note where the text of an item begins that is like another one.

        Return what the item has to be told of it. The list of a style stands where the
        style says, and any other list where its own rule says.
        """
        numbering, styles = self._opened.numbering, self._opened.styles
        number, _ = numbering.of(like.element) or ("", 0)
        rule = numbering.rule(number, level)
        of_rule = None if rule is None else rule.find(f"{LOOK}/{_INDENT}")
        own, *others = styles.sources(like.element)
        if like.level != level + 1:
            own, others = OxmlElement("w:p"), []
        found = (one.find(f"{LOOK}/{_INDENT}") for one in others)
        of_style = next((one for one in found if one is not None), None)
        if own.find(f"{LOOK}/{_NUMBER}") is not None and of_rule is not None:
            of_style = None
        of_item = own.find(f"{LOOK}/{_INDENT}")
        ways = (one for one in (of_item, of_style, of_rule) if one is not None)
        used = next(ways, None)
        if used is not None:
            left = used.get(qn("w:left")) or used.get(qn("w:start")) or "0"
            self._left = int(float(left))
        is_told = of_item is None and of_style is not None
        return [deepcopy(of_style)] if is_told else []

    def _rules(self) -> Element:
        """Return the rules for lists. A document without a list has none yet."""
        part = self._opened.document.part
        try:
            rules = part.part_related_by(RELATIONSHIP_TYPE.NUMBERING)
        except KeyError:
            rules = NumberingPart(
                PackURI("/word/numbering.xml"),
                CONTENT_TYPE.WML_NUMBERING,
                parse_xml(f"<w:numbering {nsdecls('w')}/>"),
                part.package,
            )
            part.relate_to(rules, RELATIONSHIP_TYPE.NUMBERING)
        return rules.element


def _is_marked_by_hand(block: Block) -> bool:
    """Say whether a block is an item by itself and not through its style."""
    marked = block.element.find(f"{LOOK}/{_NUMBER}")
    return block.kind == "list" and marked is not None


def _place(number: str, level: int) -> Element:
    place = OxmlElement("w:numPr")
    place.append(setting("w:ilvl", str(level)))
    place.append(setting("w:numId", number))
    return place


def _with(look: Look, *parts: Element) -> Look:
    if look.paragraph is None:
        return Look(look_with(*parts), look.letters)
    paragraph = deepcopy(look.paragraph)
    put_in(paragraph, *parts)
    return Look(paragraph, look.letters)
