"""Pinned entries and the points of a thread come with the task of an agent."""

from __future__ import annotations

from typing import Any

import pytest

from benethos_officina_common.messaging.memory import PointKind, TakeInPoint
from benethos_officina_common.messaging.turns import AddStep, Briefing, Step
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.memory.by_person import MemoryByPerson, NewEntry
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.turns.turns import Turns


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


async def _told(marking: Any, agent_id: Any = None) -> list[str]:
    """Begin a turn anew, as after a lost worker, and return what came with the task."""
    briefing = await marking.family.begin(agent_id or marking.root)
    assert isinstance(briefing, Briefing)
    return [] if briefing.from_memory is None else briefing.from_memory.splitlines()


async def _write(
    by_person: MemoryByPerson, project: Any, text: str, **more: Any
) -> int:
    new = NewEntry(kind=PointKind.CONVENTION, text=text, **more)
    return await by_person.write(project.project_id, new)


async def test_nothing_comes_from_an_empty_memory(project: Any) -> None:
    assert await _told(await project.begin(await project.thread())) == []


async def test_pinned_entries_and_the_thread_come_with_a_task(
    project: Any, by_person: MemoryByPerson
) -> None:
    pinned = await _write(by_person, project, "Write\ntests.", pinned=True)
    await _write(by_person, project, "Speak English.")
    blocked = await _write(by_person, project, "The key of Ann.", pinned=True)
    await by_person.block(blocked)
    thread = await project.thread()
    await project.leave(thread, "Two gates.\nThey are red.", "Cars.")
    second, first = [one.id for one in reversed(await project.of_thread(thread))]
    run = await project.begin(thread)
    heading, entry, of_thread, *points, more, ways = await _told(run)
    assert heading == "Pinned for every task of this project:"
    assert entry.startswith(
        f"- {pinned}, convention: Write tests. A person wrote it on"
    )
    assert of_thread.startswith("From this thread, the newest first")
    # What only is offered to the project counts for nobody but the coordinator.
    assert points == [f"- {second}, fact: Cars.", f"- {first}, fact: Two gates."]
    assert more == "There are more, entries of the project: 1."
    assert "search_memory finds" in ways

    # An agent of another thread gets the entries alone.
    other = await _told(await project.begin(await project.thread("Gates")))
    assert [line[:6] for line in other] == [heading[:6], entry[:6], "There ", ways[:6]]


async def test_an_agent_gets_what_its_type_reads(
    project: Any, by_person: MemoryByPerson
) -> None:
    await _write(by_person, project, "Write tests.", pinned=True)
    thread = await project.thread()
    await project.leave(thread, "Two gates.")
    run = await project.begin(thread)
    await run.mark(text="Here.")
    await run.mark(text="Wrong.", point_kind=PointKind.FINDING)
    whole = await _told(run, await run.spawn("all"))
    assert whole[0].startswith("Pinned")
    assert "Points of the agents above you: 2, findings among them: 1." in whole
    parent = await _told(run, await run.spawn("parent"))
    assert parent[0] == "Points of the agents above you: 2, findings among them: 1."
    assert await _told(run, await run.spawn("own")) == []
    assert await _told(run, await run.spawn("none")) == []


async def test_the_thread_has_a_limit_and_a_pinned_point_comes_once(
    project: Any, by_person: MemoryByPerson, projects: Projects
) -> None:
    thread = await project.thread()
    offer, *_ = await project.leave(thread, "Two gates.", "a" * 500, "b" * 500)
    coordinator, _ = await project.coordinate()
    take = TakeInPoint(point=offer, text=None, reason="", replaces=None)
    await coordinator.told(take)
    await by_person.change(offer, pinned=True)
    # The coordinator gets the pinned ones as well.
    assert "Two gates." in (await _told(coordinator))[1]
    told = await _told(await project.begin(thread))
    assert sum("Two gates." in line for line in told) == 1
    # A long one stays one line of the list, and only this line says that it was cut.
    (long,) = [line for line in told if "aaa" in line]
    assert (len(long) < 230, long.endswith("aaa [...]")) == (True, True)
    assert not [line for line in told if line.startswith("[")]
    await projects.change(project.project_id, thread_points_size=250)
    told = await _told(await project.begin(await project.thread("Gates")))
    assert "From this thread" not in "".join(told)


async def test_the_points_that_do_not_fit_are_counted(
    project: Any, projects: Projects
) -> None:
    thread = await project.thread()
    await project.leave(thread, "a" * 500, "b" * 500, "c" * 500)
    await projects.change(project.project_id, thread_points_size=450)
    told = await _told(await project.begin(thread))
    assert "There are more, points of this thread: 1." in told
    await projects.change(project.project_id, thread_points_size=0)
    told = await _told(await project.begin(await project.thread("Gates")))
    assert told == []


async def test_pinned_entries_hold_their_limit_by_themselves(
    project: Any, by_person: MemoryByPerson
) -> None:
    async def limit(size: int) -> None:
        # A request that makes the limit too small is refused.
        async with project.database.transaction() as data:
            await data.projects.change(project.project_id, {"pinned_size": size})

    first = await _write(by_person, project, "a" * 300, pinned=True)
    await _write(by_person, project, "b" * 300, pinned=True)
    await limit(500)
    told = await _told(await project.begin(await project.thread("Gates")))
    heading, entry, more, _ = told
    assert heading.startswith("Pinned")
    assert entry.startswith(f"- {first}, ")
    assert more == "There are more, entries of the project: 1 (1 of them pinned)."
    await limit(0)
    more, _ = await _told(await project.begin(await project.thread("Cars")))
    assert more == "There are more, entries of the project: 2 (2 of them pinned)."


async def test_the_text_comes_with_the_first_step_alone(
    project: Any, by_person: MemoryByPerson, turns: Turns
) -> None:
    await _write(by_person, project, "Write tests.", pinned=True)
    run = await project.begin(await project.thread())
    briefing = await run.family.begin(run.root)
    assert briefing.from_memory is not None
    step = Step(number=1, message=b"[]")
    add = AddStep(agent_id=run.root, turn=briefing.turn, step=step, takes=())
    await turns.add_step(add)
    assert await _told(run) == []
