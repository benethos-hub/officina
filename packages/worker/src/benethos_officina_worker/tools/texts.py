"""Refuse a text of a model that cannot be sent."""

from __future__ import annotations

from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.texts import MAX_TEXT


def refuse_unfit(name: str, text: str, size: int = MAX_TEXT) -> None:
    """Tell the model when a text is empty or too long."""
    if not text.strip():
        raise ToolFailed(f"The {name} is empty.")
    if len(text) > size:
        raise ToolFailed(f"The {name} is longer than {size} characters.")


def seen_of(text: str) -> str:
    """Return a text without the signs that nobody sees."""
    return "".join(one for one in text if one.isprintable() or one in "\n\t").strip()
