"""The lists that the program makes. Word counts them by rules in a part of the file."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import dataclass

from docx.document import Document as WordDocument
from docx.oxml import parse_xml
from docx.oxml.ns import nsdecls, qn

DEEPEST_LIST = 3


@dataclass
class OpenList:
    """A list whose items still come."""

    indent: int
    numbered: bool
    # Its number among the lists of the document, which Word counts by.
    number: int


class Lists:
    """Counts the lists of a document. Word knows a list by its number."""

    def __init__(self, document: WordDocument) -> None:
        self._all = document.part.numbering_part.element
        self._signs = self._kind([("bullet", sign) for sign in "•–•"])
        self._numbers = self._kind(
            [("decimal", "%1."), ("lowerLetter", "%2."), ("lowerRoman", "%3.")]
        )
        self._bullets = self._all.add_num(self._signs).numId

    def begin(self, level: int, first: int | None) -> int:
        """Return the number of a new list. A numbered one begins with ``first``."""
        if first is None:
            return self._bullets
        new = self._all.add_num(self._numbers)
        new.add_lvlOverride(ilvl=level).add_startOverride(first)
        return new.numId

    def _kind(self, levels: Sequence[tuple[str, str]]) -> int:
        known = self._all.findall(qn("w:abstractNum"))
        number = 1 + max(
            (int(one.get(qn("w:abstractNumId"))) for one in known), default=0
        )
        inside = "".join(
            f'<w:lvl w:ilvl="{level}"><w:start w:val="1"/><w:numFmt w:val="{form}"/>'
            f'<w:lvlText w:val="{text}"/><w:lvlJc w:val="left"/><w:pPr>'
            f'<w:ind w:left="{425 * (level + 1)}" w:hanging="340"/></w:pPr></w:lvl>'
            for level, (form, text) in enumerate(levels)
        )
        kind = parse_xml(
            f'<w:abstractNum {nsdecls("w")} w:abstractNumId="{number}">'
            f'<w:multiLevelType w:val="hybridMultilevel"/>{inside}</w:abstractNum>'
        )
        # Word reads the kinds before the lists that name them.
        first = self._all.find(qn("w:num"))
        if first is None:
            self._all.append(kind)
        else:
            first.addprevious(kind)
        return number
