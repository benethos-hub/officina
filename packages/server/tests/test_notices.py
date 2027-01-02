"""The console of a project hears of the threads that came to rest."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import MAX_NOTICES, Mode
from benethos_officina_common.messaging.tree import Answer
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import (
    Author,
    HeldFor,
    NoticeReason,
    RunState,
    ThreadKind,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.console.briefing import write_notices
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import (
    Notice,
    RunOfThread,
    Threads,
)
from benethos_officina_server.domain.runs.line import MAX_NOTICE_RUNS
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import Messages
from given_runs import open_as_coordinator

Work = Callable[[UUID], Awaitable[Any]]
FINISHED, OPENED, RUNNING, WAITING = (
    RunState.FINISHED,
    RunState.OPENED,
    RunState.RUNNING,
    RunState.WAITING,
)


class Yard:
    """A project with its console and a thread that the coordinator opened."""

    def __init__(self, threads: Threads, work: Work, console: UUID, thread: UUID):
        self._threads = threads
        self._work = work
        self.console = console
        self.thread = thread

    async def told(self) -> list[RunOfThread]:
        """The runs of the console."""
        return await self._threads.runs(self.console)

    async def states(self) -> list[RunState]:
        return [one.state for one in await self.told()]

    async def do(self, task: str = "Count.", answer: str = "done") -> UUID:
        """Let a run of the thread work to its end."""
        run_id = await self._threads.enter(self.thread, task)
        family = await self._work(run_id)
        await family.finish(family.root, answer)
        return run_id

    async def coordinate(self) -> None:
        """Let the run that works in the console end."""
        (at_work,) = [one for one in await self.told() if one.state == OPENED]
        family = await self._work(at_work.id)
        await family.finish(family.root)


@pytest.fixture
async def yard(console: UUID, threads: Threads, work: Work, database: Database) -> Yard:
    project = (await threads.one(console)).project_id
    thread = await open_as_coordinator(database, project, "Count cars")
    return Yard(threads, work, console, thread)


async def test_a_thread_that_came_to_rest_begins_a_run_of_the_console(
    yard: Yard, threads: Threads, work: Work
) -> None:
    run_id = await yard.do(answer="There are 12.")
    (told,) = await yard.told()
    assert (told.entered_by, told.state) == (Author.SERVER, OPENED)
    (notice,) = told.notices
    assert (notice.about, notice.thread_id) == (run_id, yard.thread)
    assert (notice.reason, notice.text) == (NoticeReason.FINISHED, "There are 12.")
    assert notice.opened_by == Author.COORDINATOR
    family = await work(told.id)
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    assert briefing.type.name == "coordinator"
    assert briefing.console is not None
    assert briefing.console.notices == (
        "Thread count-cars: Count cars. Opened by you. It is at rest. Run 1 has"
        " finished with this answer:\nThere are 12."
    )
    assert "- count-cars: Count cars. " in briefing.console.overview
    assert (briefing.console.results, briefing.console.questions) == ("auto", "auto")


async def test_a_run_of_another_thread_gets_no_word_for_a_console(
    yard: Yard, threads: Threads, work: Work
) -> None:
    family = await work(await threads.enter(yard.thread, "a"))
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    assert briefing.console is None


async def test_a_thread_rests_when_nothing_of_it_begins_any_more(
    yard: Yard, threads: Threads, work: Work
) -> None:
    first, second = [await threads.enter(yard.thread, one) for one in "ab"]
    family = await work(first)
    await family.finish(family.root)
    assert await yard.told() == []
    family = await work(second)
    await threads.enter(yard.thread, "c")
    await family.fail(family.root)
    # One waits in the line, but the line is held.
    (told,) = await yard.told()
    (notice,) = told.notices
    assert (notice.about, notice.reason) == (second, NoticeReason.FAILED)
    assert notice.text == "Error: broken"


async def test_a_stopped_run_tells_and_one_taken_out_does_not(
    yard: Yard, threads: Threads, runs: Runs
) -> None:
    first, second = [await threads.enter(yard.thread, one) for one in "ab"]
    await runs.take_out(second)
    assert await yard.told() == []
    await runs.stop(first)
    (told,) = await yard.told()
    assert [(one.reason, one.text) for one in told.notices] == [
        (NoticeReason.STOPPED, "")
    ]
    text = write_notices(told.notices)
    assert text.endswith("Its line is held, since a person stopped run 1.")


async def test_notices_that_wait_together_become_one_run(
    yard: Yard, threads: Threads
) -> None:
    await threads.enter(yard.console, "Plan it.")
    ids = [await yard.do() for _ in range(3)]
    first, second = await yard.told()
    assert (first.notices, second.state) == ((), WAITING)
    assert [one.about for one in second.notices] == ids
    await yard.coordinate()
    # The run has begun, so it takes no further notice.
    late = await yard.do()
    *_, last = await yard.told()
    assert (last.state, [one.about for one in last.notices]) == (WAITING, [late])


async def _stop_while_the_console_works(
    yard: Yard, threads: Threads, runs: Runs
) -> None:
    await threads.enter(yard.console, "Plan it.")
    await runs.stop(await threads.enter(yard.thread, "Count."))


async def test_a_notice_of_a_line_that_goes_on_begins_no_run(
    yard: Yard, threads: Threads, runs: Runs
) -> None:
    await _stop_while_the_console_works(yard, threads, runs)
    await threads.go_on(yard.thread)
    assert await yard.states() == [OPENED, WAITING]
    await yard.coordinate()
    *_, past = await yard.told()
    assert (past.state, len(past.notices)) == (RunState.STOPPED, 1)
    # It counts as none that notices began, and the next one begins.
    assert (await threads.one(yard.console)).notice_runs == 0
    await yard.do()
    assert await yard.states() == [FINISHED, RunState.STOPPED, OPENED]


async def test_a_notice_of_a_line_that_is_held_begins_its_run(
    yard: Yard, threads: Threads, runs: Runs
) -> None:
    await _stop_while_the_console_works(yard, threads, runs)
    await yard.coordinate()
    assert await yard.states() == [FINISHED, OPENED]


async def test_a_run_leaves_out_the_notice_of_a_line_that_goes_on(
    yard: Yard, threads: Threads, runs: Runs, work: Work
) -> None:
    await _stop_while_the_console_works(yard, threads, runs)
    await threads.go_on(yard.thread)
    await yard.do(answer="There are 12.")
    await yard.coordinate()
    *_, told = await yard.told()
    assert (told.state, len(told.notices)) == (OPENED, 2)
    family = await work(told.id)
    briefing = await family.begin(family.root)
    assert "There are 12." in briefing.console.notices
    assert "was stopped" not in briefing.console.notices


async def test_a_question_reaches_the_console_unless_a_person_answers_all(
    yard: Yard, threads: Threads, projects: Projects, work: Work
) -> None:
    project = (await threads.one(yard.console)).project_id
    other = await threads.open(project, "Bicycles", None)
    for thread, mode in ((yard.thread, Mode.MANUAL), (other.id, Mode.AI)):
        await projects.change(project, questions=mode)
        family = await work(await threads.enter(thread, "a"))
        await family.ask(family.root, "Which ones?")
        await family.wait("ask")
    (told,) = await yard.told()
    (notice,) = told.notices
    assert (notice.reason, notice.thread_id) == (NoticeReason.ASKS, other.id)
    assert notice.text.startswith("Which ones?")


async def test_the_question_of_an_agent_below_stays_in_its_tree(
    yard: Yard, threads: Threads, work: Work
) -> None:
    family = await work(await threads.enter(yard.thread, "a"))
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.ask(child)
    await family.wait("ask", agent_id=child)
    assert await yard.told() == []


async def test_a_project_can_switch_the_notices_off(
    yard: Yard, threads: Threads, projects: Projects
) -> None:
    project = (await threads.one(yard.console)).project_id
    await projects.change(project, notices=False)
    await yard.do()
    assert await yard.told() == []


async def test_an_unknown_type_does_not_stop_the_end_of_a_run(
    yard: Yard,
    threads: Threads,
    projects: Projects,
    catalog: Any,
    caplog: pytest.LogCaptureFixture,
) -> None:
    """The type was there when the project named it."""
    project = (await threads.one(yard.console)).project_id
    await projects.change(project, coordinator="helper")
    del catalog._types["helper"]
    await yard.do()
    assert await yard.told() == []
    assert [one.state for one in await threads.runs(yard.thread)] == [FINISHED]
    assert "no type helper" in caplog.text


async def _use_up(yard: Yard) -> None:
    for _ in range(MAX_NOTICE_RUNS):
        await yard.do()
        await yard.coordinate()


async def test_a_text_of_a_person_goes_before_the_notices_that_wait(
    yard: Yard, threads: Threads, work: Work
) -> None:
    await yard.do()
    (working,) = await yard.told()
    await yard.do()
    for text in ("Stop it.", "And tell me why."):
        await threads.enter(yard.console, text)
    # A notice that comes now joins those that wait.
    await yard.do()
    line = await yard.told()
    assert [one.task for one in line[1:3]] == ["Stop it.", "And tell me why."]
    assert [one.place for one in line] == [1, 2, 3, 4]
    assert [len(one.notices) for one in line] == [1, 0, 0, 2]
    # The run that works goes on.
    assert line[0].id == working.id
    assert await yard.states() == [OPENED, WAITING, WAITING, WAITING]
    for began in range(1, 4):
        await yard.coordinate()
        states = [FINISHED] * began + [OPENED] + [WAITING] * (3 - began)
        assert await yard.states() == states
    # The coordinator knows the texts when it reads the notices.
    (told,) = [one for one in await yard.told() if one.state == OPENED]
    family = await work(told.id)
    briefing = await family.begin(family.root)
    carried = briefing.console.conversation
    assert "Stop it." in carried
    assert "And tell me why." in carried


async def test_the_newest_run_of_a_project_can_stand_before_the_notices(
    yard: Yard, threads: Threads, api: AsyncClient
) -> None:
    await yard.do()
    await yard.do()
    text = await threads.enter(yard.console, "Stop it.")
    *_, entered, notices = await yard.told()
    assert (entered.id, notices.state) == (text, WAITING)
    (listed,) = (await api.get("/api/overview/projects")).json()["projects"]
    assert datetime.fromisoformat(listed["last_run_at"]) == entered.opened_at


async def test_a_console_is_held_after_too_many_notices(
    yard: Yard, threads: Threads, database: Database, user_id: UUID
) -> None:
    await _use_up(yard)
    assert not (await threads.one(yard.console)).held
    await yard.do()
    held = await threads.one(yard.console)
    *_, before, last = await yard.told()
    assert (held.held_by, held.held_for) == (before.id, HeldFor.NOTICES)
    assert last.state == WAITING
    async with database.transaction() as data:
        (line,) = await data.waiting.held_lines(by=user_id)
    assert (line.kind, line.held_for) == (ThreadKind.CONSOLE, HeldFor.NOTICES)
    # What comes now joins the run that waits.
    await yard.do()
    assert len((await yard.told())[-1].notices) == 2
    await threads.go_on(yard.console)
    assert (await yard.states())[-1] == OPENED
    released = await threads.one(yard.console)
    assert (released.held, released.notice_runs) == (False, 1)


async def test_a_text_of_a_person_sets_the_count_back(
    yard: Yard, threads: Threads, work: Work, messages: Messages
) -> None:
    await _use_up(yard)
    await yard.do()
    await threads.enter(yard.console, "Go on.")
    *_, text, notices = await yard.told()
    assert (text.task, text.state, notices.state) == ("Go on.", OPENED, WAITING)
    assert (await threads.one(yard.console)).notice_runs == 0
    await yard.coordinate()
    assert (await threads.one(yard.console)).notice_runs == 1
    # So does one that reaches the coordinator while it works, and an answer.
    (at_work,) = [one for one in await yard.told() if one.state == OPENED]
    family = await work(at_work.id)
    await messages.write(family.root, "Look closer.")
    assert (await threads.one(yard.console)).notice_runs == 0


async def test_an_answer_to_the_coordinator_sets_the_count_back(
    yard: Yard, threads: Threads, work: Work, messages: Messages
) -> None:
    await yard.do()
    (told,) = await yard.told()
    family = await work(told.id)
    await family.ask(family.root, "Is it right?")
    await family.wait("ask")
    assert (await threads.one(yard.console)).notice_runs == 1
    await messages.send_as_person(Answer(to=family.root, text="Yes."))
    assert (await threads.one(yard.console)).notice_runs == 0
    # The question of the console itself is no notice.
    assert len(await yard.told()) == 1


async def test_a_coordinator_that_fails_holds_its_console(
    yard: Yard, threads: Threads, work: Work
) -> None:
    await yard.do()
    (told,) = await yard.told()
    family = await work(told.id)
    await family.fail(family.root)
    assert (await threads.one(yard.console)).held_for == HeldFor.FAILURE
    for _ in range(2):
        await yard.do()
    _, waiting = await yard.told()
    assert (waiting.state, len(waiting.notices)) == (WAITING, 2)


def _notice(place: int, text: str) -> Notice:
    return Notice(
        run_id=uuid4(),
        thread_id=uuid4(),
        about=uuid4(),
        reason=NoticeReason.FINISHED,
        text=text,
        time=datetime.now(UTC),
        thread="Count cars",
        short="count-cars",
        opened_by=Author.COORDINATOR,
        place=place,
    )


@pytest.mark.parametrize("reason", NoticeReason)
def test_every_reason_of_a_notice_has_words(reason: NoticeReason) -> None:
    text = write_notices([replace(_notice(1, "Why."), reason=reason)])
    assert text.startswith("Thread count-cars: Count cars. Opened by you. ")
    assert text.endswith("\nWhy.")


@pytest.mark.parametrize(("count", "whole"), [(2, True), (5, True), (30, True)])
def test_long_notices_are_shortened_alike(count: int, whole: bool) -> None:
    text = write_notices([_notice(place, "a" * 4_000) for place in range(count)])
    assert len(text) <= MAX_NOTICES
    assert text.count("Opened by you.") == count
    assert ("left out" in text) != whole


def test_the_oldest_of_too_many_notices_are_left_out() -> None:
    text = write_notices([_notice(place, "a" * 4_000) for place in range(200)])
    assert len(text) <= MAX_NOTICES
    assert text.startswith("The oldest ")
    assert "Run 199 has finished" in text
