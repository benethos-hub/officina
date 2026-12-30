"""The empty paragraphs with which a person keeps the blocks of a text apart."""

from __future__ import annotations

from collections.abc import Iterator
from dataclasses import dataclass
from typing import Final

from docx.oxml import OxmlElement

from word.looks import LOOK, copied
from word.opened import Block, OpenedDocument
from word.texts import Element

# How many places say whether there is a gap between two blocks.
_NEAR: Final = 12


@dataclass(frozen=True)
class _Border:
    """Two blocks that follow each other, with the empty paragraph between them."""

    kinds: tuple[str, str]
    number: int
    gap: Block | None


class Gaps:
    """Knows where a document has an empty paragraph between two blocks."""

    def __init__(self, opened: OpenedDocument) -> None:
        self._borders = list(_borders(opened))

    def between(self, above: str, below: str, near: int) -> Element | None:
        """Return an empty paragraph, when blocks of these kinds have one between them.

        The places that lie nearest say so. Where none is of these kinds, those between
        two plain paragraphs do.
        """
        borders = sorted(self._borders, key=lambda one: abs(one.number - near))
        alike = [one for one in borders if one.kinds == (above, below)]
        if not alike and (above, below) != ("list", "list"):
            alike = [one for one in borders if one.kinds == ("text", "text")]
        alike = alike[:_NEAR]
        gaps = [one.gap for one in alike if one.gap is not None]
        if len(gaps) * 2 <= len(alike):
            return None
        empty = OxmlElement("w:p")
        look = copied(gaps[0].element.find(LOOK))
        if look is not None:
            empty.append(look)
        return empty


def _borders(opened: OpenedDocument) -> Iterator[_Border]:
    above: Block | None = None
    gap: Block | None = None
    for block in opened.blocks:
        if block.kind == "empty":
            gap = block
            continue
        if opened.is_blank(block):
            # The end of a page is no text, and nothing says how far it stands off.
            above = None
            continue
        if above is not None:
            yield _Border((above.kind, block.kind), block.number, gap)
        above, gap = block, None
