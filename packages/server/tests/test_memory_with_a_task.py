"""Pinned entries and the points of a thread come with the task of an agent."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import PointKind, TakeInPoint
from benethos_officina_common.messaging.turns import AddStep, Briefing, Step
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.memory.by_person import MemoryByPerson, NewEntry
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given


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
    heading, entry, _, listed, of_thread, *points = await _told(run)
    assert heading == "Pinned for every task of this project:"
    assert entry.startswith(
        f"- {pinned}, convention: Write tests. A person wrote it on"
    )
    assert of_thread.startswith("From this thread, the newest first")
    # What only is offered to the project counts for nobody but the coordinator.
    assert points == [f"- {second}, fact: Cars.", f"- {first}, fact: Two gates."]
    # Nothing is left, so nothing is counted.
    assert listed.endswith(", convention: Speak English.")

    # An agent of another thread gets the entries alone.
    other = await _told(await project.begin(await project.thread("Gates")))
    assert other[0] == heading
    assert other[-1] == listed
    assert len(other) == 4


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
            fields = {"pinned_size": size, "directory_size": 0}
            await data.projects.change(project.project_id, fields)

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


async def test_the_directory_lists_what_is_not_pinned(
    project: Any, by_person: MemoryByPerson
) -> None:
    pinned = await _write(by_person, project, "Write tests.", pinned=True)
    old = await _write(by_person, project, "\n" + "a" * 300 + "\nMore.")
    new = await _write(by_person, project, "Round up.", line="Read before a fee.")
    told = await _told(await project.begin(await project.thread()))
    assert told[1].startswith(f"- {pinned}, ")
    assert told[2:] == [
        "The memory of this project holds these entries, the newest first, each with"
        " what it is for. read_point returns one in full.",
        f"- {new}, convention: Read before a fee.",
        f"- {old}, convention: {'a' * 114} [...]",
    ]
    # The coordinator gets it too.
    coordinator, _ = await project.coordinate()
    assert f"- {new}, convention: Read before a fee." in await _told(coordinator)


async def test_the_directory_has_a_size_and_counts_the_others(
    project: Any, by_person: MemoryByPerson, projects: Projects
) -> None:
    for text in ("One.", "Two.", "Three."):
        await _write(by_person, project, text)
    await projects.change(project.project_id, directory_size=60)
    told = await _told(await project.begin(await project.thread()))
    assert [line.rsplit(" ", 1)[1] for line in told[1:3]] == ["Three.", "Two."]
    assert told[3] == "There are more, entries of the project: 1."
    assert "search_memory finds" in told[4]


async def test_the_page_shows_the_directory_that_an_agent_gets(
    project: Any, by_person: MemoryByPerson, projects: Projects, api: AsyncClient
) -> None:
    url = f"/api/projects/{project.project_id}/memory/directory"
    empty = {
        "lines": [],
        "size": 0,
        "most": 2_000,
        "left_out": 0,
        "whole": 0,
        "by_subject": None,
        "out_of_use": [],
        "being_written": False,
        "failed_run_id": None,
    }
    assert (await api.get(url)).json() == empty
    await _write(by_person, project, "Write tests.", pinned=True)
    for text in ("One.", "Two."):
        await _write(by_person, project, text)
    broken = NewEntry(kind=PointKind.FINDING, text="The gate\nis broken.")
    finding = await by_person.write(project.project_id, broken)
    await projects.change(project.project_id, directory_size=70)
    shown = (await api.get(url)).json()
    assert shown["lines"][0] == {
        "id": finding,
        "kind": "finding",
        "outcome": "open",
        "line": "The gate",
    }
    assert (shown["whole"], shown["left_out"], shown["most"]) == (1, 1, 70)
    told = await _told(await project.begin(await project.thread()))
    lines = told[3 : 3 + len(shown["lines"])]
    written = [
        f"- {one['id']}, {one['kind']}{_in_brackets(one['outcome'])}: {one['line']}"
        for one in shown["lines"]
    ]
    assert lines == written
    assert shown["size"] == len("\n".join(lines)) + 1
    assert told[3 + len(lines)] == "There are more, entries of the project: 1."


def _in_brackets(outcome: str | None) -> str:
    return "" if outcome is None else f" ({outcome})"


async def test_no_project_has_no_directory(api: AsyncClient) -> None:
    answer = await api.get(f"/api/projects/{uuid4()}/memory/directory")
    assert answer.status_code == 404


async def test_a_point_of_the_thread_shows_its_line_and_comes_once(
    project: Any, by_person: MemoryByPerson
) -> None:
    thread = await project.thread()
    run = await project.begin(thread)
    await run.mark(text="Two gates.", line="Read before you open a gate.")
    await run.mark(text="Cars.")
    await run.family.finish(run.root)
    later = await project.begin(thread)
    told = await _told(later)
    await later.family.finish(later.root)
    assert [line.split(": ")[1] for line in told[1:]] == [
        "Cars.",
        "Read before you open a gate.",
    ]
    offers = {one.text: one.id for one in await project.entries()}
    coordinator, _ = await project.coordinate()
    take = TakeInPoint(point=offers["Two gates."], text=None, reason="", replaces=None)
    await coordinator.told(take)
    told = await _told(await project.begin(thread))
    # The entry stands in the directory, so the point it was made from does not.
    assert sum("open a gate" in line for line in told) == 1


async def test_the_text_comes_with_the_first_step_alone(
    project: Any, by_person: MemoryByPerson, turns: Turns
) -> None:
    await _write(by_person, project, "Write tests.", pinned=True)
    run = await project.begin(await project.thread())
    briefing = await run.family.begin(run.root)
    assert briefing.from_memory is not None
    step = given(Step, number=1, message=b"[]")
    add = given(AddStep, agent_id=run.root, turn=briefing.turn, step=step, takes=())
    await turns.add_step(add)
    assert await _told(run) == []
