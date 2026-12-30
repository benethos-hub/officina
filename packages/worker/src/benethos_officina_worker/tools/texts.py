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
