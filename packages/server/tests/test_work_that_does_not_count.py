"""A type can say that what its agents change in their copy does not count."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any

import pytest

from benethos_officina_common.messaging.event_data import BranchStoredData
from benethos_officina_common.messaging.events import BranchStored
from benethos_officina_common.messaging.turns import Briefing, CloseCopy
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.turns.events import Events


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """The usual types, but the work of a reader does not count."""
    others = {"workplace": "own", "keeps_work": False, "spawns": ("engineer",)}
    return Catalog(
        [
            one.model_copy(update=others) if one.name == "reader" else one
            for one in catalog.types
        ],
        checks=[check for one in catalog.types if (check := catalog.check_of(one))],
    )


async def test_nothing_from_such_an_agent_comes_into_its_thread(
    yard_of: Callable[..., Awaitable[Any]],
    threads: Threads,
    work: Callable[..., Awaitable[Any]],
    events: Events,
    tasks: Tasks,
    to_close: list[CloseCopy],
) -> None:
    yard = await yard_of(makes_repository=True, lasting_branches=True)
    thread = await yard.thread("Review")
    family = await work(await threads.enter(thread, "a", "reader"))
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    # Nobody tells it of a branch into which its work would come.
    assert briefing.thread_branch is None

    await family.spawn("a", "engineer")
    above, below = await family.agents()
    assert (above.workplace.keeps_work, above.workplace.origin) == (False, None)
    # What the agent below changes comes into the copy of the one above it.
    assert (below.workplace.keeps_work, below.workplace.origin) == (True, above.id)
    await family.begin(below.id)
    data = BranchStoredData(branch="b", commit="0a" * 20, origin=above.id, thread=None)
    await events.take(BranchStored(**family._frame(below.id), data=data))
    for agent in (below, above):
        await family.finish(agent.id)
    # The copy above closes once the one below it has.
    for number, agent in enumerate((below, above), 1):
        await tasks.publish()
        assert [one.workplace.owner for one in to_close[number - 1 :]] == [agent.id]
        await yard.close_copy(to_close[-1])

    (run,) = (await yard.api.get(f"/api/threads/{thread}/runs")).json()
    assert (run["state"], run["branch"], run["commit"]) == ("finished", None, None)
    # The thread has no change, and closing it with its result does no harm.
    assert (await yard.close(thread))["state"] == "nothing"
    assert await yard.state(thread) == "closed"
    assert await yard.handed_out() == []
