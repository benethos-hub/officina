"""Hand out the tasks to close the workplaces that nobody needs any more."""

from __future__ import annotations

from uuid import UUID, uuid4

from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.runs.states import is_at_end


async def close_copies(data: Transaction, run_id: UUID) -> bool:
    """Store a task for each copy whose turn it is to be closed.

    That is a copy whose agent is at its end and from which no open copy was
    made. The worker of an agent that finished has closed it already, and the
    task then finds nothing to do. The run is locked. Return whether a task is
    stored.
    """
    agents = {one.id: one for one in await data.agents.of_run(run_id)}
    # Whether the task to close it has ended, for each copy that has one.
    handed_out = await data.tasks.to_close(run_id)
    open_copies = {
        one.id: one.workplace
        for one in agents.values()
        if one.workplace is not None
        and one.workplace.owner == one.id
        # An agent makes its copy in its first turn.
        and not (is_at_end(one) and one.turn == 0)
        and not handed_out.get(one.id, False)
    }
    still_needed = {copy.origin for copy in open_copies.values()}
    ready = [
        owner
        for owner in open_copies
        if is_at_end(agents[owner])
        and owner not in handed_out
        and owner not in still_needed
    ]
    for owner in ready:
        await data.tasks.add(uuid4(), owner, "close_copy")
    return bool(ready)
