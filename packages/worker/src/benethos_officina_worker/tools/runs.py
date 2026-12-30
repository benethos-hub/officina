"""The tool with which the coordinator of a project reads its earlier runs."""

from __future__ import annotations

from benethos_officina_worker.tools.surroundings import Context


async def read_run(context: Context, run: int, part: int = 1) -> str:
    """Read an earlier run of this console whole.

    Use it when the summary of the run is not enough. You get what was asked, what you
    did and what you answered.

    Args:
        run: The number of the run, as its summary names it.
        part: Which part of a long run. The first one says how many there are.
    """
    call_id = str(context.tool_call_id)
    return await context.deps.tree.ask_console(call_id, "read_run", run=run, part=part)
