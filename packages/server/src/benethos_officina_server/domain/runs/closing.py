"""Hand out the tasks to close the workplaces that nobody needs any more."""

from __future__ import annotations

from uuid import UUID, uuid4

from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.runs.line import ENDS
from benethos_officina_server.domain.runs.states import is_at_end, remove_files
from benethos_officina_server.shared.records import Agent, Run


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


async def close_again(data: Transaction, run: Run, agent: Agent) -> bool:
    """Store a task for what a worker can have made after it was to be removed.

    The end of an agent does not reach a worker that is making its workplace. Another
    one can have closed it meanwhile and found nothing. The task of the turn comes again
    once the first worker is done with it, and that is the moment to ask for this. To
    remove a thing twice does no harm. The run and the agent are locked. Return whether
    a task is stored.
    """
    if not is_at_end(agent) or agent.turn == 0:
        return False
    if agent.workplace is None:
        return run.state in ENDS and await remove_files(data, agent)
    # One without a task gets it when the copies below it are closed.
    was_closed = (await data.tasks.to_close(run.id)).get(agent.id, False)
    if agent.workplace.owner != agent.id or not was_closed:
        return False
    await data.tasks.add(uuid4(), agent.id, "close_copy")
    return True
