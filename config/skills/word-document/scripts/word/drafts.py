"""A text in Markdown as blocks, before they come into a document that exists."""

from __future__ import annotations

from dataclasses import dataclass
from pathlib import Path

from docx.oxml.ns import qn
from docx.shared import Length

from word.markdown_blocks import CannotMakeError, Maker, Outline
from word.new_document import new_document
from word.opened import SECTION, Block
from word.reader import TABLE, value
from word.texts import TEXT, CannotChangeError, Element


@dataclass(frozen=True)
class Item:
    """An item of a list in a draft."""

    # The number of its list there.
    list: str
    level: int
    # What the list begins to count with. A list without numbers has nothing.
    begins: int | None

    @property
    def is_numbered(self) -> bool:
        return self.begins is not None

    @property
    def key(self) -> tuple[str, int]:
        """Name its level of its list. All items with a dot are in one list."""
        return self.list, self.level


class Draft:
    """The blocks of a text in Markdown, in a document that the program makes.

    Nothing of the document that changes is touched yet. When the text goes on from an
    item there, that one is ``beside``, and the levels of the draft count from its own.
    """

    def __init__(
        self, text: str, folder: Path, width: Length, beside: Block | None = None
    ) -> None:
        self.document, self.beside = new_document(None, "en"), beside
        in_list = None if beside is None else beside.is_numbered
        maker = Maker(
            self.document, text, folder, width, is_whole=False, in_list=in_list
        )
        try:
            maker.make()
        except CannotMakeError as error:
            raise CannotChangeError(str(error)) from None
        self.outline: Outline = maker.outline
        body = self.document.element.body
        self.blocks: list[Element] = [one for one in body if one.tag != SECTION]
        if not self.blocks:
            raise CannotChangeError("The text to add is empty.")
        rules = self.document.part.numbering_part.element
        self._rules = {
            one.get(qn("w:numId")): one for one in rules.iterchildren(qn("w:num"))
        }

    def kind(self, block: Element) -> str:
        """Return what a block is, in the words for those of a document."""
        if block.tag == TABLE:
            return "table"
        if next(block.iter(TEXT, qn("w:drawing")), None) is None:
            return "empty"
        style = self.style(block)
        if style.startswith("Heading"):
            return "heading"
        return {"ListParagraph": "list", "Caption": "caption"}.get(style, "text")

    def style(self, block: Element) -> str:
        return value([block], "w:pPr/w:pStyle") or ""

    def item(self, block: Element) -> Item | None:
        """Return what a paragraph is as an item, or ``None`` when it is none."""
        number = value([block], "w:pPr/w:numPr/w:numId")
        if number is None:
            return None
        level = int(value([block], "w:pPr/w:numPr/w:ilvl") or "0")
        begins = value([self._rules[number]], "w:lvlOverride/w:startOverride")
        return Item(number, level, None if begins is None else int(begins))

    def is_in_list(self, block: Element) -> bool:
        """Say whether a block is an item or goes on with the text of one."""
        return self.style(block) == "ListParagraph"
