"""The styles that new blocks use."""

from __future__ import annotations

from collections.abc import Sequence
from copy import deepcopy

from docx.enum.style import WD_STYLE_TYPE
from docx.oxml.ns import qn

from word.looks import drop, put_in, setting
from word.new_document import new_document
from word.opened import OpenedDocument
from word.texts import FORMAT, Element

# In half points. A heading does not become smaller than that.
_SMALLEST = 20


class NewStyles:
    """Names the styles of a document. One that it lacks is added to it."""

    def __init__(self, opened: OpenedDocument) -> None:
        self._there = opened.document.styles
        self._own = new_document(None, "en").styles
        # What the person who asked should know.
        self.notes: list[str] = []

    def has(self, name: str) -> bool:
        return name in self._there

    def id_of(self, name: str) -> str:
        """Return what a paragraph names the style by."""
        if name in self._there:
            return str(self._there[name].style_id)
        levels = [one for one in range(1, 10) if self.has(f"Heading {one}")]
        if name.startswith("Heading ") and levels:
            new = self._heading(int(name[-1]), levels)
        else:
            new = self._copy(name)
        known = {one.style_id for one in self._there}
        while (own := new.get(qn("w:styleId"))) in known:
            new.set(qn("w:styleId"), f"{own}1")
        self._there.element.append(new)
        return str(own)

    def _copy(self, name: str) -> Element:
        """Return a copy of a style of the program, in the font of the document."""
        new = deepcopy(self._own[name].element)
        drop(new, "next", "link", "basedOn")
        default = self._there.default(WD_STYLE_TYPE.PARAGRAPH)
        if new.get(qn("w:type")) == "paragraph" and default is not None:
            new.find(qn("w:name")).addnext(setting("w:basedOn", default.style_id))
        if not name.startswith("Code"):
            for letters in new.iterchildren(FORMAT):
                drop(letters, "rFonts")
        self.notes.append(f"The document had no style {name}. One was added.")
        return new

    def _heading(self, level: int, levels: Sequence[int]) -> Element:
        """Return a style for a level of headings, made from that of another level."""
        base = min(levels, key=lambda one: (abs(one - level), one))
        new = deepcopy(self._there[f"Heading {base}"].element)
        new.set(qn("w:styleId"), f"Heading{level}")
        new.find(qn("w:name")).set(qn("w:val"), f"heading {level}")
        drop(new, "link", "aliases")
        look = new.get_or_add_pPr()
        drop(look, "numPr", "pageBreakBefore")
        put_in(look, setting("w:outlineLvl", str(level - 1)))
        for size in new.iter(qn("w:sz"), qn("w:szCs")):
            smaller = int(size.get(qn("w:val"))) - 4 * (level - base)
            size.set(qn("w:val"), str(max(smaller, _SMALLEST)))
        self.notes.append(
            f"The document had no style for a heading of level {level}. One was made"
            f" from that of level {base}."
        )
        return new
