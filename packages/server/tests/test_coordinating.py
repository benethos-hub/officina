"""The coordinator of a project asks the server to do something with its threads."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.console import (
    AddTask,
    AnswerThread,
    AskConsole,
    CloseThread,
    ConsoleAnswer,
    ConsoleRequest,
    Done,
    ListThreads,
    MessageThread,
    Mode,
    OpenThread,
    ReadThread,
    ReleaseThread,
)
from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_common.messaging.tree import Answer, NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import AgentState, Author, RunState, ThreadState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Thread, Threads
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import Messages

Work = Callable[[UUID], Awaitable[Any]]
OPEN = OpenThread(title="Count cars", task="Count them.")


class Coordinator:
    """The agent in the console of a project, moved by hand."""

    def __init__(
        self, console: Console, threads: Threads, family: Any, project_id: UUID
    ) -> None:
        self._console = console
        self._threads = threads
        self.family = family
        self._step = 2
        self.project_id = project_id
        self.agent_id: UUID = family.root

    def call(self, request: ConsoleRequest) -> AskConsole:
        self._step += 2
        return AskConsole(
            agent_id=self.agent_id,
            turn=self.family.turn_of(self.agent_id),
            step=self._step,
            call_id="a",
            request=request,
        )

    async def ask(self, request: ConsoleRequest) -> ConsoleAnswer:
        return await self._console.ask(self.call(request))

    async def told(self, request: ConsoleRequest) -> str:
        answer = await self.ask(request)
        assert isinstance(answer, Done), answer
        return answer.text

    async def refused(self, request: ConsoleRequest) -> str:
        answer = await self.ask(request)
        assert isinstance(answer, NotAllowed), answer
        return answer.reason

    async def thread(self, short: str = "count-cars") -> Thread:
        threads = await self._threads.of_project(self.project_id)
        return next(one for one in threads if one.short == short)

    async def finish(self, answer: str = "done") -> None:
        await self.family.finish(self.agent_id, answer)


@pytest.fixture
async def coordinator(
    console: UUID, threads: Threads, work: Work, console_requests: Console
) -> Coordinator:
    """A coordinator that has begun with a text of a person."""
    family = await work(await threads.enter(console, "Know how many cars there are."))
    project_id = (await threads.one(console)).project_id
    return Coordinator(console_requests, threads, family, project_id)


async def test_a_coordinator_opens_a_thread_with_its_first_task(
    coordinator: Coordinator, threads: Threads
) -> None:
    text = await coordinator.told(OPEN)
    assert "Its short name is count-cars." in text
    assert "It has begun." in text
    thread = await coordinator.thread()
    assert (thread.title, thread.opened_by) == ("Count cars", Author.COORDINATOR)
    (run,) = await threads.runs(thread.id)
    assert (run.task, run.state) == ("Count them.", RunState.OPENED)
    assert run.entered_by == Author.COORDINATOR


async def test_a_request_that_comes_again_does_nothing_twice(
    coordinator: Coordinator, console_requests: Console, threads: Threads
) -> None:
    call = coordinator.call(OPEN)
    first, second = await asyncio.gather(
        console_requests.ask(call), console_requests.ask(call)
    )
    assert first == second == await console_requests.ask(call)
    assert len(await threads.of_project(coordinator.project_id)) == 2
    # The same id for something else gets no answer that belongs to the first.
    other = call.model_copy(update={"request": ListThreads()})
    assert isinstance(await console_requests.ask(other), NotAllowed)
    # What was refused stays refused.
    asked = coordinator.call(ReadThread(thread="another"))
    refused = await console_requests.ask(asked)
    await threads.open(coordinator.project_id, "Another", None)
    assert await console_requests.ask(asked) == refused


async def test_a_thread_beyond_the_limit_waits(
    coordinator: Coordinator, projects: Projects, threads: Threads
) -> None:
    await projects.change(coordinator.project_id, threads_at_work=1)
    await coordinator.told(OPEN)
    text = await coordinator.told(OpenThread(title="Bicycles", task="Count them."))
    assert "It waits in line." in text
    listed = await coordinator.told(ListThreads())
    assert listed.splitlines() == [
        "- bicycles: Bicycles. Opened by you. It waits for its place, since enough"
        " threads are at work. Tasks that wait in its line: 1.",
        "- count-cars: Count cars. Opened by you. Run 1 is at work.",
    ]


async def test_a_coordinator_adds_a_task_and_reads_what_came_of_it(
    coordinator: Coordinator, threads: Threads, work: Work
) -> None:
    await coordinator.told(OPEN)
    thread = await coordinator.thread()
    text = await coordinator.told(ReadThread(thread="count-cars"))
    assert "No run of it has begun yet." in text
    assert "It waits in line." in await coordinator.told(
        AddTask(thread="count-cars", task="Count them again.")
    )
    family = await work((await threads.runs(thread.id))[0].id)
    answer = "There are 12. " * 200
    await family.finish(family.root, answer)
    text = await coordinator.told(ReadThread(thread="count-cars"))
    assert "Run 1, finished.\nIts task: Count them." in text
    # The record shortens an answer. The last one is there as a whole.
    assert f"The answer of run 1:\n{answer}" in text
    assert "Run 2 is at work." in text


async def test_a_coordinator_reads_the_branch_of_a_thread_once(
    coordinator: Coordinator, threads: Threads, work: Work, database: Database
) -> None:
    await coordinator.told(OPEN)
    (run,) = await threads.runs((await coordinator.thread()).id)
    family = await work(run.id)
    async with database.transaction() as data:
        await data.runs.set_branch(run.id, "one", "0a" * 20)
    await family.finish(family.root)
    text = await coordinator.told(ReadThread(thread="count-cars"))
    assert "Its work lies in the branch one." in text
    # What the record says of it is for an agent that goes on with the work.
    assert text.count("branch") == 1


async def test_a_held_line_goes_on_when_the_coordinator_says_so(
    coordinator: Coordinator, threads: Threads, work: Work
) -> None:
    await coordinator.told(OPEN)
    thread = await coordinator.thread()
    assert "Nothing holds" in await coordinator.told(ReleaseThread(thread="count-cars"))
    family = await work((await threads.runs(thread.id))[0].id)
    await family.fail(family.root)
    added = await coordinator.told(AddTask(thread="count-cars", task="Again."))
    assert "release_thread" in added
    held = "Its line is held, since run 1 failed."
    assert held in await coordinator.told(ListThreads())
    await coordinator.told(ReleaseThread(thread="count-cars"))
    assert [one.state for one in await threads.runs(thread.id)] == [
        RunState.FAILED,
        RunState.OPENED,
    ]


async def test_the_coordinator_reads_that_a_person_stopped_a_run(
    coordinator: Coordinator, threads: Threads, runs: Runs, work: Work
) -> None:
    await coordinator.told(OPEN)
    thread = await coordinator.thread()
    await coordinator.told(AddTask(thread="count-cars", task="Again."))
    first, second = await threads.runs(thread.id)
    await (family := await work(first.id)).begin(family.root)
    await runs.stop(first.id)
    # One that a person takes out of the line does not hold it.
    await runs.take_out(second.id)
    held = "Its line is held, since a person stopped run 1."
    assert held in await coordinator.told(ListThreads())
    text = await coordinator.told(ReadThread(thread="count-cars"))
    assert held in text
    assert "Run 1, stopped by a person.\nIts task: Count them." in text
    assert "Run 2" not in text


async def test_a_text_of_the_coordinator_reaches_the_agent_at_work(
    coordinator: Coordinator, threads: Threads, work: Work
) -> None:
    message = MessageThread(thread="count-cars", text="Bicycles too.")
    await coordinator.told(OPEN)
    await coordinator.told(message)
    thread = await coordinator.thread()
    family = await work((await threads.runs(thread.id))[0].id)
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    (written,) = briefing.messages
    assert written.text == "The coordinator of the project writes:\n\nBicycles too."
    await family.finish(family.root)
    assert "Use add_task." in await coordinator.refused(message)


async def test_the_coordinator_answers_the_question_of_a_thread(
    coordinator: Coordinator, threads: Threads, work: Work, messages: Messages
) -> None:
    answer = AnswerThread(thread="count-cars", answer="All of them.")
    await coordinator.told(OPEN)
    thread = await coordinator.thread()
    assert "has no question" in await coordinator.refused(answer)
    family = await work((await threads.runs(thread.id))[0].id)
    await family.ask(family.root, "Which cars?")
    await family.wait("ask")
    assert "It asks: Which cars?" in await coordinator.told(ListThreads())
    assert "The whole question:\nWhich cars?" in await coordinator.told(
        ReadThread(thread="count-cars")
    )
    await coordinator.told(answer)
    assert await family.state() == AgentState.READY
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    assert briefing.results is not None
    assert briefing.results.results[0].text == "All of them."


async def test_the_coordinator_reads_that_a_run_is_paused_and_why(
    coordinator: Coordinator, threads: Threads, work: Work
) -> None:
    await coordinator.told(OPEN)
    thread = await coordinator.thread()
    family = await work((await threads.runs(thread.id))[0].id)
    assert "paused" not in await coordinator.told(ListThreads())
    for call in ("a", "b", "c"):
        await family.spawn(call)
    first, second, third = await family.children()
    for child, reason in ((first, "money"), (second, "money"), (third, None)):
        await family.begin(child)
        await family.pause(child, reason or "provider_away")
    spent = (
        "An agent of it is paused, since the money for its model is used up. It waits"
        " until a person lets it go on."
    )
    away = (
        "An agent of it is paused, since the provider of its model is away. It goes on"
        " by itself when that is over."
    )
    # Each reason stands there once, however many agents have it.
    for request in (ListThreads(), ReadThread(thread="count-cars")):
        text = await coordinator.told(request)
        assert f"Run 1 is at work. {spent} {away}" in text


async def test_an_answer_that_comes_too_late_is_no_failure(
    coordinator: Coordinator, threads: Threads, work: Work, messages: Messages
) -> None:
    await coordinator.told(OPEN)
    thread = await coordinator.thread()
    family = await work((await threads.runs(thread.id))[0].id)
    await family.ask(family.root, "Which cars?")
    await family.wait("ask")
    await messages.send_as_person(Answer(to=family.root, text="The red ones."))
    late = AnswerThread(thread="count-cars", answer="All of them.")
    assert "answered already" in await coordinator.told(late)


async def test_a_person_alone_answers_when_the_project_says_so(
    coordinator: Coordinator, projects: Projects, threads: Threads, work: Work
) -> None:
    await projects.change(coordinator.project_id, questions=Mode.MANUAL)
    await coordinator.told(OPEN)
    family = await work((await threads.runs((await coordinator.thread()).id))[0].id)
    await family.ask(family.root)
    await family.wait("ask")
    answer = AnswerThread(thread="count-cars", answer="All of them.")
    assert "a person answers" in await coordinator.refused(answer)
    assert await family.state() == AgentState.WAITING


async def test_a_task_opens_a_closed_thread_again(
    coordinator: Coordinator, threads: Threads
) -> None:
    await coordinator.told(OPEN)
    close = CloseThread(thread="count-cars", take_result=False)
    assert "still has its turn" in await coordinator.told(close)
    assert (await coordinator.thread()).state == ThreadState.CLOSED
    assert "closed already" in await coordinator.told(close)
    text = await coordinator.told(AddTask(thread="count-cars", task="Again."))
    assert text.startswith("The thread is open again. The task is entered. It waits in")
    # Nothing of it was confirmed.
    assert "confirmed" not in text
    thread = await coordinator.thread()
    assert (thread.state, thread.result) == (ThreadState.OPEN, None)
    runs = await threads.runs(thread.id)
    assert [one.task for one in runs] == ["Count them.", "Again."]


@pytest.mark.parametrize(
    ("fields", "told", "listed"),
    [
        (
            {"makes_repository": False, "remote": "https://git.example/yard"},
            "does not move the branch",
            True,
        ),
        # Such a project has no start that could lack the result.
        (
            {"makes_repository": False, "repository": None},
            "stays in the files of the project",
            False,
        ),
        (
            {
                "makes_repository": False,
                "remote": "https://git.example/yard",
                "git_server": GitServer.FORGEJO,
            },
            "Its result is pushed to the Git server",
            False,
        ),
    ],
)
async def test_a_result_is_taken_when_nothing_of_the_thread_works(
    fields: Any,
    told: str,
    listed: bool,
    coordinator: Coordinator,
    projects: Projects,
    threads: Threads,
    work: Work,
) -> None:
    await projects.change(coordinator.project_id, **fields)
    await coordinator.told(OPEN)
    take = CloseThread(thread="count-cars", take_result=True)
    assert "not final" in await coordinator.refused(take)
    thread = await coordinator.thread()
    family = await work((await threads.runs(thread.id))[0].id)
    await family.finish(family.root)
    assert told in await coordinator.told(take)
    known = await coordinator.told(ListThreads())
    assert ("Its result was not brought into the start" in known) == listed


async def test_no_word_of_a_person_lets_the_coordinator_take_a_result(
    coordinator: Coordinator,
    projects: Projects,
    threads: Threads,
    work: Work,
    messages: Messages,
) -> None:
    """A person who confirms each result does it at the thread, not in the console."""
    await projects.change(coordinator.project_id, results=Mode.MANUAL)
    await coordinator.told(OPEN)
    thread = await coordinator.thread()
    family = await work((await threads.runs(thread.id))[0].id)
    await family.finish(family.root)
    asked = "The result of count-cars is right. Do I take it?"
    await coordinator.family.ask(coordinator.agent_id, asked)
    await coordinator.family.wait("ask")
    yes = Answer(to=coordinator.agent_id, text="Yes, take count-cars.")
    await messages.send_as_person(yes)
    await coordinator.family.begin(coordinator.agent_id)
    take = CloseThread(thread="count-cars", take_result=True)
    assert "a person confirms every result" in await coordinator.told(take)
    known = await coordinator.thread()
    assert (known.state, known.result) == (ThreadState.OPEN, None)
    # It gives a thread up by itself.
    await coordinator.told(CloseThread(thread="count-cars", take_result=False))
    assert (await coordinator.thread()).state == ThreadState.CLOSED


async def test_a_coordinator_reaches_its_project_alone(
    coordinator: Coordinator, projects: Projects, threads: Threads
) -> None:
    other = await projects.enter("other")
    await threads.open(other.id, "Secret plans", None)
    # Its own console is no thread that it works on either.
    for short in ("secret-plans", "console"):
        for request in (
            AddTask(thread=short, task="a"),
            ReadThread(thread=short),
            CloseThread(thread=short, take_result=True),
        ):
            assert "has no thread" in await coordinator.refused(request)
    assert await coordinator.told(ListThreads()) == "The project has no thread yet."


async def test_another_agent_is_refused(
    coordinator: Coordinator,
    projects: Projects,
    threads: Threads,
    work: Work,
    console_requests: Console,
) -> None:
    """One works in another thread, and the type of the other lacks the tools."""
    thread = await threads.open(coordinator.project_id, "Cars", None)
    ids = [await threads.enter(thread.id, "a", "coordinator")]
    other = await projects.enter("other", coordinator="helper")
    (console,) = await threads.of_project(other.id)
    ids.append(await threads.enter(console.id, "a"))
    for run_id in ids:
        family = await work(run_id)
        call = coordinator.call(ListThreads())
        call = call.model_copy(update={"agent_id": family.root})
        answer = await console_requests.ask(call)
        assert isinstance(answer, NotAllowed)
        assert "Only the coordinator" in answer.reason


async def test_a_turn_that_is_over_gets_nothing(
    coordinator: Coordinator, console_requests: Console, threads: Threads
) -> None:
    call = coordinator.call(OPEN)
    await coordinator.finish()
    assert await console_requests.ask(call) == TurnOver()
    assert len(await threads.of_project(coordinator.project_id)) == 1


async def test_a_long_list_of_threads_is_cut(
    coordinator: Coordinator, threads: Threads
) -> None:
    for number in range(80):
        await threads.open(coordinator.project_id, f"{number} " + "a" * 190, None)
    listed = await coordinator.told(ListThreads())
    assert len(listed) <= 16_000
    assert listed.splitlines()[-1].endswith("more are left out.")


async def test_a_coordinator_without_a_memory_keeps_no_notes(
    coordinator: Coordinator,
    by_person: MemoryByPerson,
    threads: Threads,
    console: UUID,
    work: Work,
) -> None:
    await by_person.write_note(coordinator.project_id, "Ask Ann.")
    await coordinator.finish()
    family = await work(await threads.enter(console, "Go on."))
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    assert briefing.console is not None
    # The list is there, and it is empty for a type that reads nothing.
    project, _, rest = briefing.console.overview.partition("\n\n")
    name = f"yard_{coordinator.project_id}"
    assert project.startswith(
        f"The project has the repository {name}. The system made it."
    )
    assert rest == (
        "The threads of the project:\nThe project has no thread yet.\n\n"
        "Your notes, the one changed last first:\nYou keep no note yet."
    )
