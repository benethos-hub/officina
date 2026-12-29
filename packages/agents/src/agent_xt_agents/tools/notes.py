"""The tools for the notes of the coordinator of a project.

A note is a text with a name. The server keeps it for the later runs of the console.
"""

from __future__ import annotations

from agent_xt_agents.tools.surroundings import Context
from agent_xt_agents.tools.texts import refuse_unfit
from agent_xt_common.messaging.console import MAX_NOTE


async def list_notes(context: Context) -> str:
    """List your notes with the first line of each."""
    return await context.deps.tree.ask_console(str(context.tool_call_id), "list_notes")


async def read_note(context: Context, name: str) -> str:
    """Read one of your notes.

    Args:
        name: The name of the note.
    """
    call_id = str(context.tool_call_id)
    return await context.deps.tree.ask_console(call_id, "read_note", name=name)


async def write_note(context: Context, name: str, text: str) -> str:
    """Write a note that your later runs can read.

    It replaces a note with the same name as a whole. The first line stands in the
    list of your notes, so let it say what the note is about.

    Args:
        name: The name: small letters and digits, in words joined by a hyphen.
        text: The whole text of the note.
    """
    refuse_unfit("text", text, MAX_NOTE)
    call_id = str(context.tool_call_id)
    fields = {"name": name, "text": text}
    return await context.deps.tree.ask_console(call_id, "write_note", **fields)


async def remove_note(context: Context, name: str) -> str:
    """Remove a note that you do not need any more.

    Args:
        name: The name of the note.
    """
    call_id = str(context.tool_call_id)
    return await context.deps.tree.ask_console(call_id, "remove_note", name=name)
