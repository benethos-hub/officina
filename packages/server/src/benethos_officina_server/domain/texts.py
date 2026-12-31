"""Cut a text that is too long for its place."""

from __future__ import annotations

from collections.abc import Sequence

from benethos_officina_common.messaging.console import Done
from benethos_officina_common.texts import MAX_TEXT

CUT = "\n[The end is missing. The text was too long.]"
_GAP = "\n[The middle is missing. The text was too long.]\n"


def shortened(text: str, size: int) -> str:
    """Cut a text to a size. A cut text says so at its end."""
    return text if len(text) <= size else text[: size - len(CUT)] + CUT


def done(text: str) -> Done:
    """Answer an agent. A text that is too long is cut, so that the answer arrives."""
    return Done(text=shortened(text, MAX_TEXT))


def without_middle(text: str, size: int) -> str:
    """Cut a text to a size and keep its start and its end. It says where it was cut."""
    if len(text) <= size:
        return text
    room = size - len(_GAP)
    begin = room // 2
    return text[:begin] + _GAP + text[begin - room :]


def how_many_leave(sizes: Sequence[int], most: int) -> int:
    """Return how many of the oldest texts leave when all together are too long.

    The newest ones stay that fill half of the size, and the last one in any case. So
    not every new text makes others leave.
    """
    if sum(sizes) <= most:
        return 0
    stays, left = 0, most // 2
    for size in reversed(sizes):
        left -= size
        if stays and left < 0:
            break
        stays += 1
    return len(sizes) - stays
