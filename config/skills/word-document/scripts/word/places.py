"""Find the places in a document that a change names."""

from __future__ import annotations

from collections import Counter
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Any, Final

from word.opened import Block, OpenedDocument
from word.reader import IN_CHANGE, IN_COMMENT, IN_FIELD, IN_PROPERTY, Table
from word.texts import CannotChangeError, Edit, Letter, Passage, Text

# How much of a text is shown on each side of a place.
AROUND: Final = 30
MOST_PLACES: Final = 8
_MOST_SHOWN: Final = 160
# What Word makes by itself and what a person remarked is no second place of a passage.
_NO_PLACE: Final = (IN_FIELD, IN_PROPERTY, IN_COMMENT)


@dataclass(frozen=True)
class Found:
    """A place where some words stand."""

    text: Text
    letters: list[Letter]

    @property
    def closed(self) -> str:
        """Return why the words cannot be changed, or an empty text."""
        edit = Edit(self.letters[0].begin, self.letters[-1].end, "")
        return self.text.refusal(edit)

    @property
    def counts(self) -> bool:
        """Say whether it is a place that a person means with these words."""
        return self.closed not in _NO_PLACE


class Places:
    """The places of one document, by a number or by words."""

    def __init__(self, opened: OpenedDocument) -> None:
        self._opened = opened
        self._blocks = opened.blocks

    def texts(self, place: Any) -> list[Text]:
        """Return the paragraphs of a place. Without one these are all."""
        texts = list(self._opened.texts())
        if place is None:
            return texts
        named = [one for one in texts if one.where == place]
        return named or self.block(place).texts

    def found(
        self, words: str, place: Any = None, *, everywhere: bool = False
    ) -> list[Found]:
        """Return where some words stand, or raise why they stand nowhere.

        Signs that look alike are taken for equal. When one place is wanted, that is so
        only if the words themselves stand nowhere.
        """
        name = f"block {place}" if isinstance(place, int) else f'"{place}"'
        name = "the document" if place is None else name
        return self._in_texts(words, self.texts(place), name, everywhere=everywhere)

    def _in_texts(
        self, words: str, texts: Sequence[Text], name: str, *, everywhere: bool = False
    ) -> list[Found]:
        passage = Passage(words, self._opened.marks)
        others: list[Found] = []
        for loose in (True,) if everywhere else (False, True):
            found = [
                Found(text, letters)
                for text in texts
                for letters in passage.places(text.raw, loose=loose)
            ]
            if any(one.counts for one in found):
                return found
            others = others or found
        if others:
            return others
        why = f'"{short(words)}" does not stand in {name}.'
        raise CannotChangeError(f"{why}{self._hint(words, passage, texts)}")

    def _hint(self, words: str, passage: Passage, texts: Sequence[Text]) -> str:
        """Say how far some words stand in a text, or what became of them."""
        if any(words in text.deleted for text in texts):
            return f" It was deleted {IN_CHANGE}."
        hint = ""
        count, at, ends = passage.begins([text.raw for text in texts])
        if count > 3:
            raw, shown = texts[at].raw, self._opened.marks.shown
            more = "..." if len(raw) > ends + AROUND else ""
            hint = (
                f' {texts[at].where.capitalize()} has "'
                f'{shown(raw[max(0, ends - AROUND) : ends])}" and goes on with "'
                f'{shown(raw[ends : ends + AROUND])}{more}".'
            )
        if "\n" in words:
            hint += " A passage lies inside of one paragraph."
        return hint

    def block(self, place: Any) -> Block:
        """Return the block with a number, or the one that some words stand in."""
        if isinstance(place, str) and place.strip():
            number = place.strip().removeprefix("block ")
            if not number.isdigit():
                return self._block_with(place)
            place = int(number)
        if not isinstance(place, int) or isinstance(place, bool):
            raise CannotChangeError(f"{place} names no block. Give its number.")
        if not 1 <= place <= len(self._blocks):
            raise CannotChangeError(
                f"There is no block {place}. The last one is {len(self._blocks)}."
            )
        return self._blocks[place - 1]

    def _block_with(self, words: str) -> Block:
        texts = [text for block in self._blocks for text in block.texts]
        found = self._in_texts(words, texts, "a block")
        found = [one for one in found if one.counts] or found
        own = [
            block for block in self._blocks if any(f.text in block.texts for f in found)
        ]
        shown = self._opened.marks.shown
        # A block that says nothing else is meant, such as a heading.
        whole = [one for one in own if shown(one.texts[0].raw).strip() == words.strip()]
        own = whole if len(whole) == 1 else own
        if len(own) > 1:
            raise CannotChangeError(
                f'"{short(words)}" stands in {len(own)} blocks: {names_of(found)}. Give'
                " the number of one."
            )
        return own[0]

    def table(self, place: Any) -> tuple[Block, Table]:
        block = self.block(place)
        if block.table is None:
            tables = [str(one.number) for one in self._blocks if one.table is not None]
            there = f"these: {', '.join(tables)}" if tables else "none"
            raise CannotChangeError(
                f"Block {block.number} is no table. The document has {there}."
            )
        return block, block.table

    def end_of_chapter(self, block: Block) -> int:
        """Return the number of the last block below a heading."""
        if block.kind != "heading":
            raise CannotChangeError(f"Block {block.number} is no heading of a chapter.")
        for one in self._blocks[block.number :]:
            if one.kind == "heading" and one.level <= block.level:
                return one.number - 1
        return len(self._blocks)


def refusal(text: Text, edits: Iterable[Edit]) -> str:
    """Return why some changes cannot be made, or an empty text."""
    return next(filter(None, map(text.refusal, edits)), "")


def names_of(found: Sequence[Found]) -> str:
    """Name the paragraphs of some places, but not too many."""
    counted = Counter(one.text.where for one in found)
    names = [
        f"{name} ({count} times)" if count > 1 else name
        for name, count in counted.items()
    ]
    if len(names) > MOST_PLACES:
        names[MOST_PLACES:] = [f"{len(names) - MOST_PLACES} more"]
    return ", ".join(names)


def short(text: str, most: int = _MOST_SHOWN) -> str:
    """Return a text in one line. A long one loses its middle."""
    line = " ".join(text.split())
    if len(line) <= most:
        return line
    half = (most - 5) // 2
    return f"{line[:half]} ... {line[-half:]}"
