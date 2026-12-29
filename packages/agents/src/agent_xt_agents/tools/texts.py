"""Refuse a text of a model that cannot be sent."""

from __future__ import annotations

from pydantic_ai.exceptions import ToolFailed

from agent_xt_common.texts import MAX_TEXT


def refuse_unfit(name: str, text: str) -> None:
    """Tell the model when a text is empty or too long."""
    if not text.strip():
        raise ToolFailed(f"The {name} is empty.")
    if len(text) > MAX_TEXT:
        raise ToolFailed(f"The {name} is longer than {MAX_TEXT} characters.")
