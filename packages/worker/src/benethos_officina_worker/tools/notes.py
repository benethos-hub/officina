"""The tool for the notes of the coordinator of a project.

A note is a point of the memory that the coordinator keeps for its later runs. The tools
for points read it, change it and take it back.
"""

from __future__ import annotations

from benethos_officina_common.messaging.memory import MAX_NOTE
from benethos_officina_worker.tools.memory import refuse_credential
from benethos_officina_worker.tools.surroundings import Context
from benethos_officina_worker.tools.texts import refuse_unfit


async def write_note(context: Context, text: str) -> str:
    """Write a note that your later runs can read.

    Only you and a person read it. The answer names its number. With that number
    read_point reads the note, change_point changes it and take_back_point takes it
    back. The first line stands in the list of your notes, so let it say what the note
    is about.

    Args:
        text: The whole text of the note.
    """
    refuse_unfit("text", text, MAX_NOTE)
    refuse_credential(context, [text])
    call_id = str(context.tool_call_id)
    return await context.deps.tree.ask_memory(call_id, "write_note", text=text)
