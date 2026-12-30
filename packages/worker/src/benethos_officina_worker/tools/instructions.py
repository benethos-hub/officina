"""The tool with which the coordinator changes the instructions of its project.

The server lets it do so only when a person takes part in the run.
"""

from __future__ import annotations

from benethos_officina_worker.tools.surroundings import Context


async def change_instructions(
    context: Context, new: str, passage: str | None = None
) -> str:
    """Change the instructions of the project, when the person asks for it.

    Every agent of the project gets them. The person has to have seen the exact words
    in this run, in a text of the person or in a question of yours. That holds for the
    passage and for the new text.

    Args:
        new: What takes the place of the passage. An empty text removes it.
        passage: The text that goes, as it stands there. It has to stand there once.
            Without it the new text comes at the end.
    """
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), "change_instructions", new=new, passage=passage
    )
