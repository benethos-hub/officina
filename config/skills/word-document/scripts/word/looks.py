"""How a paragraph and its letters look: the settings that the file has for them."""

from __future__ import annotations

from copy import deepcopy
from dataclasses import dataclass
from typing import Final

from docx.oxml import OxmlElement
from docx.oxml.ns import qn
from lxml import etree

from word.texts import FORMAT, Element, Text

LOOK: Final = qn("w:pPr")
CELL_LOOK: Final = qn("w:tcPr")
ROW_LOOK: Final = qn("w:trPr")
TABLE_LOOK: Final = qn("w:tblPr")
# Where a row looks other than its table. Word also writes there what is the same.
OWN_LOOK: Final = qn("w:tblPrEx")

# The form of the file wants the settings in this order.
_ORDER: Final = {
    LOOK: (
        "pStyle keepNext keepLines pageBreakBefore framePr widowControl numPr"
        " suppressLineNumbers pBdr shd tabs suppressAutoHyphens kinsoku wordWrap"
        " overflowPunct topLinePunct autoSpaceDE autoSpaceDN bidi adjustRightInd"
        " snapToGrid spacing ind contextualSpacing mirrorIndents suppressOverlap jc"
        " textDirection textAlignment textboxTightWrap outlineLvl divId cnfStyle rPr"
        " sectPr pPrChange"
    ).split(),
    FORMAT: (
        "rStyle rFonts b bCs i iCs caps smallCaps strike dstrike outline shadow emboss"
        " imprint noProof snapToGrid vanish webHidden color spacing w kern position sz"
        " szCs highlight u effect bdr shd fitText vertAlign rtl cs em lang"
        " eastAsianLayout specVanish oMath"
    ).split(),
    CELL_LOOK: (
        "cnfStyle tcW gridSpan hMerge vMerge tcBorders shd noWrap tcMar textDirection"
        " tcFitText vAlign hideMark headers cellIns cellDel cellMerge tcPrChange"
    ).split(),
}
# What belongs to one place alone and not to its look.
_OF_ONE: Final = {
    LOOK: "sectPr pPrChange framePr pageBreakBefore cnfStyle divId",
    FORMAT: "rPrChange highlight ins del moveFrom moveTo",
    CELL_LOOK: "cnfStyle gridSpan hMerge vMerge cellIns cellDel cellMerge tcPrChange",
    ROW_LOOK: "cnfStyle ins del trPrChange gridBefore gridAfter wBefore wAfter",
    OWN_LOOK: "tblPrExChange",
    TABLE_LOOK: "tblpPr tblOverlap tblCaption tblDescription tblPrChange",
}


@dataclass(frozen=True)
class Look:
    """How a paragraph looks, and how its letters do."""

    paragraph: Element | None = None
    letters: Element | None = None

    @property
    def key(self) -> tuple[bytes, ...]:
        """Return what tells this look from another one."""
        parts = (self.paragraph, self.letters)
        return tuple(
            b"" if one is None else etree.tostring(one, method="c14n") for one in parts
        )

    def without(self, *names: str) -> Look:
        """Return the same look without some settings of the paragraph."""
        if self.paragraph is None:
            return self
        paragraph = deepcopy(self.paragraph)
        drop(paragraph, *names)
        return Look(paragraph, self.letters)


def look_of(text: Text, *keeps: str) -> Look:
    """Return the look of a paragraph that is there."""
    return Look(copied(text.element.find(LOOK), *keeps), copied(text.format()))


def copied(look: Element | None, *keeps: str) -> Element | None:
    """Copy settings, but none that belongs to one place alone.

    ``keeps`` names those that are wanted all the same.
    """
    if look is None:
        return None
    new = deepcopy(look)
    for one in (new, *new.findall(FORMAT)):
        names = _OF_ONE.get(one.tag, "").split()
        drop(one, *(name for name in names if name not in keeps))
    return new


def drop(look: Element, *names: str) -> None:
    for name in names:
        for part in look.findall(qn(f"w:{name}")):
            look.remove(part)


def put_in(look: Element, *parts: Element) -> None:
    """Put settings into a look, each in the place of one of its name."""
    for part in parts:
        for old in look.findall(part.tag):
            look.remove(old)
        look.append(part)
    if look.tag in _ORDER:
        order = {qn(f"w:{name}"): at for at, name in enumerate(_ORDER[look.tag])}
        look[:] = sorted(look, key=lambda one: order.get(one.tag, len(order)))


def setting(name: str, value: str | None = None, **more: str) -> Element:
    """Make a setting with its value, or with values that have names of their own."""
    one = OxmlElement(name)
    for key, text in {"val": value, **more}.items():
        if text is not None:
            one.set(qn(f"w:{key}"), text)
    return one


def look_with(*parts: Element) -> Element:
    """Make the look of a paragraph from its settings."""
    look = OxmlElement("w:pPr")
    put_in(look, *parts)
    return look
