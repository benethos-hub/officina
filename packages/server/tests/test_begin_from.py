"""An agent goes on with what another one of the run changed."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.event_data import BranchStoredData
from benethos_officina_common.messaging.events import BranchStored
from benethos_officina_common.messaging.tree import Accepted, NotAllowed
from benethos_officina_common.messaging.turns import Task, Workplace
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.turns.events import Events
from given_messages import given

ONE, TWO, THREE = "0a" * 20, "0b" * 20, "0c" * 20
BeginRun = Callable[..., Awaitable[UUID]]
Leave = Callable[..., Awaitable[None]]

below_a_lead = pytest.mark.parametrize("family", ["lead"], indirect=True)


@pytest.fixture
def leave(events: Events) -> Leave:
    """Let an agent store its work in a branch and finish."""

    async def leave(family: Any, agent_id: UUID, branch: str, commit: str) -> None:
        origin = next(
            one.workplace.origin for one in await family.agents() if one.id == agent_id
        )
        data = BranchStoredData(
            branch=branch, commit=commit, origin=origin, thread=None
        )
        await events.take(BranchStored(**family._frame(agent_id), data=data))
        await family.finish(agent_id)

    return leave


async def _spawned(family: Any, kind: str = "engineer", **other: Any) -> UUID:
    call_id = f"call-{len(await family.agents())}"
    assert await family.spawn(call_id, kind, **other) == Accepted()
    child: UUID = (await family.children())[-1]
    await family.begin(child)
    return child


async def _refusal(family: Any, kind: str = "engineer", **other: Any) -> str:
    before = await family.agents()
    answer = await family.spawn("refused", kind, **other)
    assert isinstance(answer, NotAllowed)
    assert await family.agents() == before
    return answer.reason


@below_a_lead
async def test_the_second_engineer_begins_with_the_work_of_the_first(
    family: Any, leave: Leave, published: list[Task], stored_runs: StoredRuns
) -> None:
    first = await _spawned(family)
    await leave(family, first, "one", ONE)
    reader = await _spawned(family, "reader")
    await family.finish(reader)
    second = await _spawned(family, begins_from=first)
    copy = given(Workplace, owner=second, origin=None, start=ONE)
    assert (await family.agents())[-1].workplace == copy
    assert published[-1].workplace == copy
    assert (await stored_runs.run(family.run_id)).branch == "one"
    # Its work holds that of the first. So the next run is to start there.
    await leave(family, second, "two", TWO)
    run = await stored_runs.run(family.run_id)
    assert (run.branch, run.commit) == ("two", TWO)


@below_a_lead
async def test_two_agents_begin_with_the_same_work(
    family: Any, leave: Leave, stored_runs: StoredRuns
) -> None:
    first = await _spawned(family)
    await leave(family, first, "one", ONE)
    left, right = [await _spawned(family, begins_from=first) for _ in range(2)]
    starts = [one.workplace for one in (await family.agents())[-2:]]
    assert starts == [
        given(Workplace, owner=one, origin=None, start=ONE) for one in (left, right)
    ]
    # The run goes on with the one that ends first. The other one lies beside it.
    await leave(family, right, "right", TWO)
    await leave(family, left, "left", THREE)
    assert (await stored_runs.run(family.run_id)).branch == "right"


@below_a_lead
async def test_an_agent_that_names_nobody_begins_at_the_start(
    family: Any, leave: Leave, stored_runs: StoredRuns
) -> None:
    await leave(family, await _spawned(family), "one", ONE)
    second = await _spawned(family)
    copy = (await family.agents())[-1].workplace
    assert copy == given(Workplace, owner=second, origin=None, start=None)
    await leave(family, second, "two", TWO)
    assert (await stored_runs.run(family.run_id)).branch == "one"


@below_a_lead
async def test_an_agent_without_work_to_name_is_refused(
    family: Any,
    leave: Leave,
    begin_run: BeginRun,
    work: Callable[[UUID], Awaitable[Any]],
) -> None:
    nobody = uuid4()
    assert await _refusal(family, begins_from=nobody) == (
        f"There is no agent {nobody} in this run."
    )
    other = await work(await begin_run("another task"))
    assert "in this run" in await _refusal(family, begins_from=other.root)
    first = await _spawned(family)
    assert await _refusal(family, begins_from=first) == (
        f"The agent {first} has not finished. Wait for its result first."
    )
    await family.finish(first)
    assert await _refusal(family, begins_from=first) == (
        f"The agent {first} left no work in a branch."
    )
    second = await _spawned(family)
    await leave(family, second, "two", TWO)
    assert await _refusal(family, "reader", begins_from=second) == (
        "An agent of the type reader gets no workplace of its own, so it cannot"
        " begin with the work of another one."
    )


@pytest.mark.parametrize("family", ["engineer"], indirect=True)
async def test_an_agent_with_a_copy_names_no_work_below_it(
    family: Any, leave: Leave
) -> None:
    # The work went into the copy of the first one, which can pass it on from there.
    child = await _spawned(family)
    await leave(family, child, "one", ONE)
    assert "passes on what that copy holds" in await _refusal(family, begins_from=child)
