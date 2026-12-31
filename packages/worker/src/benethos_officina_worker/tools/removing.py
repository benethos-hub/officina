"""The tools with which the coordinator removes a file of its project.

The server lets it do so only when a person takes part in the run and named the file.
"""

from __future__ import annotations

from benethos_officina_worker.tools.surroundings import Context


async def remove_result(context: Context, name: str) -> str:
    """Remove a result of the project, when the person asks for it.

    A result is a file that an agent saved. It goes with all its versions. A person
    can bring it back for 30 days, and you cannot. The person has to have named the
    file.

    Args:
        name: The name of the file, as the list of the files has it.
    """
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), "remove_result", name=name
    )


async def remove_attachment(context: Context, name: str) -> str:
    """Remove a file among the attachments of the project, when the person asks for it.

    It goes with all its versions. A person can bring it back for 30 days, and you
    cannot. The person has to have named the file.

    Args:
        name: The name of the file, as the list of the files has it.
    """
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), "remove_attachment", name=name
    )
