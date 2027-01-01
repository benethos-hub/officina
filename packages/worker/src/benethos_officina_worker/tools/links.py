"""The tools with which the coordinator changes the links of its project.

The server lets it do so only when a person takes part in the run.
"""

from __future__ import annotations

from benethos_officina_worker.tools.surroundings import Context


async def add_link(context: Context, name: str, address: str) -> str:
    """Add a link to the project, when the person asks for it or wrote its address.

    It leads to a source from outside. The agents of the threads read what is there by
    the name of the link, such as the text of a page or the files of a public Git
    repository. They change none of it. A link that has this name already gets the new
    address. The person has to have seen the address.

    Args:
        name: One word that says what the source is.
        address: The whole address, with http:// or https:// in front.
    """
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), "add_link", name=name, address=address
    )


async def remove_link(context: Context, name: str) -> str:
    """Remove a link of the project, when the person asks for it.

    Args:
        name: The name of the link.
    """
    return await context.deps.tree.ask_console(
        str(context.tool_call_id), "remove_link", name=name
    )
