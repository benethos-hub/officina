"""Give a model a long text in parts, with the number of each line."""

from __future__ import annotations

from collections.abc import Iterable
from dataclasses import dataclass


@dataclass(frozen=True)
class Part:
    # The lines that fit, each with its number and a tab.
    shown: list[str]
    # What the model has to know about the rest.
    notes: list[str]
    # The number of the last line of the whole text.
    total: int


def numbered_part(
    lines: Iterable[str], first_line: int, most_lines: int | None, room: int, what: str
) -> Part:
    """Return the lines from one number on that fit into the room.

    The room is counted in characters. All lines are read, but only the part that
    is returned is kept. ``what`` names the text in the notes.
    """
    shown: list[str] = []
    notes: list[str] = []
    size = total = 0
    goes_on_at = None
    for total, line in enumerate(lines, 1):
        if total < first_line or goes_on_at is not None:
            continue
        text = f"{total}\t{line}"
        if len(shown) == most_lines or (shown and size + len(text) > room):
            goes_on_at = total
            continue
        if len(text) > room:
            text = text[:room]
            notes.append(f"[Line {total} is too long. Its end is missing.]")
        shown.append(text)
        size += len(text) + 1
    if goes_on_at is not None:
        notes.append(
            f"[The {what} goes on at line {goes_on_at}. It has {total} lines.]"
        )
    return Part(shown, notes, total)
