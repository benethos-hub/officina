"""The tool that reads an earlier run of the same thread or console."""

from __future__ import annotations

from benethos_officina_worker.tools.surroundings import Context


async def read_run(context: Context, run: int, part: int = 1) -> str:
    """Read an earlier run of this thread or console whole.

    Use it when what you were told of the run is not enough. You get what was asked and
    what was answered. In a console you also get what you did. In a thread it does not
    show what the tools returned.

    Args:
        run: The number of the run, as you were told it.
        part: Which part of a long run. The first one says how many there are.
    """
    call_id = str(context.tool_call_id)
    return await context.deps.tree.ask_console(call_id, "read_run", run=run, part=part)
