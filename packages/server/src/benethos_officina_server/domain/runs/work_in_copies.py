"""Say where work still lies in a working copy, although its agent is at its end.

It comes out when a worker closes the copy. Whoever needs it waits until then.
"""

from __future__ import annotations

from uuid import UUID

from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.shared.records import Agent


def can_bring_work(agent: Agent) -> bool:
    """Say whether an agent at its end has a copy that can still bring a branch.

    An agent that finishes stores its work in its last turn, and the branch is known
    then. One that failed or was stopped does not, and neither can one whose own copy
    has an open one below it. An agent that changed nothing looks the same from here.
    """
    copy = agent.workplace
    return (
        copy is not None
        and copy.owner == agent.id
        and copy.has_copy
        and copy.keeps_work
        # An agent makes its copy in its first turn.
        and agent.turn > 0
        and agent.branch is None
    )


async def threads_to_wait_for(data: Transaction, project_id: UUID) -> set[UUID]:
    """Return the threads of a project in which such a copy is not closed yet."""
    closing = await data.tasks.unended(project_id, "close_copy")
    found = set()
    for run_id in {task.run_id for task in closing}:
        # A copy with an open one below it has no task yet.
        tasks = await data.tasks.to_close(run_id)
        run = await data.runs.one(run_id)
        if (
            run is not None
            and run.thread_id is not None
            and any(
                can_bring_work(one) and not tasks.get(one.id, False)
                for one in await data.agents.of_run(run_id)
            )
        ):
            found.add(run.thread_id)
    return found
