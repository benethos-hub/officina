"""Write the task to bring the result of a thread in."""

from __future__ import annotations

from agent_xt_common.messaging.turns import BringIn, Source
from agent_xt_server.data.storage.database import Transaction
from agent_xt_server.shared.records import StoredTask


async def bring_in_for(
    data: Transaction, stored: StoredTask, source: Source | None
) -> BringIn | None:
    """Return the task, or ``None`` when there is nothing to bring in any more."""
    run = await data.runs.one(stored.run_id)
    project = await data.projects.of_run(stored.run_id)
    if source is None or run is None or run.commit is None or project is None:
        return None
    return BringIn(
        id=stored.id,
        run_id=run.id,
        source=source,
        start_branch=project.start_branch,
        commit=run.commit,
        # A person does not work in the folder of a repository that the system made.
        with_files=project.makes_repository,
    )
