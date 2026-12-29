"""A run of a thread gets a record of the runs before it."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest

from agent_xt_common.messaging.turns import MAX_RECORD, Briefing
from agent_xt_common.states import RunState
from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.record import write_record
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.domain.runs.runs import Runs
from agent_xt_server.shared.records import EarlierRun

Work = Callable[[UUID], Awaitable[Any]]


@pytest.fixture
async def thread(projects: Projects, threads: Threads) -> UUID:
    project = await projects.enter("parking", instructions="Write English.")
    return (await threads.open(project.id, "Count cars", None)).id


async def _briefing(family: Any, agent_id: UUID | None = None) -> Briefing:
    briefing = await family.begin(agent_id or family.root)
    assert isinstance(briefing, Briefing)
    return briefing


async def test_the_record_holds_the_runs_that_began(
    thread: UUID, threads: Threads, runs: Runs, work: Work
) -> None:
    tasks = ("How many?", "Taken out.", "Which ones?", "Where?")
    first, second, third, fourth = [await threads.enter(thread, one) for one in tasks]
    family = await work(first)
    assert (await _briefing(family)).record is None
    await runs.take_out(second)
    await family.finish(family.root, "Seven.")
    family = await work(third)
    await family.fail(family.root)
    await threads.go_on(thread)
    record = (await _briefing(await work(fourth))).record
    assert record == (
        "The thread has the title: Count cars\n\n"
        "Run 1, finished.\nIts task: How many?\nIts answer: Seven.\n\n"
        "Run 3, failed.\nIts task: Which ones?"
    )


async def test_a_child_gets_the_instructions_and_no_record(
    thread: UUID, threads: Threads, work: Work
) -> None:
    first, second = [await threads.enter(thread, one) for one in ("a", "b")]
    family = await work(first)
    await family.spawn("one")
    (child,) = await family.children()
    await _briefing(family, child)
    # The answer of the first agent counts and not that of its child.
    await family.finish(child, "of the child")
    await family.finish(family.root, "of the first agent")
    family = await work(second)
    await family.spawn("one")
    (child,) = await family.children()
    of_root, of_child = await _briefing(family), await _briefing(family, child)
    assert of_root.record is not None
    assert "of the first agent" in of_root.record
    assert "of the child" not in of_root.record
    assert of_child.record is None
    assert [of_root.instructions, of_child.instructions] == ["Write English."] * 2


async def test_without_a_thread_there_is_neither(runs: Runs, work: Work) -> None:
    briefing = await _briefing(await work(await runs.start("a")))
    assert (briefing.record, briefing.instructions) == (None, None)


async def test_a_project_without_instructions_gives_none(
    projects: Projects, threads: Threads, work: Work
) -> None:
    project = await projects.enter("reading")
    thread = await threads.open(project.id, "Read", None)
    briefing = await _briefing(await work(await threads.enter(thread.id, "a")))
    assert briefing.instructions is None


def _earlier(count: int, size: int) -> list[EarlierRun]:
    return [
        EarlierRun(number, "t" * size, RunState.FINISHED, "a" * size)
        for number in range(1, count + 1)
    ]


def test_a_long_task_and_a_long_answer_are_cut() -> None:
    record = write_record("t", _earlier(1, 16_000))
    assert record.count("[The end is missing. The text was too long.]") == 2
    task, answer = (
        line for line in record.splitlines() if "tt" in line or "aa" in line
    )
    assert len(task) < 1_000 < len(answer) < 1_500 + len("Its answer: ")


def test_the_oldest_runs_are_left_out_of_a_long_record() -> None:
    record = write_record("t" * 200, _earlier(9, 16_000))
    assert len(record) <= MAX_RECORD
    assert "The oldest 7 runs are left out." in record
    assert [f"Run {number}," in record for number in (1, 7, 8, 9)] == [
        False,
        False,
        True,
        True,
    ]
    # Six of these fit, and a seventh does not.
    assert "left out" not in write_record("t", _earlier(6, 450))
    assert "The oldest run is left out." in write_record("t", _earlier(7, 450))


def test_the_branches_of_unfinished_work_are_named_up_to_a_number() -> None:
    names = tuple(f"branch-{number}" for number in range(12))
    record = write_record("t", [EarlierRun(1, "a", RunState.FAILED, None, names)])
    assert record.endswith(
        "did not finish lies in: " + ", ".join(names[:10]) + " and 2 more"
    )
