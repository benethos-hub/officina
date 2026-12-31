"""Write down what an agent used for an answer in a chat.

A later run of the chat gets the answers and not the calls of the tools. Without this
line a model takes a right answer back, since it sees no sign that it opened the file.
"""

from __future__ import annotations

import json
from collections import Counter
from collections.abc import Collection, Sequence
from typing import Final

from benethos_officina_server.shared.chats import UsedTool

_READS_FILE: Final = "read_project_file"
# How many names of tools and how many of files the line holds.
_MOST: Final = 10


def used_in_words(used: Sequence[UsedTool], files: Collection[str]) -> str | None:
    """Return the line on the calls of one answer, or ``None`` when there were none.

    It holds no argument of a call. ``files`` are the names of the files of the chat,
    and only one of these is named.
    """
    if not used:
        return None
    counts = Counter(one.tool for one in used)
    tools = [
        tool if count == 1 else f"{tool} ({count} times)"
        for tool, count in counts.items()
    ]
    text = f"Tools used: {_named(tools)}."
    asked = {_name_in(one.arguments) for one in used if one.tool == _READS_FILE}
    if read := [name for name in files if name in asked]:
        text += f" Files read: {_named(read)}."
    return text


def _named(names: Sequence[str]) -> str:
    more = len(names) - _MOST
    return ", ".join(names[:_MOST]) + (f" and {more} more" if more > 0 else "")


def _name_in(arguments: str) -> str | None:
    try:
        given = json.loads(arguments)
    except ValueError:
        # A model can write anything, and a long text was cut.
        return None
    name = given.get("name") if isinstance(given, dict) else None
    return name if isinstance(name, str) else None
