"""See that what a model writes and reads can be sent."""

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


def sendable(line: str) -> str:
    """Return a line with a name of the disk in a form that a message can hold.

    A name that is not UTF-8 comes with signs that stand for its bytes.
    """
    sent = line.encode(errors="replace").decode()
    if sent == line:
        return line
    return f"{sent} [its name is not UTF-8, so no tool opens it by this name]"
