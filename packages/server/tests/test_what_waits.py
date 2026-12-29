"""What waits for a person is one list over all runs."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

from httpx import AsyncClient

from agent_xt_common.messaging.tree import AskVerdict
from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.domain.runs.runs import Runs
from agent_xt_server.domain.tree.verdicts import Verdicts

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
    verdicts: Verdicts,
    work: Work,
) -> None:
    assert await _list(api) == []
    project = await projects.enter("parking", "Parking")
    thread = await threads.open(project.id, "Count cars", None)
    run_id = await threads.enter(thread.id, "Count.", "engineer")
    first = await work(run_id)
    for call_id, command in (("a", "make"), ("b", "make harm")):
        await verdicts.ask(_asks(first, call_id, command))
    # Its turn goes on, so nobody can decide yet.
    assert await _list(api) == []
    await first.wait("a", "b")
    second = await work(await runs.start("Alone.", "engineer"))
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
    of_thread = ("place", "thread_id", "thread", "project_id", "project")
    assert [question[name] for name in of_thread] == [None] * 5
    # One project can be asked for alone.
    other = await projects.enter("trains", None)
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
