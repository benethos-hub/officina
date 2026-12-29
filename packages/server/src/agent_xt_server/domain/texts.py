"""Cut a text that is too long for its place."""

from __future__ import annotations

CUT = "\n[The end is missing. The text was too long.]"
_GAP = "\n[The middle is missing. The text was too long.]\n"


def shortened(text: str, size: int) -> str:
    """Cut a text to a size. A cut text says so at its end."""
    return text if len(text) <= size else text[: size - len(CUT)] + CUT


def without_middle(text: str, size: int) -> str:
    """Cut a text to a size and keep its begin and its end. It says where it was cut."""
    if len(text) <= size:
        return text
    room = size - len(_GAP)
    begin = room // 2
    return text[:begin] + _GAP + text[begin - room :]
