"""A run of a thread gets a record of the runs before it."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messaging.turns import MAX_RECORD, Briefing
from benethos_officina_common.states import Author, RunState
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.record import (
    RECORD_OF_A_RUN,
    write_record,
)
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.shared.records import EarlierRun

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


async def test_the_files_that_a_run_saved_are_named_in_its_record() -> None:
    names = tuple(f"list-{number}.csv" for number in range(12))
    runs = [
        EarlierRun(1, "a", RunState.FINISHED, "Done.", files=names),
        EarlierRun(2, "b", RunState.FINISHED, "Done.", files=("fees.csv",)),
    ]
    first, second = write_record("t", runs).split("\n\n")[1:]
    assert first.endswith(
        "It saved these files of the project: " + ", ".join(names[:10]) + " and 2 more"
    )
    assert second.endswith("It saved these files of the project: fees.csv")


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


async def test_the_next_run_gets_the_end_of_a_long_answer(
    thread: UUID, threads: Threads, work: Work
) -> None:
    asked = "Look at the code. " + "x" * 1_500 + " Then tell me."
    answer = "Four files. " + "y" * 1_700 + " Shall I open a thread for the whole code?"
    family = await work(await threads.enter(thread, asked))
    await family.begin(family.root)
    await family.finish(family.root, answer)
    record = (await _briefing(await work(await threads.enter(thread, "Yes.")))).record
    assert record is not None
    assert f"Its task: {asked}\nIts answer: {answer}" in record


def test_the_newest_answer_and_text_of_a_person_stay_when_others_go() -> None:
    server = [
        EarlierRun(place, "Told.", RunState.FAILED, None, (), Author.SERVER)
        for place in range(4, 60)
    ]
    spoken = EarlierRun(3, "p" * 2_000 + " Go on?", RunState.FAILED, None)
    answered = EarlierRun(2, "b", RunState.FINISHED, "c" * 3_000 + " Shall I?")
    earlier = [EarlierRun(1, "a", RunState.FINISHED, "b"), answered, spoken, *server]
    record = _with_newest(earlier)
    assert len(record) <= MAX_RECORD
    assert answered.answer is not None
    assert answered.answer in record
    assert spoken.task in record
    assert [f"Run {place}," in record for place in (1, 4, 59)] == [False, False, True]


@pytest.mark.parametrize("branches", [0, 10])
@pytest.mark.parametrize("size", [3_900, 16_000])
def test_a_record_of_the_longest_texts_fits_and_keeps_the_ends(
    size: int, branches: int
) -> None:
    names = tuple("n" * 200 for _ in range(branches))
    answered = EarlierRun(
        1, "t" * size, RunState.FINISHED, "a" * size + " Shall I?", names
    )
    spoken = EarlierRun(2, "t" * size + " Go on?", RunState.FAILED, None, names)
    for earlier in ([answered], [answered, spoken]):
        record = _with_newest(earlier)
        assert len(record) <= MAX_RECORD
        # Many long names of branches leave room for the newest run alone.
        if branches == 0:
            assert " Shall I?" in record
        assert earlier[-1] is answered or " Go on?" in record
    if branches == 0 and size == 3_900:
        assert answered.answer is not None
        assert answered.answer in _with_newest([answered])


def _with_newest(earlier: list[EarlierRun]) -> str:
    # A name of a branch has at most 200 characters, and the text around it fewer.
    return write_record("t" * 200, earlier, "w" * 500, sizes=RECORD_OF_A_RUN)


def _earlier(count: int, size: int) -> list[EarlierRun]:
    return [
        EarlierRun(number, "t" * size, RunState.FINISHED, "a" * size)
        for number in range(1, count + 1)
    ]


def test_a_long_task_and_a_long_answer_are_cut() -> None:
    record = write_record("t", _earlier(1, 16_000))
    assert record.count("[The middle is missing. The text was too long.]") == 2
    assert record.count("t") < 1_050 < record.count("a") < 1_550


def test_the_oldest_runs_are_left_out_of_a_long_record() -> None:
    record = write_record("t" * 200, _earlier(9, 16_000))
    assert len(record) <= MAX_RECORD
    assert "7 runs are left out." in record
    assert [f"Run {number}," in record for number in (1, 7, 8, 9)] == [
        False,
        False,
        True,
        True,
    ]
    # Six of these fit, and a seventh does not.
    assert "left out" not in write_record("t", _earlier(6, 450))
    assert "One run is left out." in write_record("t", _earlier(7, 450))


def test_the_branches_of_unfinished_work_are_named_up_to_a_number() -> None:
    names = tuple(f"branch-{number}" for number in range(12))
    record = write_record("t", [EarlierRun(1, "a", RunState.FAILED, None, names)])
    assert record.endswith(
        "did not finish lies in: " + ", ".join(names[:10]) + " and 2 more"
    )
