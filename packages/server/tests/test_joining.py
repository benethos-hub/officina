"""Agents bring a confirmed result together with a start that moved on."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from pydantic import TypeAdapter

from benethos_officina_common.messaging.outcomes import Checked, Joined
from benethos_officina_common.messaging.turns import BringIn, BroughtIn, NothingToDo
from benethos_officina_common.texts import TextWithFiles
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.copies import source_of
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.joining import check_task
from benethos_officina_server.domain.runs.runs import Runs
from given_messages import usual
from given_runs import open_as_coordinator

ONE, TWO, START = "0a" * 20, "0b" * 20, "0c" * 20
JOINED, AGAIN = "0d" * 20, "0e" * 20
DONE = Joined(start_is_in=True, tests="passed")
YardOf = Callable[..., Awaitable[Any]]


@pytest.fixture
def catalog() -> Catalog:
    """The types of the repository, with the two that bring results in."""
    return read_catalog(Path(__file__).resolve().parents[3] / "config")


@pytest.fixture
async def yard(yard_of: YardOf) -> Any:
    return await yard_of(makes_repository=True, notices=False)


class Bringing:
    """What a worker answers to the tasks to bring a result in."""

    def __init__(self, yard: Any, results: Results) -> None:
        self._yard = yard
        self._results = results

    async def task(self) -> BringIn:
        (task,) = await self._yard.handed_out()
        assert isinstance(task, BringIn)
        return task

    async def answer(self, task: BringIn, state: str, **more: Any) -> None:
        fields = {"task": task.id, "state": state, "branch": "main"} | more
        await self._results.brought_in(
            BroughtIn.model_validate(usual(BroughtIn) | fields)
        )


@pytest.fixture
def bringing(yard: Any, results: Results) -> Bringing:
    return Bringing(yard, results)


async def _beside(
    yard: Any, bringing: Bringing, commit: str = ONE, thread: UUID | None = None
) -> UUID:
    """Take the result of a thread that the start cannot go forward to."""
    thread = thread or await yard.thread(f"Work {commit[:4]}")
    await yard.run(thread, commit)
    await yard.close(thread)
    task = await bringing.task()
    assert (task.commit, task.joins) == (commit, None)
    await bringing.answer(task, "beside")
    return thread


async def _runs(yard: Any, thread: UUID) -> list[Any]:
    found: list[Any] = (await yard.api.get(f"/api/threads/{thread}/runs")).json()
    return found


async def test_a_project_is_not_archived_while_a_result_is_on_its_way(
    yard: Any, bringing: Bringing
) -> None:
    thread = await yard.thread("Count")
    await yard.run(thread, ONE)
    await yard.close(thread)
    task = await bringing.task()
    url = f"/api/projects/{yard.project_id}/archive"
    refused = await yard.api.post(url)
    assert refused.status_code == 409, "a worker still brings the result in"
    said = "The project has open work. Results that are on their way: 1."
    assert refused.json()["detail"] == said

    # An agent brings it together with the start. Its run counts too.
    await bringing.answer(task, "beside")
    refused = await yard.api.post(url)
    assert refused.json()["detail"] == (
        "The project has open work. Runs at work: 1. Results that are on their way: 1."
    )
    await yard.end(await yard.begin_last(thread), JOINED, DONE, "Both are in.")
    await bringing.answer(await bringing.task(), "brought_in")
    assert (await yard.api.post(url)).status_code == 200


@pytest.mark.parametrize("name", ["integrator", "checker"])
async def test_nobody_brings_together_without_a_workplace_of_its_own(
    name: str,
    yard: Any,
    bringing: Bringing,
    catalog: Catalog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    workflow = catalog.workflow_of_server("bring-together")
    assert workflow is not None and workflow.reviewer is not None
    kind = catalog.type(workflow.lead if name == "integrator" else workflow.reviewer)
    assert kind is not None
    changed = kind.model_copy(update={"workplace": "parent"})
    monkeypatch.setitem(catalog._types, kind.name, changed)
    thread = await _beside(yard, bringing)
    result = await yard.result(thread)
    assert (result["state"], result["reason"]) == ("beside", "no_agent")
    assert await yard.handed_out() == []


async def test_an_agent_brings_a_result_together_with_the_start(
    yard: Any, bringing: Bringing, database: Database
) -> None:
    thread = await _beside(yard, bringing)
    other = await yard.thread("Other")
    await yard.run(other, TWO)
    await yard.close(other)
    result = await yard.result(thread)
    assert (result["state"], result["start_branch"]) == ("joining", "main")
    assert await yard.state(thread) == "closed"
    # The other result waits until this one is through.
    assert await yard.handed_out() == []

    run = (await _runs(yard, thread))[-1]
    assert (run["entered_by"], run["start_commit"]) == ("server", ONE)
    assert ONE in run["task"]
    family = await yard.begin_last(thread)
    briefing = await family.begin(family.root)
    assert not isinstance(briefing, NothingToDo)
    assert (briefing.type.name, briefing.ends) == ("integrator", "joining")
    assert briefing.workflow is not None
    assert briefing.workflow.name == "bring-together"
    assert "Its answer: done" in str(briefing.record)
    # It begins with a commit that its task names.
    assert "This run begins with" not in str(briefing.record)
    async with database.transaction() as data:
        source = await source_of(data, family.run_id)
    assert source is not None
    # What it makes counts only once it is in.
    assert (source.commit, source.thread_branch) == (ONE, None)

    await yard.end(family, JOINED, DONE, "Both are in.")
    task = await bringing.task()
    assert (task.commit, task.joins) == (JOINED, ONE)
    await bringing.answer(task, "brought_in")
    result = await yard.result(thread)
    assert (result["state"], result["commit"]) == ("brought_in", JOINED)
    assert await yard.state(thread) == "closed"
    assert (await bringing.task()).commit == TWO


async def test_a_second_agent_checks_what_the_first_one_did_on_its_own(
    yard: Any, bringing: Bringing
) -> None:
    thread = await _beside(yard, bringing)
    family = await yard.begin_last(thread)
    await yard.end(family, JOINED, DONE, "I solved one conflict.")
    checked = {"start": START, "files": ("fees.py",)}
    await bringing.answer(await bringing.task(), "to_check", **checked)
    assert (await yard.result(thread))["state"] == "joining"

    run = (await _runs(yard, thread))[-1]
    assert run["start_commit"] == JOINED
    for named in (ONE, START, JOINED, "fees.py"):
        assert named in run["task"]
    family = await yard.begin_last(thread)
    briefing = await family.begin(family.root)
    assert not isinstance(briefing, NothingToDo)
    assert (briefing.type.name, briefing.ends) == ("integration-reviewer", "check")
    (agent,) = await family.agents()
    # What it changes in its copy counts for nothing.
    assert agent.workplace is not None
    assert not agent.workplace.keeps_work

    await yard.end(family, None, Checked(verdict="yes"), "Nothing is lost.")
    task = await bringing.task()
    assert (task.commit, task.joins) == (JOINED, None)
    await bringing.answer(task, "brought_in")
    assert (await yard.result(thread))["state"] == "brought_in"


@pytest.mark.parametrize(
    ("names", "more", "cut"),
    [(3, False, False), (3, True, True), (100, False, True)],
)
def test_the_task_of_a_check_fits_into_a_briefing(
    names: int, *, more: bool, cut: bool
) -> None:
    files = tuple(f"{number:03}{'x' * 197}" for number in range(names))
    task = check_task(JOINED, ONE, START, files, more=more, in_doubt=True)
    TypeAdapter(TextWithFiles).validate_python(task)
    assert ("and more files. Compare with Git." in task) == cut
    assert f"  - 000{'x' * 197}\n" in task


@pytest.mark.parametrize(
    ("outcome", "reason"),
    [
        (Joined(start_is_in=False, tests="none"), "gave_up"),
        (Joined(start_is_in=True, tests="failed"), "tests_failed"),
        (None, "not_finished"),
        # It ends with what is not asked of it.
        (Checked(verdict="yes"), "not_finished"),
    ],
)
async def test_a_start_stays_when_the_first_agent_does_not_get_there(
    outcome: Any,
    reason: str,
    yard: Any,
    bringing: Bringing,
    threads: Threads,
    database: Database,
) -> None:
    thread = await _beside(yard, bringing)
    await yard.end(await yard.begin_last(thread), JOINED, outcome, "They clash.")
    assert await yard.result(thread) == {
        "state": "beside",
        "taken": True,
        "commit": ONE,
        "start_branch": "main",
        "reason": reason,
        "said": "They clash.",
        "confirmed_by_user": yard.user,
        "request_to_merge": None,
        "counts_to": None,
    }
    # It is open, and nothing holds its line.
    assert await yard.state(thread) == "open"
    path = f"/api/projects/{yard.project_id}/threads/page"
    page = (await yard.api.get(path, params={"state": "outside"})).json()
    assert [one["id"] for one in page["threads"]] == [str(thread)]
    assert await yard.handed_out() == []
    run_id = await threads.enter(thread, "Do it in another way.", "engineer")
    assert await yard.result(thread) is None
    async with database.transaction() as data:
        run = await data.runs.one(run_id)
        source = await source_of(data, run_id)
    assert run is not None
    assert run.state == "opened"
    # The run goes on with the work of the thread, not with what the agent left.
    assert source is not None
    assert source.branch == ONE[:4]


@pytest.mark.parametrize("verdict", ["no", "unsure", None])
async def test_a_start_stays_when_the_second_agent_does_not_say_yes(
    verdict: Any, yard: Any, bringing: Bringing
) -> None:
    thread = await _beside(yard, bringing)
    await yard.end(await yard.begin_last(thread), JOINED, DONE, "Both are in.")
    checked = {"start": START, "files": ("fees.py",)}
    await bringing.answer(await bringing.task(), "to_check", **checked)
    outcome = None if verdict is None else Checked(verdict=verdict)
    await yard.end(await yard.begin_last(thread), None, outcome, "A test is gone.")
    result = await yard.result(thread)
    reasons = {"no": "refused", "unsure": "unsure", None: "not_finished"}
    assert (result["state"], result["reason"]) == ("beside", reasons[verdict])
    assert (result["commit"], result["said"]) == (ONE, "A test is gone.")
    assert await yard.handed_out() == []

    # Asked for once more, the work itself is taken, or what nobody has judged.
    path = f"/api/threads/{thread}/bring-in"
    assert (await yard.api.post(path)).json()["state"] == "closed"
    task = await bringing.task()
    assert (task.commit, task.joins) == (
        (JOINED, ONE) if verdict is None else (ONE, None)
    )


async def test_a_second_agent_looks_when_the_tests_could_not_run(
    yard: Any, bringing: Bringing
) -> None:
    thread = await _beside(yard, bringing)
    not_run = Joined(start_is_in=True, tests="not_run")
    await yard.end(await yard.begin_last(thread), JOINED, not_run, "There is no Go.")
    task = await bringing.task()
    assert (task.joins, task.in_doubt) == (ONE, True)
    await bringing.answer(task, "to_check", start=START)
    run = (await _runs(yard, thread))[-1]
    assert "the tests could not run" in run["task"]
    assert "In these files" not in run["task"]
    yes = Checked(verdict="yes")
    await yard.end(await yard.begin_last(thread), None, yes, "They fit.")
    task = await bringing.task()
    assert (task.commit, task.joins, task.in_doubt) == (JOINED, None, False)


async def test_a_run_that_fails_or_is_stopped_opens_the_thread_again(
    yard: Any, bringing: Bringing, runs: Runs
) -> None:
    first = await _beside(yard, bringing)
    second = await yard.thread("Other")
    await yard.run(second, TWO)
    await yard.close(second)
    family = await yard.begin_last(first)
    await family.fail(family.root)
    result = await yard.result(first)
    assert (result["reason"], result["said"]) == ("not_finished", "Error: broken")
    # The next result has its turn.
    await bringing.answer(await bringing.task(), "beside")
    await runs.stop((await yard.begin_last(second)).run_id)
    result = await yard.result(second)
    assert (result["reason"], result["said"]) == ("not_finished", None)
    for thread in (first, second):
        shown = (await yard.api.get(f"/api/threads/{thread}")).json()
        assert (shown["state"], shown["held_by"]) == ("open", None)


async def test_a_run_that_is_taken_out_of_the_line_leaves_the_result_out(
    yard_of: YardOf, results: Results, threads: Threads, runs: Runs
) -> None:
    yard = await yard_of(makes_repository=True, notices=False, threads_at_work=1)
    bringing = Bringing(yard, results)
    thread, busy = await yard.thread("One"), await yard.thread("Two")
    await yard.run(thread, ONE)
    await yard.close(thread)
    await threads.enter(busy, "a", "engineer")
    await bringing.answer(await bringing.task(), "beside")
    waiting = (await _runs(yard, thread))[-1]
    assert waiting["state"] == "waiting"
    await runs.take_out(UUID(waiting["id"]))
    assert (await yard.result(thread))["reason"] == "not_finished"
    assert await yard.state(thread) == "open"


async def test_a_start_that_moves_again_and_again_is_left_alone(
    yard: Any, bringing: Bringing
) -> None:
    thread = await _beside(yard, bringing)
    for commit, begins_at in ((JOINED, ONE), (AGAIN, JOINED)):
        run = (await _runs(yard, thread))[-1]
        assert (run["start_commit"], ONE in run["task"]) == (begins_at, True)
        await yard.end(await yard.begin_last(thread), commit, DONE, "Both are in.")
        task = await bringing.task()
        # It is always held against the work that was confirmed.
        assert (task.commit, task.joins) == (commit, ONE)
        await bringing.answer(task, "beside")
    result = await yard.result(thread)
    assert (result["reason"], result["said"]) == ("moved_again", None)
    # A person who asks again gives it two more rounds.
    await yard.api.post(f"/api/threads/{thread}/bring-in")
    await bringing.answer(await bringing.task(), "beside")
    assert (await yard.result(thread))["state"] == "joining"


async def test_the_work_of_the_thread_must_be_in_what_the_agent_left(
    yard: Any, bringing: Bringing
) -> None:
    first = await _beside(yard, bringing)
    await yard.end(await yard.begin_last(first), JOINED, DONE, "Both are in.")
    await bringing.answer(await bringing.task(), "lost")
    assert (await yard.result(first))["reason"] == "work_missing"
    # Neither is it there when the agent left no commit.
    second = await _beside(yard, bringing, TWO)
    await yard.end(await yard.begin_last(second), None, DONE, "Both are in.")
    assert (await yard.result(second))["reason"] == "work_missing"


async def test_a_check_is_not_left_out_when_somebody_asks_again(
    yard: Any, bringing: Bringing
) -> None:
    """A worker could not compare. What the agent did is still not looked at."""
    thread = await _beside(yard, bringing)
    await yard.end(await yard.begin_last(thread), JOINED, DONE, "Both are in.")
    await bringing.answer(await bringing.task(), "failed")
    assert await yard.state(thread) == "closed"
    await yard.api.post(f"/api/threads/{thread}/bring-in")
    task = await bringing.task()
    assert (task.commit, task.joins) == (JOINED, ONE)


async def test_the_coordinator_hears_only_of_a_result_that_stayed_out(
    yard_of: YardOf, results: Results, database: Database
) -> None:
    yard = await yard_of(makes_repository=True)
    bringing = Bringing(yard, results)
    listed = (await yard.api.get(f"/api/projects/{yard.project_id}/threads")).json()
    (console,) = [one["id"] for one in listed if one["kind"] == "console"]

    async def told() -> list[Any]:
        return [one for run in await _runs(yard, console) for one in run["notices"]]

    thread = await open_as_coordinator(database, yard.project_id, "Count")
    await _beside(yard, bringing, thread=thread)
    before = len(await told())
    family = await yard.begin_last(thread)
    assert len(await told()) == before
    gave_up = Joined(start_is_in=False, tests="none")
    await yard.end(family, None, gave_up, "Both want another fee.")
    *_, last = await told()
    assert len(await told()) == before + 1
    assert last["reason"] == "stayed_out"
    assert last["text"].endswith("Both want another fee.")
