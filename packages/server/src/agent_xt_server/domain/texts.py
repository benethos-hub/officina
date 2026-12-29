"""Cut a text that is too long for its place."""

from __future__ import annotations

CUT = "\n[The end is missing. The text was too long.]"


def shortened(text: str, size: int) -> str:
    """Cut a text to a size. A cut text says so at its end."""
    return text if len(text) <= size else text[: size - len(CUT)] + CUT
