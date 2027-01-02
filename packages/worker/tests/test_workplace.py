"""Agents of one run change files in their copies, through the whole system."""

from __future__ import annotations

import asyncio
import subprocess
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic_ai.exceptions import ModelConnectionError
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.messaging.turns import (
    CloseCopy,
    RemoveReadingCopy,
    Task,
    Workplace,
)
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.containers import Containers
from benethos_officina_worker.turns.closing import close_copy
from given_copies import copies_of
from given_messages import given
from running_git import run_git

BeginOn = Callable[..., Awaitable[str]]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
Script = dict[str, list[list[tuple[str, dict[str, str]]]]]


@pytest.fixture
def copies(tmp_path: Path) -> Path:
    folder = tmp_path / "copies"
    folder.mkdir()
    return folder


class Played:
    """A stand-in for the model. For each task it makes calls, one after another."""

    def __init__(self, script: Script) -> None:
        self._script = script
        # What the last calls of each task gave back.
        self.said: dict[str, list[str]] = {}

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        first = messages[0].parts[0]
        assert isinstance(first, UserPromptPart)
        # The record of the thread can stand before it.
        task = str(first.content).splitlines()[-1]
        returned = [
            str(part.content)
            for part in messages[-1].parts
            if isinstance(part, ToolReturnPart)
        ]
        self.said.setdefault(task, []).extend(returned)
        number = sum(isinstance(one, ModelResponse) for one in messages)
        if number < len(self._script[task]):
            return ModelResponse(
                [ToolCallPart(*call) for call in self._script[task][number]]
            )
        return ModelResponse([TextPart(f"{task} is done")])


async def _run(
    api: httpx.AsyncClient, begin_on: BeginOn, folder: Path, kind: str
) -> tuple[Any, Any]:
    """Run the task ``root`` until it ends and return the agents and the events."""
    run_id = await begin_on(folder, "root", kind)
    # Runs with containers take long while all the checks run at once.
    async with asyncio.timeout(240):
        while (await api.get(f"/api/runs/{run_id}")).json()["state"] not in (
            "finished",
            "failed",
        ):
            await asyncio.sleep(0.02)
    agents = await api.get(f"/api/runs/{run_id}/agents")
    events = await api.get(f"/api/runs/{run_id}/events")
    return agents.json(), events.json()


def _spawn(kind: str, task: str) -> tuple[str, dict[str, str]]:
    return "spawn_agent", {"type": kind, "task": task}


async def test_agents_share_a_copy_or_have_one_of_their_own(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
    begin_on: BeginOn,
) -> None:
    look = [("read_file", {"path": "shared.txt"})]
    model = Played(
        {
            "root": [
                [("write_file", {"path": "shared.txt", "text": "one"})],
                [_spawn("change-reviewer", "first"), _spawn("change-reviewer", "next")],
                [_spawn("engineer", "own")],
                look,
            ],
            # Both work in the copy of the root.
            "first": [[("write_file", {"path": "first.txt", "text": "1"})]],
            "next": [look, [("write_file", {"path": "next.txt", "text": "2"})]],
            "own": [
                look,
                [("write_file", {"path": "shared.txt", "text": "other"})],
            ],
        }
    )
    async with (
        run_worker(model, trial_repository, copies),
        run_worker(model, trial_repository, copies),
    ):
        agents, events = await _run(api, begin_on, trial_repository, "engineer")
    assert [agent["state"] for agent in agents] == ["finished"] * 4
    assert model.said["next"][0] == "1\tone"
    # Its copy holds what the root has committed, and that is nothing.
    assert model.said["own"][0] == "There is no file shared.txt."
    assert model.said["root"][-1] == "1\tone"
    # What the root and the two in its copy did is one branch.
    stored = [event for event in events if event["kind"] == "branch_stored"]
    by_agent = {event["agent_id"]: event["data"] for event in stored}
    assert by_agent.keys() == {agents[0]["id"], agents[3]["id"]}
    root = by_agent[agents[0]["id"]]
    assert root["origin"] is None
    files = run_git(trial_repository, "ls-tree", "--name-only", root["branch"])
    assert {"shared.txt", "first.txt", "next.txt"} <= set(files.splitlines())
    assert run_git(trial_repository, "show", f"{root['branch']}:shared.txt") == "one"
    # The branch of the one below went into the copy above it, which is told so.
    own = by_agent[agents[3]["id"]]
    assert own["origin"] == agents[0]["id"]
    assert f"stored in the branch {own['branch']}." in model.said["root"][-2]
    # The root merged nothing, and it hears so once. The two in its copy do not.
    (told,) = [one for one in events if one["kind"] == "agent_reminded"]
    assert told["agent_id"] == agents[0]["id"]
    assert f"- {own['branch']}\n" in told["data"]["text"]["text"]
    # What it did not merge lies beside its work.
    of_root = [one for one in events if one["agent_id"] == agents[0]["id"]]
    left = of_root[-2]["data"]
    assert left == {"branch": own["branch"], "commit": own["commit"], "origin": None}
    assert run_git(trial_repository, "show", f"{own['branch']}:shared.txt") == "other"
    # Both events come before the end of the agent.
    kinds = [one["kind"] for one in of_root]
    assert kinds[-3:] == ["branch_stored", "branch_left", "agent_finished"]
    # The working state of the person is as it was, and the copies are gone.
    assert run_git(trial_repository, "status", "--short") == ""
    assert list(copies.iterdir()) == []


async def test_agents_share_the_part_for_work_in_between(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
    begin_on: BeginOn,
) -> None:
    def write(name: str) -> tuple[str, dict[str, str]]:
        return "write_file", {"path": name, "text": name, "place": "temp"}

    def read(name: str) -> tuple[str, dict[str, str]]:
        return "read_file", {"path": name, "place": "temp"}

    in_copy = ("write_file", {"path": "new.txt", "text": "words"})
    model = Played(
        {
            "root": [
                [write("notes.txt"), in_copy],
                [_spawn("change-reviewer", "check"), _spawn("engineer", "own")],
                [read("findings.txt")],
            ],
            "check": [[read("notes.txt")], [write("findings.txt")]],
            # One with a workplace of its own sees nothing of it.
            "own": [[read("notes.txt")]],
        }
    )
    async with run_worker(model, trial_repository, copies):
        _, events = await _run(api, begin_on, trial_repository, "engineer")
        await _closed(copies)
    assert model.said["check"][0] == "1\tnotes.txt"
    assert model.said["root"][-1] == "1\tfindings.txt"
    assert model.said["own"] == ["There is no file notes.txt."]
    (branch,) = [
        one["data"]["branch"] for one in events if one["kind"] == "branch_stored"
    ]
    changed = run_git(trial_repository, "diff", "--name-only", f"HEAD..{branch}")
    assert changed == "new.txt"


async def test_two_runs_that_begin_at_once_work_in_one_new_repository(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    open_line: OpenLine,
    tmp_path: Path,
    copies: Path,
) -> None:
    repositories = tmp_path / "repositories"
    repositories.mkdir()
    first = await open_line(name="fees", makes_repository=True)
    project = (await api.get("/api/projects")).json()[0]
    path = f"/api/projects/{project['id']}/threads"
    other = (await api.post(path, json={"title": "Other"})).json()["id"]
    look = ("read_file", {"path": "one.txt"})
    model = Played(
        {
            "one": [[("write_file", {"path": "one.txt", "text": "1"})]],
            "two": [[("write_file", {"path": "two.txt", "text": "2"})]],
            "next": [[look]],
        }
    )
    for thread, task in ((first.url, "one"), (f"/api/threads/{other}", "two")):
        body = {"task": task, "type": "engineer"}
        assert (await api.post(f"{thread}/runs", json=body)).status_code == 201
    workers = [
        run_worker(model, tmp_path, copies, repositories=repositories) for _ in "ab"
    ]
    async with workers[0], workers[1]:
        await first.enter("next", "engineer")
        assert await first.ended() == ["finished", "finished"]
        async with asyncio.timeout(20):
            while not (runs := (await api.get(f"/api/threads/{other}/runs")).json())[0][
                "branch"
            ]:
                await asyncio.sleep(0.02)
    (repository,) = repositories.iterdir()
    assert repository.name == project["repository"]
    runs += await first.runs()
    start = run_git(repository, "rev-parse", "main")
    assert [run["start_commit"] == start for run in runs] == [True, True, False]
    # Each has its own work, and the next run of a thread goes on with it.
    branches = [run["branch"] for run in runs[:2]]
    files = [run_git(repository, "ls-tree", "--name-only", one) for one in branches]
    assert files == ["two.txt", "one.txt"]
    assert model.said["next"] == ["1\t1"]


async def _closed(copies: Path) -> None:
    """Wait until no copy is left."""
    async with asyncio.timeout(20):
        while list(copies.iterdir()):
            await asyncio.sleep(0.02)


async def _branches(api: httpx.AsyncClient, run_id: str) -> dict[str, Any]:
    events = (await api.get(f"/api/runs/{run_id}/events")).json()
    stored = [event for event in events if event["kind"] == "branch_stored"]
    return {event["agent_id"]: event["data"] for event in stored}


async def test_the_work_of_agents_that_wait_is_kept_when_the_run_is_stopped(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
    begin_on: BeginOn,
) -> None:
    """The copy of the child goes into the one of its parent, and that is next."""
    ask = ("ask_above", {"question": "Why?", "tried": "Nothing."})
    model = Played(
        {
            "root": [
                [("write_file", {"path": "root.txt", "text": "1"})],
                [_spawn("engineer", "own")],
                [ask],
            ],
            "own": [[("write_file", {"path": "own.txt", "text": "2"})], [ask]],
        }
    )
    run_id = await begin_on(trial_repository, "root", "engineer")
    async with run_worker(model, trial_repository, copies):
        async with asyncio.timeout(20):
            while not (await api.get(f"/api/runs/{run_id}/agents")).json()[0][
                "question"
            ]:
                await asyncio.sleep(0.02)
        assert len([one for one in copies.iterdir() if one.is_dir()]) == 2
        await api.post(f"/api/runs/{run_id}/stop")
        await _closed(copies)
        async with asyncio.timeout(5):
            while len(await _branches(api, run_id)) < 2:
                await asyncio.sleep(0.02)
    root, own = (await api.get(f"/api/runs/{run_id}/agents")).json()
    assert (root["state"], own["state"]) == ("stopped", "stopped")
    branches = await _branches(api, run_id)
    assert branches[own["id"]]["origin"] == root["id"]
    # The root was stopped before it could merge that branch.
    events = (await api.get(f"/api/runs/{run_id}/events")).json()
    (left,) = [event for event in events if event["kind"] == "branch_left"]
    assert (left["agent_id"], left["data"]["origin"]) == (root["id"], None)
    assert left["data"]["branch"] == branches[own["id"]]["branch"]
    assert run_git(trial_repository, "show", f"{left['data']['branch']}:own.txt") == "2"
    name = branches[root["id"]]["branch"]
    assert run_git(trial_repository, "show", f"{name}:root.txt") == "1"
    assert run_git(trial_repository, "status", "--short") == ""


async def test_the_work_of_an_agent_that_failed_is_kept(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
    begin_on: BeginOn,
) -> None:
    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if len(messages) > 1:
            raise RuntimeError
        call = ToolCallPart("write_file", {"path": "new.txt", "text": "words"})
        return ModelResponse([call])

    async with run_worker(answer, trial_repository, copies):
        (agent,), _ = await _run(api, begin_on, trial_repository, "engineer")
        await _closed(copies)
    assert agent["state"] == "failed"
    name = run_git(
        trial_repository, "branch", "--list", "officina/*", "--format=%(refname:short)"
    )
    assert run_git(trial_repository, "show", f"{name}:new.txt") == "words"


@pytest.mark.confirm_within(5)
async def test_a_copy_that_a_lost_worker_did_not_close_is_closed_by_the_next(
    api: httpx.AsyncClient,
    worker: WorkerConnection,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
    begin_on: BeginOn,
) -> None:
    ask = ("ask_above", {"question": "Why?", "tried": "Nothing."})
    write = ("write_file", {"path": "new.txt", "text": "words"})
    model = Played({"root": [[write], [ask]]})
    run_id = await begin_on(trial_repository, "root", "engineer")
    async with run_worker(model, trial_repository, copies):
        async with asyncio.timeout(20):
            while not (await api.get(f"/api/runs/{run_id}/agents")).json()[0][
                "question"
            ]:
                await asyncio.sleep(0.02)
    await api.post(f"/api/runs/{run_id}/stop")
    taken = await worker.next_task(5)
    # The first worker can have stopped before it confirmed the turn. What the run was
    # given to read goes too.
    while taken is not None and isinstance(taken.task, (Task, RemoveReadingCopy)):
        await taken.confirm()
        taken = await worker.next_task(5)
    assert taken is not None
    assert isinstance(taken.task, CloseCopy)
    # It stores the branch and removes the copy, and then it is gone.
    lost = Copies(Repositories(trial_repository.parent), copies).made_from(
        taken.task.source
    )
    stored = (await close_copy(lost, taken.task, taken.attempt)).branch
    assert stored is not None
    assert list(copies.iterdir()) == []
    async with run_worker(model, trial_repository, copies), asyncio.timeout(10):
        while not (branches := await _branches(api, run_id)):
            await asyncio.sleep(0.02)
    (data,) = branches.values()
    assert (data["branch"], data["commit"]) == (stored.branch, stored.commit)


def test_a_copy_that_cannot_be_closed_is_let_go_at_the_third_attempt(
    trial_repository: Path, copies: Path, caplog: pytest.LogCaptureFixture
) -> None:
    copy = given(Workplace, owner=uuid4(), origin=None)
    task = CloseCopy(id=uuid4(), run_id=uuid4(), source=None, workplace=copy)
    held = copies_of(trial_repository, copies)
    opened = held.open(task.run_id, copy, new=True).working_copy
    (opened / "new.txt").write_text("words")
    remove_folder(trial_repository / ".git")
    for attempt in (1, 2):
        with pytest.raises(CopyError):
            asyncio.run(close_copy(held, task, attempt))
    closed = asyncio.run(close_copy(held, task, 3))
    (kept,) = copies.iterdir()
    assert closed.branch is None
    assert closed.kept is not None
    assert closed.kept.folder == kept.name
    # The whole path stands in the log alone.
    assert str(kept) in caplog.text
    assert (kept / "working-copy" / "new.txt").read_text() == "words"


def test_a_copy_is_let_go_whatever_goes_wrong(
    trial_repository: Path,
    copies: Path,
    caplog: pytest.LogCaptureFixture,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fails(*_: object) -> None:
        raise RuntimeError("private words")

    copy = given(Workplace, owner=uuid4(), origin=None)
    task = CloseCopy(id=uuid4(), run_id=uuid4(), source=None, workplace=copy)
    held = copies_of(trial_repository, copies)
    held.open(task.run_id, copy, new=True)
    monkeypatch.setattr(Copies, "store", fails)
    with pytest.raises(RuntimeError):
        asyncio.run(close_copy(held, task, 2))
    closed = asyncio.run(close_copy(held, task, 3))
    assert closed.kept is not None
    assert closed.kept.folder == str(copy.owner)
    assert "RuntimeError" in caplog.text
    assert "private" not in caplog.text


def test_a_worker_without_a_folder_leaves_a_copy_to_another_one(
    trial_repository: Path,
) -> None:
    copy = given(Workplace, owner=uuid4(), origin=None)
    task = CloseCopy(id=uuid4(), run_id=uuid4(), source=None, workplace=copy)
    without = copies_of(trial_repository)
    with pytest.raises(CopyError, match="no folder for workplaces"):
        asyncio.run(close_copy(without, task, 3))


async def test_commands_pass_the_check_and_run_in_the_copy(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
    containers: Containers,
    begin_on: BeginOn,
) -> None:
    lines = ("cat README.md", "git push", "echo words > new.txt", "make harm")
    model = Played({"root": [[("run_command", {"command": one})] for one in lines]})
    away = [ModelConnectionError("small", "The connection was cut.")]

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if not info.output_tools:
            return model(messages, info)
        # The same function stands in for the judge, whose provider is away at first.
        if away:
            raise away.pop()
        harm = "harm" in str(messages[0].parts[0])
        verdict = {"reason": "I say so.", "verdict": "refuse" if harm else "allow"}
        return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])

    async with run_worker(answer, trial_repository, copies, containers):
        (agent,), events = await _run(api, begin_on, trial_repository, "engineer")
    checked = [one["data"] for one in events if one["kind"] == "command_checked"]
    assert [(one["stage"], one["verdict"]) for one in checked] == [
        ("rules", "allow"),
        ("rules", "refuse"),
        ("judge", "allow"),
        ("judge", "refuse"),
    ]
    first, pushed, written, harm = model.said["root"]
    assert first.startswith("The command ended with exit code 0.")
    assert "did not run" in pushed
    assert written == "The command ended with exit code 0. It wrote nothing."
    assert "I say so." in harm
    (name,) = [
        one["data"]["branch"] for one in events if one["kind"] == "branch_stored"
    ]
    assert run_git(trial_repository, "show", f"{name}:new.txt") == "words"
    # The judge is part of what the agent used.
    used = sum(one["input_tokens"] for one in checked)
    asked = [one["data"] for one in events if one["kind"] == "model_responded"]
    assert used > 0
    assert agent["input_tokens"] == used + sum(one["input_tokens"] for one in asked)
    container = f"name=officina-{agent['id'].replace('-', '')}"
    left = subprocess.run(
        ["docker", "ps", "--all", "--quiet", "--filter", container],
        capture_output=True,
        check=True,
    )
    assert left.stdout == b""
    assert list(copies.iterdir()) == []


async def test_a_worker_without_containers_refuses_a_command(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    copies: Path,
    begin_on: BeginOn,
) -> None:
    model = Played({"root": [[("run_command", {"command": "ls ."})]]})
    async with run_worker(model, trial_repository, copies):
        (agent,), _ = await _run(api, begin_on, trial_repository, "engineer")
    assert agent["state"] == "finished"
    (said,) = model.said["root"]
    assert "This worker cannot run commands." in said


async def test_an_agent_fails_with_a_reason_when_there_is_no_copy(
    api: httpx.AsyncClient,
    run_worker: RunWorker,
    trial_repository: Path,
    open_line: Callable[..., Awaitable[Any]],
) -> None:
    # A project without a repository gives its engineer a workplace all the same.
    line = await open_line(name="parking")
    await line.enter("root", "engineer")
    async with run_worker(Played({}), trial_repository, bare=True):
        assert await line.ended() == ["failed"]
    events = await line.events()
    assert events[-1]["data"]["error"] == "CopyError"
    assert events[-1]["data"]["message"]["text"] == (
        "This worker has no folder for workplaces."
    )
