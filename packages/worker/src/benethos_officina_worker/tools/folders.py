"""The tools with which the coordinator changes the folders of its project.

The server lets it do so only when a person takes part in the run.
"""

from __future__ import annotations

from benethos_officina_worker.tools.surroundings import Context


async def add_folder(context: Context, name: str) -> str:
    """Add a folder to the project, when the person asks for it.

    It lies on the machines on which the agents work, and the person put it there. The
    agents of the threads read it by its name. The person has to have named it.

    Args:
        name: The name of the folder: one word, and no path.
    """
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), "add_folder", name=name
    )


async def remove_folder(context: Context, name: str) -> str:
    """Take a folder away from the project, when the person asks for it.

    No agent reads it any more. It stays where it lies.

    Args:
        name: The name of the folder.
    """
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), "remove_folder", name=name
    )
