"""What waits for a person is one list over all runs."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import datetime
from typing import Any
from uuid import UUID

from httpx import AsyncClient

from benethos_officina_common.messaging.tree import AskVerdict
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.verdicts import Verdicts

BeginRun = Callable[..., Awaitable[UUID]]
Work = Callable[[UUID], Awaitable[Any]]


async def _list(api: AsyncClient, **query: str) -> list[dict[str, Any]]:
    answer = await api.get("/api/waiting", params=query)
    assert answer.status_code == 200
    return list(answer.json())


def _asks(family: Any, call_id: str, command: str) -> AskVerdict:
    call = family._call(family.root, call_id, 2)
    return AskVerdict(**call, command=command, reason="Who knows?")


async def test_questions_and_commands_of_all_runs_are_listed(
    api: AsyncClient,
    projects: Projects,
    threads: Threads,
    runs: Runs,
    begin_run: BeginRun,
    verdicts: Verdicts,
    work: Work,
) -> None:
    assert await _list(api) == []
    project = await projects.enter("parking", makes_repository=True)
    thread = await threads.open(project.id, "Count cars", None)
    run_id = await threads.enter(thread.id, "Count.", "engineer")
    first = await work(run_id)
    for call_id, command in (("a", "make"), ("b", "make harm")):
        await verdicts.ask(_asks(first, call_id, command))
    # Its turn goes on, so nobody can decide yet.
    assert await _list(api) == []
    await first.wait("a", "b")
    second = await work(await begin_run("Alone.", "engineer"))
    await second.ask(second.root, "Which one?")
    await second.wait("ask")

    make, harm, question = await _list(api)
    since = (await first.agents())[0].created_at.isoformat()
    assert make.pop("since") > since[:19]
    assert make == {
        "agent_id": str(first.root),
        "agent": "engineer",
        "question": None,
        "command": {
            "step": 2,
            "call_id": "a",
            "command": "make",
            "reason": "Who knows?",
        },
        "run_id": str(run_id),
        "task": "Count.",
        "place": 1,
        "thread_id": str(thread.id),
        "thread": "Count cars",
        "project_id": str(project.id),
        "project": "parking",
    }
    assert harm["command"]["command"] == "make harm"
    assert question["question"] == "Which one?\n\nTried so far:\nNothing."
    assert (question["command"], question["task"]) == (None, "Alone.")
    assert (question["place"], question["project"]) == (1, "alone-1")
    # One project can be asked for alone.
    other = await projects.enter("trains")
    in_project = [make["command"], harm["command"]]
    listed = await _list(api, project=str(project.id))
    assert [one["command"] for one in listed] == in_project
    assert await _list(api, project=str(other.id)) == []
    answer = await api.get("/api/waiting", params={"project": "trains"})
    assert answer.status_code == 422

    # What was decided or ended with its run waits no more.
    await verdicts.decide(first.root, 2, "a", allowed=True)
    assert await _list(api) == [
        harm,
        question,
    ]
    await runs.stop(second.run_id)
    assert await _list(api) == [harm]


async def test_an_agent_waits_since_it_asked_last(
    api: AsyncClient,
    begin_run: BeginRun,
    work: Work,
    verdicts: Verdicts,
    stored_runs: StoredRuns,
) -> None:
    family = await work(await begin_run("Alone.", "engineer"))
    await verdicts.ask(_asks(family, "a", "make"))
    await family.wait("a")
    await verdicts.decide(family.root, 2, "a", allowed=True)
    await family.begin(family.root)
    await verdicts.ask(_asks(family, "b", "make harm"))
    await family.wait("b")
    (harm,) = await _list(api)
    *_, last = await stored_runs.events(family.run_id, after=0, limit=10)
    assert datetime.fromisoformat(harm["since"]) == last.event.time


async def test_the_question_of_a_child_waits_for_the_agent_above(
    api: AsyncClient, family: Any
) -> None:
    await family.spawn("one")
    await family.wait("one")
    (child,) = await family.children()
    await family.begin(child)
    await family.ask(child)
    await family.wait("ask", agent_id=child)
    assert await _list(api) == []


async def _lines(api: AsyncClient, **query: str) -> list[dict[str, Any]]:
    answer = await api.get("/api/waiting/lines", params=query)
    assert answer.status_code == 200
    return list(answer.json())


async def test_a_line_that_is_held_waits_when_a_run_is_behind_it(
    api: AsyncClient,
    projects: Projects,
    threads: Threads,
    work: Work,
    stored_runs: StoredRuns,
) -> None:
    project = await projects.enter("parking", makes_repository=True)
    other = await projects.enter("trains")
    thread = await threads.open(project.id, "Count cars", None)
    first = await threads.enter(thread.id, "Count.", "engineer")
    await threads.enter(thread.id, "Write it down.", "engineer")
    family = await work(first)
    # A run that waits for its turn is held up by nobody.
    assert await _lines(api) == []
    await family.requested()
    await family.fail(family.root)
    (line,) = await _lines(api)
    since = datetime.fromisoformat(line.pop("since"))
    *_, end = await stored_runs.events(first, after=0, limit=10)
    assert since == end.event.time
    assert line == {
        "thread_id": str(thread.id),
        "thread": "Count cars",
        "kind": "work",
        "project_id": str(project.id),
        "project": "parking",
        "held_by": str(first),
        "place": 1,
        "state": "failed",
        "held_for": "failure",
        "in_line": 1,
    }
    # Another run behind it does not change since when.
    await threads.enter(thread.id, "Read it.", "engineer")
    (line,) = await _lines(api, project=str(project.id))
    assert (line["in_line"], datetime.fromisoformat(line["since"])) == (2, since)
    assert await _lines(api, project=str(other.id)) == []
    # No agent waits, so the other list stays empty.
    assert await _list(api) == []

    await threads.go_on(thread.id)
    assert await _lines(api) == []


async def test_a_line_that_is_held_with_nothing_behind_it_waits_for_nobody(
    api: AsyncClient, projects: Projects, threads: Threads, runs: Runs, work: Work
) -> None:
    project = await projects.enter("parking")
    thread = await threads.open(project.id, "Count cars", None)
    first = await work(await threads.enter(thread.id, "Count.", "engineer"))
    await runs.stop(first.run_id)
    assert await _lines(api) == []
    # Whoever comes later waits from then on.
    second = await threads.enter(thread.id, "Again.", "engineer")
    (line,) = await _lines(api)
    assert (line["state"], line["in_line"]) == ("stopped", 1)
    entered = {one.id: one.opened_at for one in await threads.runs(thread.id)}
    assert datetime.fromisoformat(line["since"]) == entered[second]
