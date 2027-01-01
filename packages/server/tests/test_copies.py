"""An agent works in the copy that its type and its parent give it."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messaging.tree import Accepted, NotAllowed
from benethos_officina_common.messaging.turns import Task, Workplace
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from given_messages import given

an_engineer = pytest.mark.parametrize("family", ["engineer"], indirect=True)


async def _spawned(family: Any, kind: str, by: UUID) -> UUID:
    """Let an agent spawn another one, begin its first turn and return its id."""
    # Each call has an id of its own.
    call_id = f"call-{len(await family.agents())}"
    assert await family.spawn(call_id, kind, by=by) == Accepted()
    child: UUID = (await family.children())[-1]
    await family.begin(child)
    return child


@an_engineer
async def test_an_agent_with_a_copy_of_its_own_gets_a_new_one(family: Any) -> None:
    child = await _spawned(family, "engineer", family.root)
    root, stored = await family.agents()
    # The first one is made from the repository, the second one from the first.
    assert root.workplace == given(Workplace, owner=family.root, origin=None)
    assert stored.workplace == given(Workplace, owner=child, origin=family.root)


async def test_an_agent_has_the_remote_when_type_and_project_name_one(
    projects: Projects, threads: Threads, work: Any
) -> None:
    for name, remote in (("parking", None), ("cars", "https://git.example/cars")):
        project = await projects.enter(
            name, makes_repository=remote is None, remote=remote
        )
        thread = await threads.open(project.id, "Count", None)
        family = await work(await threads.enter(thread.id, "a", "engineer"))
        await _spawned(family, "engineer", family.root)
        await _spawned(family, "reader", family.root)
        kinds = [one.type for one in await family.agents()]
        named = remote is not None
        assert [kind.remote for kind in kinds] == [named, named, False]


async def test_an_agent_without_a_repository_keeps_its_workplace(
    projects: Projects, threads: Threads, work: Any
) -> None:
    project = await projects.enter("reading")
    thread = await threads.open(project.id, "Count", None)
    family = await work(await threads.enter(thread.id, "a", "engineer"))
    below = [
        await _spawned(family, kind, family.root)
        for kind in ("change-reviewer", "engineer", "reader")
    ]
    root, reviewer, engineer, reader = await family.agents()
    assert root.workplace == reviewer.workplace
    assert root.workplace == given(
        Workplace, owner=family.root, has_copy=False, origin=None
    )
    # There is no copy that the one of the other engineer could come from.
    own = given(Workplace, owner=below[1], has_copy=False, origin=None)
    assert engineer.workplace == own
    assert root.type.tools == ("read_file", "run_command")
    assert (root.type.network, root.check is not None) == (True, True)
    assert (reader.workplace, reader.type.tools) == (None, ())


@an_engineer
async def test_several_agents_work_in_the_copy_of_their_parent(family: Any) -> None:
    for _ in range(2):
        await _spawned(family, "change-reviewer", family.root)
    copies = {one.workplace for one in await family.agents()}
    assert copies == {given(Workplace, owner=family.root, origin=None)}


@an_engineer
async def test_a_copy_below_a_shared_one_is_made_from_the_shared_one(
    family: Any,
) -> None:
    reviewer = await _spawned(family, "change-reviewer", family.root)
    engineer = await _spawned(family, "engineer", reviewer)
    copy = (await family.agents())[-1].workplace
    assert copy == given(Workplace, owner=engineer, origin=family.root)


@an_engineer
async def test_a_copy_that_the_parent_does_not_have_is_refused(family: Any) -> None:
    # The reader itself has none, although the agent above it has one.
    reader = await _spawned(family, "reader", family.root)
    before = await family.agents()
    assert before[-1].workplace is None
    assert await family.spawn("a", "change-reviewer", by=reader) == NotAllowed(
        reason="An agent of the type change-reviewer works in the workplace of the"
        " agent that spawns it. You have none."
    )
    assert await family.agents() == before


@an_engineer
async def test_the_task_of_a_turn_names_the_copy(
    family: Any, published: list[Task]
) -> None:
    child = await _spawned(family, "change-reviewer", family.root)
    named = {task.agent_id: task.workplace for task in published}
    copy = given(Workplace, owner=family.root, origin=None)
    assert named == {family.root: copy, child: copy}
