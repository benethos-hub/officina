"""Put the text of a document together, as long as there is room and time for it."""

from __future__ import annotations

import re
import time
from collections.abc import Iterable, Iterator
from typing import Final

# In characters. An agent reads such a text in parts of a few thousand.
MOST_TEXT: Final = 3_000_000
# The tool that shows the text cuts off a line that fills a whole answer.
LONGEST_LINE: Final = 2_000
# In seconds. The container ends later, and then nothing at all would come out.
_MOST_TIME: Final = 60.0
# Without it a reader would take the last line for the end of a document or a table.
GOES_ON: Final = "[It goes on here. The rest is left out, since the text is too long.]"

_ENDS_OF_LINES: Final = re.compile(r"\r\n?|[\v\f\x1c-\x1e\x85\u2028\u2029]")
# Characters that say nothing to a reader. Not every program can store them.
_UNREADABLE: Final = re.compile(r"[\x00-\x08\x0e-\x1f\x7f-\x9f\ud800-\udfff\ufeff]")


class Room:
    """What is left for a text. ``cut`` says that it was not enough."""

    def __init__(self, characters: int = MOST_TEXT) -> None:
        self.characters = characters
        self.cut = False
        self._ends = time.monotonic() + _MOST_TIME

    def fill(self, texts: Iterable[str], most: int | None = None) -> Iterator[str]:
        """Return the lines of the texts, in at most ``most`` characters.

        ``texts`` is not read any further than that.
        """
        most = self.characters if most is None else min(most, self.characters)
        for text in texts:
            for line in _lines_of(text):
                most -= len(line) + 1
                if most < 0 or time.monotonic() > self._ends:
                    self.cut = True
                    yield GOES_ON
                    return
                self.characters -= len(line) + 1
                yield line


def _lines_of(text: str) -> Iterator[str]:
    """Return the lines of a text without characters that nobody can read."""
    text = _UNREADABLE.sub("", _ENDS_OF_LINES.sub("\n", text))
    for line in text.split("\n"):
        yield from _broken(line.rstrip())


def _broken(line: str) -> Iterator[str]:
    """Break a line that is too long, at a space when there is one."""
    while len(line) > LONGEST_LINE:
        at = line.rfind(" ", LONGEST_LINE // 2, LONGEST_LINE)
        at = LONGEST_LINE if at < 0 else at + 1
        yield line[:at]
        line = line[at:]
    yield line


def in_one_line(text: str) -> str:
    """Return a text for a place that has one line, such as a cell of a table."""
    lines = (line.strip() for line in _ENDS_OF_LINES.sub("\n", text).split("\n"))
    return " / ".join(line for line in lines if line)
