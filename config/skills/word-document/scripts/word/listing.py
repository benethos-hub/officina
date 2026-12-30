"""Show the blocks of a document as text, for the one who names a place in it."""

from __future__ import annotations

from collections.abc import Iterable, Iterator, Sequence
from typing import Final

from docx.oxml.ns import qn

from word.looks import LOOK
from word.opened import SECTION, Block, OpenedDocument
from word.reader import Table
from word.texts import CannotChangeError

# An agent gets no more of the output of a command, in bytes.
_ROOM: Final = 12_500
_FIRST_WORDS: Final = 60
_FIRST_WORDS_BESIDE: Final = 300
# A cell that belongs to the one on its left or above it.
_LEFT, _ABOVE = "←", "↑"


def shown(
    opened: OpenedDocument,
    name: str,
    part: tuple[int, int] | None,
    remarks: Iterable[str] = (),
) -> str:
    """List the blocks of a document, as whole as the output allows."""
    count = len(opened.blocks)
    if part is not None:
        first, last = part
        if not 1 <= first <= last <= count:
            raise CannotChangeError(f"{name} has the blocks 1 to {count}.")
        lines = list(_listed(opened, opened.blocks[first - 1 : last], whole=True))
        return _fitting(f"The blocks {first} to {last} of {count} in {name}:", lines)
    beside = [*_beside(opened), *remarks, *opened.remarks()]
    ways = (
        (_listed(opened, opened.blocks, whole=True), "Their texts are shown whole."),
        (
            _listed(opened, opened.blocks, whole=False),
            "Long texts are cut. --blocks 3-9 shows some of them whole.",
        ),
        (
            _headings(opened),
            "The headings and the tables are shown. --blocks 3-9 shows some whole.",
        ),
    )
    for lines, note in ways:
        head, text = f"{name} has {count} blocks. {note}", [*lines, *beside]
        if len("\n".join([head, *text]).encode()) <= _ROOM:
            break
    return _fitting(head, text)


def _fitting(head: str, lines: Sequence[str]) -> str:
    """Return as many lines as an agent gets, and say when some are missing."""
    room = _ROOM - len(head.encode())
    kept = [head]
    for line in lines:
        room -= len(line.encode()) + 1
        if room < 0:
            kept.append("[The rest does not fit. Ask for fewer blocks with --blocks.]")
            break
        kept.append(line)
    return "\n".join(kept)


def _listed(
    opened: OpenedDocument, blocks: Iterable[Block], *, whole: bool
) -> Iterator[str]:
    done = 0
    for block in blocks:
        if block.number <= done:
            continue
        field = opened.field_around(block.number)
        if field is None:
            yield from _block(opened, block, whole=whole)
        else:
            done = field.ends
            span = f"{field.begins}-{field.ends}"
            yield f"{span} text that Word makes by itself ({field.name})"


def _headings(opened: OpenedDocument) -> Iterator[str]:
    for block in opened.blocks:
        if block.kind in ("title", "heading", "table"):
            yield from _block(opened, block, whole=False)


def _block(opened: OpenedDocument, block: Block, *, whole: bool) -> Iterator[str]:
    head = f"{block.number} {block.name}"
    if block.element.find(f"{LOOK}/{SECTION}") is not None:
        head += " (a section of pages ends here)"
    if block.table is None:
        text = opened.marks.shown(block.texts[0].raw)
        text = text.replace("\n", "\n    ") if whole else _cut(text, _FIRST_WORDS)
        yield f"{head}: {text}" if text else head
        return
    yield f"{head}:"
    count = len(block.table.rows)
    for row in range(1, (count if whole else 1) + 1):
        yield f"    row {row}: {_row(opened, block.table, row)}"


def _row(opened: OpenedDocument, table: Table, row: int) -> str:
    cells = []
    for column, cell in enumerate(table.places[row - 1], 1):
        if cell is None:
            cells.append("")
        elif (cell.row, cell.column) != (row, column):
            cells.append(_LEFT if cell.row == row else _ABOVE)
        else:
            texts = [opened.marks.shown(one.raw) for one in cell.texts]
            for inner in cell.tables:
                rows = (_row(opened, inner, one + 1) for one in range(len(inner.rows)))
                texts.append(f"[table: {'; '.join(rows)}]")
            cells.append(" / ".join(" ".join(one.split()) for one in texts if one))
    return " | ".join(cells)


def _beside(opened: OpenedDocument) -> Iterator[str]:
    """List what stands beside the blocks."""
    tables = [one.table for one in opened.blocks if one.table is not None]
    cells = [cell for one in tables for row in one.places for cell in row if cell]
    if len(cells) > len(set(cells)):
        yield f"{_LEFT} and {_ABOVE} belong to the joined cell on the left or above."
    for place in opened.beside:
        texts = (opened.marks.shown(one.raw) for one in place.texts)
        if text := " / ".join(filter(None, texts)):
            yield f"{place.name}: {_cut(text, _FIRST_WORDS_BESIDE)}"
    if opened.document.element.find(f"{qn('w:body')}/{qn('w:altChunk')}") is not None:
        yield "Another file is embedded in the text. This list does not show it."


def _cut(text: str, most: int) -> str:
    line = " ".join(text.split())
    return line if len(line) <= most else f"{line[:most]}..."
