"""New entries for a table of contents, and the names of the places they point to."""

from __future__ import annotations

from collections.abc import Mapping, Sequence
from typing import Final

from docx.oxml.ns import qn

from word.block_order import RANGE_MARKS
from word.entries import Entry, put_first
from word.headings import Heading
from word.looks import LOOK
from word.opened import OpenedDocument, Styles
from word.places import short
from word.texts import Element

BOOKMARK: Final = qn("w:bookmarkStart")
_NAME: Final = "_Toc"
# Word begins with such a number when there is none yet.
_FIRST_NAME: Final = 100_000_000


class LeaveAloneError(Exception):
    """The program does not know for sure what belongs into a table of contents."""

    def __init__(self, why: str, what: str = "a heading changed") -> None:
        super().__init__(why)
        self.what = what


class Names:
    """Gives names to the places of new headings, as Word does."""

    def __init__(self, opened: OpenedDocument) -> None:
        self._given: dict[Element, str] = {}
        self._marked: set[Element] = set()
        roots = [opened.document.element, *opened.notes.values()]
        roots += [
            one.target_part.element
            for one in opened.document.part.rels.values()
            if not one.is_external and hasattr(one.target_part, "element")
        ]
        names, numbers = [_FIRST_NAME], [-1]
        for root in roots:
            for one in root.iter(*RANGE_MARKS):
                name = one.get(qn("w:name")) or ""
                names += _number_in(name.removeprefix(_NAME)) * name.startswith(_NAME)
                numbers += _number_in(one.get(qn("w:id")) or "")
        self._last_name, self._last_number = max(names), max(numbers)

    def of(self, heading: Element) -> str:
        """Return the name of a heading that has no entry yet."""
        if heading not in self._given:
            self._last_name += 1
            self._given[heading] = f"{_NAME}{self._last_name}"
        return self._given[heading]

    def mark(self, heading: Element) -> None:
        """Put the marks around the text of a heading, once."""
        if heading in self._marked:
            return
        self._marked.add(heading)
        self._last_number += 1
        number = str(self._last_number)
        begin = heading.makeelement(BOOKMARK, {})
        begin.set(qn("w:id"), number)
        begin.set(qn("w:name"), self.of(heading))
        end = heading.makeelement(qn("w:bookmarkEnd"), {})
        end.set(qn("w:id"), number)
        put_first(heading, [begin])
        heading.append(end)


class Dressing:
    """Makes the new entries of a table from those that it has."""

    def __init__(
        self,
        entries: Sequence[Entry],
        headings: Mapping[Element, Heading],
        styles: Styles,
        names: Names,
    ) -> None:
        self._entries, self._headings = entries, headings
        self._styles, self._names = styles, names

    def entry(self, heading: Heading, page: str, place: Element, at: int) -> Entry:
        """Return an entry for a heading. It is to stand at a place in the table."""
        refuse_odd(heading)
        number = heading.number or ""
        sound = [one for one in self._entries if self._can_be_model(one, heading)]
        sound.sort(key=lambda one: abs(self._entries.index(one) - at))
        if not sound:
            raise LeaveAloneError("no entry in it could be the model for a new one")
        # What the entry of a heading of the same kind looks like, this one does too.
        kinds = self._headings
        same = [one for one in sound if kinds[one.heading].kind == heading.kind]
        style = same[0].style if same else self._style(heading.level)
        model = next((one for one in [*same, *sound] if one.style == style), sound[0])
        name = self._names.of(place)
        made = model.copy_for(number, heading.words, page, name, style)
        if number and style != model.style:
            self._move_tab(made, model.style, style)
        return made

    def _can_be_model(self, entry: Entry, heading: Heading) -> bool:
        number = heading.number or ""
        return (
            entry.is_sound
            and entry.words.count("\t") == heading.words.count("\t")
            and bool(entry.number) == bool(number)
            and _behind(entry.number) == _behind(number)
        )

    def _style(self, level: int) -> str:
        style = self._styles.id_of(f"toc {level}")
        if style is None:
            raise LeaveAloneError(
                f"it has no entry of level {level}, and the document has no style for"
                " one"
            )
        return style

    def _move_tab(self, entry: Entry, old: str | None, new: str | None) -> None:
        """Move the place behind the number as far as Word does on another level."""
        tabs = entry.paragraph.find(f"{LOOK}/{qn('w:tabs')}")
        first = None if tabs is None or not len(tabs) else tabs[0]
        if first is not None and first.get(qn("w:val")) == "left":
            further = 2 * (self._indent(new) - self._indent(old))
            place = int(first.get(qn("w:pos"))) + further
            first.set(qn("w:pos"), str(max(place, 0)))

    def _indent(self, style: str | None) -> int:
        about = self._styles.one(style)
        found = None if about is None else about.find(f"{LOOK}/{qn('w:ind')}")
        return 0 if found is None else int(found.get(qn("w:left")) or "0")


def refuse_odd(heading: Heading) -> None:
    if heading.is_odd:
        raise LeaveAloneError(
            f'the heading "{short(heading.words, 60)}" holds something that is no text'
        )


def _behind(number: str) -> str:
    """Return what stands between a number and the words."""
    return number[len(number.rstrip("\t ")) :]


def _number_in(text: str) -> list[int]:
    return [int(text)] if text.isascii() and text.isdigit() else []
