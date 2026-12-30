"""What a list of changes does to a document, before any of them is made."""

from __future__ import annotations

from collections.abc import Callable, Sequence
from dataclasses import dataclass
from itertools import groupby, pairwise
from pathlib import Path
from typing import Any

from docx.oxml.ns import qn

from word.block_order import BlockOrder, lost_references, take_out
from word.changes import (
    Change,
    flag_of,
    number_of,
    range_of,
    refuse_markdown,
    rows_of,
    text_of,
)
from word.drafts import Draft
from word.new_blocks import Dresser
from word.new_tables import joined_across, row_size
from word.opened import Block, OpenedDocument
from word.places import AROUND, MOST_PLACES, Places, names_of, refusal, short
from word.reader import IN_CHANGE, PARAGRAPH, TABLE, Table
from word.texts import CannotChangeError, Edit, Element, Text, edits_between


@dataclass
class _Rewording:
    """New words in one paragraph, with the number of the change that asks for them."""

    change: int
    text: Text
    edits: list[Edit]


@dataclass
class _Addition:
    after: int
    draft: Draft
    like: Block | None


@dataclass
class _NewRows:
    change: int
    table: Table
    after: int
    texts: list[list[str]]


class UnknownChangeError(CannotChangeError):
    """There is no change with such names."""


class Plan:
    """The changes of a document. Nothing is touched before all of them fit."""

    def __init__(self, opened: OpenedDocument, folder: Path) -> None:
        self._opened = opened
        self._places = Places(opened)
        # Where the path of a picture begins.
        self._folder = folder
        self._rewordings: list[_Rewording] = []
        self._additions: list[_Addition] = []
        self._new_rows: list[_NewRows] = []
        # The paragraphs of a cell that its new text does not need any more.
        self._spare: list[Text] = []
        # The blocks and the rows that go, each with the change that asks for it.
        self.gone: dict[int, int] = {}
        self._gone_rows: dict[Element, int] = {}
        # What there is to say about the changes.
        self.said: list[str] = []
        # The names that a change has, those that it can have, and what it does.
        self._forms: tuple[
            tuple[tuple[str, ...], tuple[str, ...], Callable[[int, Change], None]], ...
        ] = (
            (("replace", "with"), ("in", "everywhere"), self._replace),
            (("block", "text"), (), self._reword),
            (("table", "row", "column", "text"), (), self._set_cell),
            (("table", "after", "add"), (), self._add_rows),
            (("table", "remove"), (), self._remove_rows),
            (("after", "add"), ("chapter", "like"), self._add),
            (("remove",), ("chapter",), self._remove),
        )

    def take(self, number: int, change: Any) -> None:
        """Take in one more change, or raise what speaks against it."""
        if not isinstance(change, dict) or not change:
            raise CannotChangeError("It says nothing that could change.")
        for needed, may, step in self._forms:
            if set(needed) <= set(change) <= {*needed, *may}:
                step(number, change)
                return
        raise UnknownChangeError(f"There is no change with {' + '.join(change)}.")

    def forms(self) -> str:
        """Name the changes that exist, each by its names."""
        forms = (
            f"{' + '.join(needed)}{f' ({", ".join(may)})' if may else ''}"
            for needed, may, _ in self._forms
        )
        return f"These changes exist: {'; '.join(forms)}."

    def conflicts(self) -> list[str]:
        """Return where one change speaks against another one."""
        found = [*self._on_what_goes(), *self._on_the_same_words()]
        if len(self.gone) == len(self._opened.blocks) and not self._additions:
            found.append("The changes would leave an empty document.")
        new = [one.table for one in self._new_rows]
        for block in self._opened.blocks:
            rows = () if block.table is None or block.table in new else block.table.rows
            if rows and self._gone_rows.keys() >= set(rows):
                found.append(f"The changes would leave no row of table {block.number}.")
        return list(dict.fromkeys(found))

    def _on_what_goes(self) -> list[str]:
        gone = {self._opened.blocks[n - 1].element: by for n, by in self.gone.items()}
        touched = [(one.change, one.text.element) for one in self._rewordings]
        touched += [(one.change, one.table.element) for one in self._new_rows]
        found = []
        for change, element in touched:
            for one in (element, *element.iterancestors()):
                if (by := gone.get(one) or self._gone_rows.get(one)) is not None:
                    found.append(f"Change {change} works on what change {by} removes.")
        for row, change in self._gone_rows.items():
            for one in row.iterancestors():
                if (by := gone.get(one)) is not None:
                    found.append(f"Change {change} works on what change {by} removes.")
        return found

    def _on_the_same_words(self) -> list[str]:
        return [
            f"Changes {min(one, other)} and {max(one, other)} work on the same words in"
            f" {text.where}."
            for text, edits in self._by_text().items()
            for (one, edit), (other, behind) in pairwise(edits)
            if behind.begin < edit.end or behind.begin == edit.begin
        ]

    def expected(self) -> dict[Element, str]:
        """Return the paragraphs that change, each with its text after that."""
        marks = self._opened.marks
        return {
            text.element: marks.shown(text.with_edits([edit for _, edit in edits]))
            for text, edits in self._by_text().items()
        }

    def touched(self) -> set[Element]:
        """Return all elements that are not the same after the changes."""
        touched = {one.text.element for one in self._rewordings}
        touched |= {one.table.element for one in self._new_rows}
        touched |= self._gone_rows.keys()
        return {each for one in touched for each in (one, *one.iterancestors())}

    def carry_out(self) -> None:
        """Make all changes in the document."""
        if lost := lost_references(self._opened, self.gone):
            names = ", ".join(map(str, lost))
            say = f"Blocks {names} refer" if lost[1:] else f"Block {names} refers"
            self.said.append(
                f"{say} to a place that was removed."
                " Word shows an error there once it brings the references up to date."
            )
        dresser = Dresser(self._opened, self.gone)
        # The looks are taken before anything changes.
        added = [
            (one.after, dresser.dressed(one.draft, one.after, one.like))
            for one in self._additions
        ]
        rows = [
            (one, dresser.rows(one.table, one.after, one.texts))
            for one in self._new_rows
        ]
        order = BlockOrder(self._opened, self.gone)
        # The last one comes first, so that they stand in the order of the changes.
        for after, blocks in reversed(added):
            order.put(after, blocks)
        for one, made in reversed(rows):
            for row in reversed(made):
                one.table.rows[one.after - 1].addnext(row)
        for text, edits in self._by_text().items():
            text.change([edit for _, edit in edits])
        for text in self._spare:
            _remove_from_cell(text.element)
        for row in self._gone_rows:
            take_out(row, self._opened.body)
        order.settle()
        self.said += dresser.notes

    def _by_text(self) -> dict[Text, list[tuple[int, Edit]]]:
        found: dict[Text, list[tuple[int, Edit]]] = {}
        for one in self._rewordings:
            edits = found.setdefault(one.text, [])
            edits += [(one.change, edit) for edit in one.edits]
            edits.sort(key=lambda one: (one[1].begin, one[1].end))
        return found

    # Words.

    def _replace(self, number: int, change: Change) -> None:
        words, new = text_of(change, "replace"), text_of(change, "with")
        everywhere = flag_of(change, "everywhere")
        if not words.strip():
            raise CannotChangeError('"replace" is empty.')
        refuse_markdown(new, words)
        found = self._places.found(words, change.get("in"), everywhere=everywhere)
        meant = [one for one in found if one.counts] or found
        if len(meant) > 1 and not everywhere:
            raise CannotChangeError(
                f'"{short(words)}" stands in {len(meant)} places: {names_of(meant)}.'
                ' Give more of the text around it, name the block with "in", or say'
                ' "everywhere": true.'
            )
        left: dict[str, list[Any]] = {}
        changed: dict[Text, list[Edit]] = {}
        for one in found if everywhere else meant:
            edits = edits_between(one.letters, new, self._opened.marks)
            if not edits:
                raise CannotChangeError("The new text is the same as the old one.")
            if why := refusal(one.text, edits):
                left.setdefault(why, []).append(one)
            else:
                changed.setdefault(one.text, []).extend(edits)
        if not changed:
            others = [f"{why}: {names_of(places)}" for why, places in left.items()]
            raise CannotChangeError(
                f'"{short(words)}" stands {"; ".join(others)}. The program leaves that'
                " alone."
            )
        # An entry of a table of contents goes along with its heading.
        in_contents = self._opened.is_in_contents
        others = [
            f"{why}: {names_of(places)}"
            for why, found in left.items()
            if (places := [one for one in found if not in_contents(one.text)])
        ]
        self._say_places(number, list(changed.items()))
        self.said += [f"   Left alone {one}." for one in others]

    def _reword(self, number: int, change: Change) -> None:
        block, new = self._places.block(change["block"]), text_of(change, "text")
        if block.table is not None:
            raise CannotChangeError(
                f'Block {block.number} is a table. Name "table", "row" and "column".'
            )
        text = block.texts[0]
        self._say_places(number, [(text, self._edits(text, new))])

    def _set_cell(self, number: int, change: Change) -> None:
        _, table = self._places.table(change["table"])
        row, column = number_of(change, "row"), number_of(change, "column")
        texts = table.cell(row, column).texts
        if not texts:
            raise CannotChangeError("The cell holds a table and no text of its own.")
        new, shown = text_of(change, "text"), self._opened.marks.shown
        old = [shown(one.raw) for one in texts]
        if "\n".join(old) == new:
            raise CannotChangeError("The cell says that already.")
        # The last paragraph of the cell takes the lines that are left.
        lines = new.split("\n", len(texts) - 1)
        self._spare += texts[len(lines) :]
        lines += [""] * (len(texts) - len(lines))
        for text, before, line in zip(texts, old, lines, strict=True):
            if before != line:
                self._rewordings.append(
                    _Rewording(number, text, self._edits(text, line))
                )
        self.said.append(
            f'{number}. {texts[0].where}: "{short(" / ".join(old))}" -> "{short(new)}"'
        )

    def _edits(self, text: Text, new: str) -> list[Edit]:
        """Return what gives a paragraph another text."""
        marks = self._opened.marks
        refuse_markdown(new, marks.shown(text.raw))
        edits = edits_between(text.letters(marks), new, marks, loose=True)
        if not edits:
            raise CannotChangeError(f"{text.where.capitalize()} says that already.")
        if why := refusal(text, edits):
            raise CannotChangeError(
                f"What would change stands {why}. The program leaves that alone."
            )
        return edits

    def _say_places(
        self, number: int, places: Sequence[tuple[Text, list[Edit]]]
    ) -> None:
        """Take in new words and say what they change."""
        lines = []
        for text, edits in places:
            self._rewordings.append(_Rewording(number, text, edits))
            before, after = self._cutouts(text, edits)
            lines.append(f'{text.where}: "{before}" -> "{after}"')
            lines += [
                f"The link there still leads to {one}."
                for one in self._addresses(text, edits)
            ]
        head = f"{number}. "
        if len(places) > 1:
            count = sum(len(edits) for _, edits in places)
            self.said.append(f"{head}{count} places in {len(places)} paragraphs:")
            head = "   "
        self.said += [head + lines[0], *(f"   {one}" for one in lines[1:MOST_PLACES])]
        if len(lines) > MOST_PLACES:
            names = dict.fromkeys(text.where for text, _ in places)
            self.said.append(f"   All of them: {', '.join(names)}.")

    def _cutouts(self, text: Text, edits: Sequence[Edit]) -> list[str]:
        """Return the words around some changes, before and after them."""
        raw, new = text.raw, text.with_edits(edits)
        begin = max(0, min(one.begin for one in edits) - AROUND)
        rest = max(0, len(raw) - max(one.end for one in edits) - AROUND)
        shown = self._opened.marks.shown
        return [
            f"{'... ' if begin else ''}{short(shown(one[begin : len(one) - rest]))}"
            f"{' ...' if rest else ''}"
            for one in (raw, new)
        ]

    def _addresses(self, text: Text, edits: Sequence[Edit]) -> list[str]:
        """Return where the links lead whose words change."""
        relations = self._opened.document.part.rels
        links = [
            piece.look[1]
            for piece in text.pieces
            for edit in edits
            if piece.begin < edit.end and edit.begin < piece.end
        ]
        names = [one.get(qn("r:id")) for one in links if one is not None]
        return [
            relations[one].target_ref
            for one in dict.fromkeys(names)
            if one in relations and relations[one].is_external
        ]

    # Blocks.

    def _add(self, number: int, change: Change) -> None:
        after = 0
        if change["after"] not in (0, "0"):
            block = self._places.block(change["after"])
            after = block.number
            if flag_of(change, "chapter"):
                after = self._places.end_of_chapter(block)
                # What leads over to the next page stays behind the new text.
                while self._opened.is_blank(self._opened.blocks[after - 1]):
                    after -= 1
        field = self._opened.field_around(after)
        if field is not None and after < field.ends:
            raise CannotChangeError(
                f"Block {after} lies inside of a text that Word makes by itself. It"
                f" goes on to block {field.ends}."
            )
        like = self._places.block(change["like"]) if "like" in change else None
        if like is not None and like.table is not None:
            raise CannotChangeError('"like" names a paragraph and no table.')
        width = self._opened.text_width(after)
        beside = self._opened.item_beside(after, like)
        draft = Draft(text_of(change, "add"), self._folder, width, beside)
        self._additions.append(_Addition(after, draft, like))
        where = f"behind block {after}" if after else "in front of all blocks"
        self.said.append(f"{number}. added {where}: {_contents(draft)}")
        self.said += [
            f"   Left as text, line {line} of what was added: {what}"
            for line, what in draft.outline.left
        ]

    def _remove(self, number: int, change: Change) -> None:
        first, last = range_of(change)
        begin, end = self._places.block(first), self._places.block(last)
        until = end.number
        if flag_of(change, "chapter"):
            until = self._places.end_of_chapter(end)
        blocks = self._opened.blocks[begin.number - 1 : until]
        if not blocks:
            raise CannotChangeError("The first block stands behind the last one.")
        for one in self._opened.fields:
            span = range(one.begins, one.ends + 1)
            inside = [n for n in span if begin.number <= n <= until]
            if inside and len(inside) < len(span):
                raise CannotChangeError(
                    f"The blocks {one.begins} to {one.ends} are one text that Word"
                    " makes by itself. Remove all of them or none."
                )
        for block in blocks:
            self.gone.setdefault(block.number, number)
        what = f"block {begin.number}, {self._first_words(blocks[0])}"
        if len(blocks) > 1:
            what = f"blocks {begin.number} to {until}, from {what.partition(', ')[2]}"
            what += f" to {self._first_words(blocks[-1])}"
        self.said.append(f"{number}. removed {what}")
        texts = [text for block in blocks for text in block.texts]
        if any(
            text.deleted or any(piece.closed == IN_CHANGE for piece in text.pieces)
            for text in texts
        ):
            self.said.append("   Changes that nobody had accepted yet went with them.")

    def _first_words(self, block: Block) -> str:
        words = " ".join(self._opened.marks.shown(one.raw) for one in block.texts)
        return f'{block.name} "{short(words, 50)}"' if words.strip() else block.name

    # Rows.

    def _add_rows(self, number: int, change: Change) -> None:
        block, table = self._places.table(change["table"])
        after, rows = number_of(change, "after"), rows_of(change["add"])
        if not 1 <= after <= len(table.rows):
            raise CannotChangeError(f"The table has the rows 1 to {len(table.rows)}.")
        size, joined = row_size(table, after), joined_across(table, after)
        for row in rows:
            if len(row) != size:
                raise CannotChangeError(
                    f"A row has {size} cells there and not {len(row)}."
                )
            if any(row[column - 1] for column in joined if column <= size):
                raise CannotChangeError(
                    f"In column {min(joined)} a joined cell reaches across that place."
                    " Leave its text empty."
                )
        self._new_rows.append(_NewRows(number, table, after, rows))
        texts = "; ".join(short(" | ".join(row), 60) for row in rows[:MOST_PLACES])
        self.said.append(
            f"{number}. block {block.number}, added behind row {after}: {texts}"
            f"{f' and {len(rows) - MOST_PLACES} more' * (len(rows) > MOST_PLACES)}"
        )

    def _remove_rows(self, number: int, change: Change) -> None:
        block, table = self._places.table(change["table"])
        first, last = range_of(change)
        first, last = (number_of({"remove": one}, "remove") for one in (first, last))
        if not 1 <= first <= last <= len(table.rows):
            raise CannotChangeError(f"The table has the rows 1 to {len(table.rows)}.")
        below = table.places[last] if last < len(table.rows) else ()
        if any(cell is not None and first <= cell.row <= last for cell in below):
            raise CannotChangeError(
                f"A joined cell reaches from these rows into row {last + 1}. Remove all"
                " of its rows or none."
            )
        for row in table.rows[first - 1 : last]:
            self._gone_rows.setdefault(row, number)
        cells = dict.fromkeys(one for one in table.places[first - 1] if one)
        words = " | ".join(
            self._opened.marks.shown(text.raw) for one in cells for text in one.texts
        )
        what = f"row {first}" if first == last else f"rows {first} to {last}, from"
        self.said.append(
            f'{number}. block {block.number}, removed {what} "{short(words, 60)}"'
        )


def _remove_from_cell(paragraph: Element) -> None:
    """Take a paragraph out of a cell. The last thing there has to be a paragraph."""
    before, behind = paragraph.getprevious(), paragraph.getnext()
    if behind is not None or (before is not None and before.tag == PARAGRAPH):
        paragraph.getparent().remove(paragraph)


def _contents(draft: Draft) -> str:
    """Name the blocks of a draft in their order."""

    def kind(block: Element) -> str:
        style = draft.style(block)
        if block.tag == TABLE:
            return "table"
        if style.startswith("Heading"):
            words = "".join(one.text or "" for one in block.iter(qn("w:t")))
            return f'heading {style[-1]} "{short(words, 50)}"'
        if next(block.iter(qn("w:drawing")), None) is not None:
            return "picture"
        return "item" if draft.item(block) is not None else "paragraph"

    # A table brings an empty paragraph with it.
    kinds = [kind(one) for one in draft.blocks if len(one)]
    counted = [(name, len(list(group))) for name, group in groupby(kinds)]
    return ", ".join(name if n == 1 else f"{n} {name}s" for name, n in counted)
