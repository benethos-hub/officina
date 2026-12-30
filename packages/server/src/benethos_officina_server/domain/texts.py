"""Cut a text that is too long for its place."""

from __future__ import annotations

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
