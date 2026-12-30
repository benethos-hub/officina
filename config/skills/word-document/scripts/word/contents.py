"""The tables of contents of a document go along with its headings.

Only Word can count the pages. The rest of an entry repeats its heading, so the program
brings the entries in line with the headings that a change touched. It leaves every
other entry as it is, and a whole table when it is not sure what belongs there.
"""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from dataclasses import dataclass, field
from typing import Any, Final

from docx.oxml.ns import qn

from word.block_order import RANGE_MARKS
from word.entries import Entry, Signs, cut_out, fields_in, leave, put_first
from word.headings import Heading, Rules
from word.looks import LOOK
from word.new_entries import (
    BOOKMARK,
    Dressing,
    LeaveAloneError,
    Names,
    refuse_odd,
)
from word.opened import CONTENTS, SECTION, OpenedDocument
from word.places import MOST_PLACES, short
from word.reader import BOX, PARAGRAPH, TABLE
from word.switches import Switches, switches_of
from word.texts import CannotChangeError, Element

# What somebody changed while Word recorded it.
_RECORDED: Final = tuple(map(qn, ("w:ins", "w:del", "w:moveFrom", "w:moveTo")))
_BY_WORD: Final = "a person marks the whole text and presses F9"
_PAGES: Final = f"Word counts them when {_BY_WORD}."


@dataclass
class _Steps:
    """What happens to one table. Nothing of it is done before all of it is known."""

    # The entries in their new order, with those that go.
    order: list[Entry]
    gone: list[Entry] = field(default_factory=list)
    # The new entries, each with the paragraph of its heading.
    new: dict[Entry, Element] = field(default_factory=dict)
    said: list[str] = field(default_factory=list)

    @property
    def left(self) -> list[Entry]:
        return [one for one in self.order if one not in self.gone]


class _Table:
    """One table of contents: its field, its entries and the headings it takes."""

    def __init__(
        self, opened: OpenedDocument, signs: Signs, switches: Switches
    ) -> None:
        self._opened, self.signs, self.switches = opened, signs, switches
        self.entries: list[Entry] = []
        rules = Rules(opened, switches)
        # The headings, and the number of each paragraph that has one.
        self.headings, self.numbers = rules.headings(), rules.numbers
        self.first = next(signs.head[0].iterancestors(PARAGRAPH))
        # Why the program leaves it alone whatever changes, or an empty text.
        self.why = self._read()

    def _read(self) -> str:
        """Read the entries. Return why the program leaves the table alone."""
        end, first = self.signs.end, self.first
        last = None if end is None else next(end.iterancestors(PARAGRAPH), None)
        if next(first.iterancestors(TABLE, BOX), None) is not None:
            return "it stands in a cell of a table or in a text box"
        if last is None or last.getparent() is not first.getparent():
            return "its lines do not stand one below the other"
        parent = first.getparent()
        lines = parent[parent.index(first) : parent.index(last) + 1]
        if any(one.tag not in (PARAGRAPH, *RANGE_MARKS) for one in lines):
            return "something else than lines stands in it"
        paragraphs = [one for one in lines if one.tag == PARAGRAPH]
        entries = [Entry(one) for one in paragraphs]
        self.entries = [one for one in entries if not one.is_blank]
        self._find_headings()
        for wrong, why in (
            (self.switches.unknown, f"its field says {self.switches.unknown}"),
            (self.switches.from_fields, "it takes entries out of the text"),
            (
                any(next(one.iter(*_RECORDED), None) is not None for one in paragraphs),
                "it holds changes that nobody has accepted yet",
            ),
            (
                any(one.find(f"{LOOK}/{SECTION}") is not None for one in paragraphs),
                "a section of pages ends in it",
            ),
            (not self.entries, "it has no entries"),
            (
                any(not one.pointer or not one.end for one in self.entries),
                "one of its lines does not say which heading and which page it means",
            ),
        ):
            if wrong:
                return why
        return ""

    def _find_headings(self) -> None:
        places = _places_of_bookmarks(self._opened.body)
        for one in self.entries:
            one.heading = places.get(one.pointer or "")
            heading = self.headings.get(one.heading)
            one.find(
                "" if heading is None else heading.words,
                is_numbered=heading is not None and heading.is_numbered,
            )

    def is_there(self) -> bool:
        return self._opened.body in self.first.iterancestors()

    # What a change asks for.

    def steps(self, names: Names) -> _Steps | None:
        """Return what happens to the table, or ``None`` when it stays as it is.

        Raise ``LeaveAloneError`` when a heading changed and the table cannot follow.
        """
        rules = Rules(self._opened, self.switches)
        now, there = rules.headings(), set(self._opened.body.iter(PARAGRAPH))
        entries = self._entries_by_heading()
        steps = _Steps(list(self.entries))
        steps.gone = [
            one
            for one in self.entries
            if one.heading is not None
            and (one.heading not in there or one.heading in self.headings)
            and one.heading not in now
        ]
        new = [one for one in now if one not in self.headings]
        other = [
            one
            for one, heading in now.items()
            if one in self.headings and self.headings[one].words != heading.words
        ]
        moved = self._moved(steps, rules.numbers)
        if not (steps.gone or new or other or moved):
            return None
        if self.why:
            raise LeaveAloneError(self.why)
        if moved or any(now[one].is_numbered for one in new):
            self._refuse_other_numbers(now)
        for entry in moved:
            entry.renumber(rules.numbers[entry.heading] or "")
        for one in other:
            self._reword(steps, entries.get(one, []), now[one])
        dressing = Dressing(self.entries, self.headings, rules.styles, names)
        self._add(steps, now, new, dressing)
        if not steps.left:
            raise LeaveAloneError("no entry would be left in it")
        removed = [f'"{short(one.words, 60)}"' for one in steps.gone]
        steps.said += [f"removed {one}" for one in removed]
        if moved:
            many = f"{len(moved)} numbers" if moved[1:] else "one number"
            steps.said.append(f"{many} moved")
        return steps

    def _moved(self, steps: _Steps, now: dict[Element, str | None]) -> list[Entry]:
        """Return the entries whose number is another one after the changes."""
        left = [one for one in steps.left if one.heading is not None]
        old = {one: self.numbers.get(one.heading, "") for one in left}
        if None in old.values() and list(self.numbers) != list(now):
            raise LeaveAloneError(
                "Word numbers them in a way that the program does not count",
                "the numbers of the headings can have changed",
            )
        moved = [one for one in left if now.get(one.heading, "") != old[one]]
        if any(one.heading not in self.headings for one in moved):
            raise LeaveAloneError("one of its lines means no heading")
        return moved

    def _refuse_other_numbers(self, now: dict[Element, Heading]) -> None:
        """Count only when that gives the numbers that Word wrote."""
        known = [one for one in self.entries if one.heading in self.headings]
        if any(one.number != self.headings[one.heading].number for one in known) or any(
            one.number is None for one in now.values()
        ):
            raise LeaveAloneError("a plain count does not give the numbers in it")

    def _entries_by_heading(self) -> dict[Element, list[Entry]]:
        found: dict[Element, list[Entry]] = {}
        for one in self.entries:
            if one.heading is not None:
                found.setdefault(one.heading, []).append(one)
        return found

    def _reword(self, steps: _Steps, entries: Sequence[Entry], new: Heading) -> None:
        if not entries:
            steps.said.append(f'"{short(new.words, 60)}" had no entry and gets none')
        for one in entries:
            refuse_odd(new)
            before = one.words
            if before.count("\t") != new.words.count("\t"):
                raise LeaveAloneError(f'"{short(new.words, 60)}" holds a tab')
            try:
                one.reword(new.words)
            except CannotChangeError:
                why = f'the entry "{short(before, 60)}" holds something that is no text'
                raise LeaveAloneError(why) from None
            if one.words != before:
                steps.said.append(
                    f'"{short(before, 60)}" is "{short(new.words, 60)}" now'
                )

    def _add(
        self,
        steps: _Steps,
        now: dict[Element, Heading],
        new: Sequence[Element],
        dressing: Dressing,
    ) -> None:
        """Put an entry for each new heading behind that of the heading in front."""
        entries, added = self._entries_by_heading(), set(new)
        front: Entry | None = None
        waiting = list(now)
        for place, heading in now.items():
            waiting.remove(place)
            if place in entries:
                front = entries[place][-1]
            if place not in added:
                continue
            behind = next((entries[one][0] for one in waiting if one in entries), None)
            at = 0 if behind is None else steps.order.index(behind)
            at = at if front is None else steps.order.index(front) + 1
            beside = front or behind
            page = "" if beside is None else beside.page
            made = dressing.entry(heading, page, place, at)
            made.heading = place
            steps.order.insert(at, made)
            steps.new[made] = place
            where = "" if beside is None else f" {'behind' if front else 'in front of'}"
            where += "" if beside is None else f' "{short(beside.words, 60)}"'
            steps.said.append(f'added "{short(heading.words, 60)}"{where}')
            front = made

    def carry_out(self, steps: _Steps, names: Names) -> set[Element]:
        """Change the table. Return the lines that are not the same after that."""
        touched = {one.paragraph for one in steps.left if one.edits}
        left, last = steps.left, self.entries[-1].paragraph
        end = self.signs.end
        has_end = last in end.iterancestors() if end is not None else False
        front: Entry | None = None
        for one in steps.order:
            if one in steps.new:
                if front is None:
                    self.entries[0].paragraph.addprevious(one.paragraph)
                else:
                    front.paragraph.addnext(one.paragraph)
                names.mark(steps.new[one])
            front = one
        for one in steps.order:
            if one.edits:
                one.text.change(one.edits)
        if self.first is self.entries[0].paragraph is not left[0].paragraph:
            put_first(left[0].paragraph, cut_out(self.signs.head))
            touched |= {self.first, left[0].paragraph}
        if has_end and last is not left[-1].paragraph:
            left[-1].paragraph.extend(cut_out([end]))
            touched |= {last, left[-1].paragraph}
        for one in steps.gone:
            leave(one.paragraph)
        return touched

    def lines(self) -> list[tuple[str, str, int | None]]:
        """Return the entries as they are in the file, each with its heading."""
        paragraphs = {
            one: at for at, one in enumerate(self._opened.body.iter(PARAGRAPH))
        }
        return [
            (one.text.raw, one.style or "", paragraphs.get(one.heading))
            for one in self.entries
        ]


class Contents:
    """All tables of contents of a document, read before anything changes."""

    def __init__(self, opened: OpenedDocument) -> None:
        self._opened = opened
        self._tables = list(_tables_in(opened))
        self._numbers = {block.element: block.number for block in opened.blocks}
        # What the changes did: the lines that are not the same, the blocks that went,
        # and what a line says now.
        self.touched: set[Element] = set()
        self.gone: set[int] = set()
        self.texts: dict[Element, str] = {}
        self._after: list[list[tuple[str, str, int | None]]] = []

    def remarks(self) -> Iterator[str]:
        """Say what the program does for the tables, before anything changes."""
        for one in self._tables:
            name = self._name(one)
            if one.why:
                yield (
                    f"The document has {name}. The program leaves it alone, because"
                    f" {one.why}. Word brings it up to date when {_BY_WORD}."
                )
            else:
                yield (
                    f"The document has {name}. The program brings its entries along"
                    " when you change, add or remove a heading. Set none by hand. The"
                    f" pages in it stay, and {_PAGES}"
                )

    def bring_along(self) -> list[str]:
        """Bring the tables in line with the headings. Return what was done."""
        said, names = [], Names(self._opened)
        for table in [one for one in self._tables if one.is_there()]:
            name = self._name(table, "The")
            try:
                steps = table.steps(names)
            except LeaveAloneError as error:
                for one in table.entries:
                    one.edits = []
                said.append(
                    f"{name} stays as it was, although {error.what}: {error}. Word"
                    f" brings it up to date when {_BY_WORD}."
                )
                steps = None
            else:
                done = "" if steps is None else f"{name}: {_listed(steps.said)}. "
                pages = f"The pages in {'it' if steps else name.lower()}"
                said.append(f"{done}{pages} are those from before. {_PAGES}")
            if steps is not None:
                self._carry_out(table, steps, names)
        self._after = [one.lines() for one in _tables_in(self._opened)]
        return said

    def mistakes(self, new: OpenedDocument) -> list[str]:
        """Compare the tables of the new document with what they should be."""
        now = [one.lines() for one in _tables_in(new)]
        return [] if now == self._after else ["the table of contents"]

    def _carry_out(self, table: _Table, steps: _Steps, names: Names) -> None:
        self.gone |= {self._numbers[one.paragraph] for one in steps.gone}
        texts = {
            one.paragraph: one.marks.shown(one.text.with_edits(one.edits))
            for one in steps.left
        }
        for line in table.carry_out(steps, names):
            self.touched |= {line, *line.iterancestors()}
        self.texts |= texts

    def _name(self, table: _Table, article: str = "a") -> str:
        name = f"{article} table of contents"
        if len(self._tables) > 1:
            return f"{name} in block {self._numbers.get(table.first, '?')}"
        return name


def _tables_in(opened: OpenedDocument) -> Iterator[_Table]:
    for signs in fields_in(opened.body):
        switches = switches_of(signs.instruction)
        if signs.name == CONTENTS and switches.takes_headings:
            yield _Table(opened, signs, switches)


def _places_of_bookmarks(body: Element) -> dict[str, Any]:
    """Return the paragraph that each bookmark begins in, or the one behind it."""
    places, waiting = {}, []
    for one in body.iter(BOOKMARK, PARAGRAPH):
        if one.tag == PARAGRAPH:
            places.update(dict.fromkeys(waiting, one))
            waiting = []
            continue
        around = next(one.iterancestors(PARAGRAPH), None)
        if around is None:
            waiting.append(one.get(qn("w:name")))
        else:
            places[one.get(qn("w:name"))] = around
    return places


def _listed(said: Iterable[str]) -> str:
    said = list(said)
    more = len(said) - MOST_PLACES
    return ", ".join([*said[:MOST_PLACES], *([f"{more} more"] if more > 0 else [])])
