"""Agents save files of their project, through the whole system."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.files.disk import Disk
from benethos_officina_worker.turns.files import FilesAtDisk, FilesAtServer

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
Call = tuple[str, dict[str, str]]

# What the agent of each run does before it says that it is done.
WORK: tuple[tuple[Call, ...], ...] = (
    (
        ("write_file", {"path": "fees.csv", "text": "one", "place": "temp"}),
        ("save_result", {"path": "fees.csv", "place": "temp"}),
    ),
    (
        ("list_project_files", {}),
        ("fetch_project_file", {"name": "fees.csv"}),
        ("read_file", {"path": "fees.csv", "place": "temp"}),
    ),
    (("write_file", {"path": "notes.md", "text": "two", "place": "temp"}),),
)
# Git leaves the second file of the first agent out. The second agent gives a text.
COPYING: tuple[tuple[Call, ...], ...] = (
    (
        ("write_file", {"path": "docs/Über uns.md", "text": "one"}),
        ("save_result", {"path": "docs/Über uns.md", "name": "about.md"}),
        ("write_file", {"path": ".gitignore", "text": "out/"}),
        ("write_file", {"path": "out/table.csv", "text": "1"}),
        ("save_result", {"path": "out/table.csv"}),
    ),
    (
        ("save_text", {"name": "about.md", "text": "two"}),
        ("write_file", {"path": "about.md", "text": "another"}),
        ("save_result", {"path": "about.md"}),
        ("write_file", {"path": "docs/Über uns.md", "text": "three"}),
        ("save_result", {"path": "docs/Über uns.md", "name": "about.md"}),
        ("list_project_files", {}),
    ),
)
# A person works on the file while the agent waits for an answer. It saves, looks and
# saves again. The agent of the next run knows nothing of the file.
OFFER = {"path": "offer.md", "place": "temp"}
WAITING: tuple[tuple[Call, ...], ...] = (
    (
        ("write_file", {**OFFER, "text": "one"}),
        ("save_result", OFFER),
        ("ask_above", {"question": "Is it right?", "tried": "I wrote it."}),
        ("save_result", OFFER),
        ("fetch_project_file", {"name": "offer.md"}),
        ("read_file", OFFER),
        ("write_file", {**OFFER, "text": "by hand, two"}),
        ("save_result", OFFER),
    ),
    (
        ("write_file", {**OFFER, "text": "another offer"}),
        ("save_result", OFFER),
        ("save_result", {**OFFER, "name": "other-offer.md"}),
    ),
)

# Two agents write an offer at the same moment.
AT_ONCE: tuple[tuple[Call, ...], ...] = tuple(
    (("write_file", {**OFFER, "text": text}), ("save_result", OFFER))
    for text in ("the first offer", "another one")
)
# The second agent saves under a name that the list does not show it.
MANY_FILES: tuple[tuple[Call, ...], ...] = (
    (
        ("save_text", {"name": "offer.md", "text": "one"}),
        ("save_text", {"name": "last.md", "text": "one"}),
    ),
    (
        ("list_project_files", {}),
        ("save_text", {"name": "offer.md", "text": "two"}),
    ),
)


class Agent:
    """A stand-in for the model. It makes one call after another."""

    def __init__(self, work: tuple[tuple[Call, ...], ...] = WORK) -> None:
        self._work = work
        self.prompts: list[list[str]] = []
        self.returned: list[str] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        prompts = [
            str(part.content)
            for one in messages
            if isinstance(one, ModelRequest)
            for part in one.parts
            if isinstance(part, UserPromptPart)
        ]
        last = messages[-1].parts[-1]
        if isinstance(last, ToolReturnPart):
            self.returned.append(str(last.content))
        done = sum(isinstance(one, ModelResponse) for one in messages)
        calls = self._work[int(prompts[0].splitlines()[-1])]
        if done < len(calls):
            return ModelResponse([ToolCallPart(*calls[done])])
        if done == len(calls):
            self.prompts.append(prompts)
        else:
            self.prompts[-1] = prompts
        return ModelResponse([TextPart(f"Answer {len(prompts)}")])


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_a_saved_file_reaches_the_next_run(
    place: str,
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    for folder in ("copies", "files"):
        (tmp_path / folder).mkdir()
    line = await open_line(
        name="fees", repository=trial_repository.name, files_at=place
    )
    agent = Agent()
    for number in range(len(WORK)):
        await line.enter(str(number), "engineer")
    async with run_worker(
        agent,
        trial_repository.parent,
        tmp_path / "copies",
        repositories=trial_repository.parent,
        disk=Disk(tmp_path / "files"),
    ):
        assert await line.ended() == ["finished"] * 3
    first, second, third = await line.runs()
    (file,) = first["files"]
    assert (file["name"], file["version"], file["thread"]) == ("fees.csv", 1, "Count")
    assert second["files"] == third["files"] == []
    # The next run knows of the file and works with it.
    assert "It saved these files of the project: fees.csv" in agent.prompts[1][0]
    assert any("\nfees.csv (version 1, 3 bytes" in one for one in agent.returned)
    assert "1\tone" in agent.returned
    # The first saved something, and the second fetched its file.
    assert [len(prompts) for prompts in agent.prompts] == [1, 1, 2]
    assert "- temp: notes.md" in agent.prompts[2][1]
    assert third["answer"] == "Answer 2"
    # The timeline says why the model is asked once more.
    for place_of_run, reminded in ((0, 0), (1, 0), (2, 1)):
        kinds = [one["kind"] for one in await line.events(place_of_run)]
        assert kinds.count("agent_reminded") == reminded
    events = await line.events(2)
    (at,) = [i for i, one in enumerate(events) if one["kind"] == "agent_reminded"]
    assert events[at]["data"]["text"] == {"text": agent.prompts[2][1], "cut": False}
    kinds = [one["kind"] for one in events[at - 1 : at + 2]]
    assert kinds == ["model_responded", "agent_reminded", "model_requested"]
    on_disk = [one.name for one in (tmp_path / "files").rglob("*.csv")]
    assert on_disk == (["fees.csv"] if place == "disk" else [])
    project = (await api.get("/api/projects")).json()[0]["id"]
    content = await api.get(f"/api/projects/{project}/files/fees.csv/content")
    assert content.status_code == (200 if place == "server" else 409)


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_a_file_of_the_repository_is_saved_as_a_copy(
    place: str,
    open_line: OpenLine,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    for folder in ("copies", "files"):
        (tmp_path / folder).mkdir()
    line = await open_line(
        name="fees", repository=trial_repository.name, files_at=place
    )
    agent = Agent(COPYING)
    for number in range(len(COPYING)):
        await line.enter(str(number), "engineer")
    async with run_worker(
        agent,
        trial_repository.parent,
        tmp_path / "copies",
        repositories=trial_repository.parent,
        disk=Disk(tmp_path / "files"),
    ):
        assert await line.ended() == ["finished"] * 2
    first, second = await line.runs()
    assert {one["name"]: one["copy_of"] for one in first["files"]} == {
        "about.md": "docs/Über uns.md",
        "table.csv": None,
    }
    (again,) = second["files"]
    assert (again["version"], again["copy_of"]) == (2, "docs/Über uns.md")
    refused, _, of_another_file, *_, listed = agent.returned[-6:]
    assert "version 1 of it, from the thread Count, and you have not" in of_another_file
    assert refused == (
        "about.md is a copy of docs/Über uns.md in the repository. A change here would"
        " not reach it. Save yours under another name, or say in your answer what has"
        " to change there."
    )
    head, copied, other = listed.splitlines()
    assert head == "Results, which agents saved:"
    assert copied.startswith("about.md (version 2, 5 bytes")
    assert copied.endswith("Count, a copy of docs/Über uns.md in the repository)")
    assert other.endswith("by the thread Count)")


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_what_others_saved_is_not_lost(
    place: str,
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
) -> None:
    for folder in ("copies", "files"):
        (tmp_path / folder).mkdir()
    line = await open_line(
        name="fees", repository=trial_repository.name, files_at=place
    )
    agent = Agent(WAITING)
    for number in range(len(WAITING)):
        await line.enter(str(number), "engineer")
    (project,) = (await api.get("/api/projects")).json()
    files = f"/api/projects/{project['id']}/files"
    async with run_worker(
        agent,
        trial_repository.parent,
        tmp_path / "copies",
        repositories=trial_repository.parent,
        disk=Disk(tmp_path / "files"),
    ):
        async with asyncio.timeout(30):
            while not (waiting := (await api.get("/api/waiting")).json()):
                await asyncio.sleep(0.02)
        if place == "disk":
            (folder_of_project,) = (tmp_path / "files").iterdir()
            (folder_of_project / "offer (2).md").write_text("by hand")
        else:
            saved = await api.post(
                f"{files}/offer.md?belongs_to=results", content=b"by hand"
            )
            assert saved.status_code == 201, saved.text
        asks = f"/api/agents/{waiting[0]['agent_id']}/answer"
        assert (await api.post(asks, json={"answer": "I changed it."})).is_success
        assert await line.ended() == ["finished"] * 2
    # The agent knew its own version from the turn before.
    _, _, answered, refused, _, read, _, saved_last, *of_next = agent.returned
    assert "I changed it." in answered
    assert (
        "You know version 1 of it. Meanwhile version 2 came from a person." in refused
    )
    assert read == "1\tby hand"
    assert saved_last.endswith("as version 3.")
    _, not_seen, of_other = of_next
    assert "version 3 of it, from the thread Count, and you have not seen" in not_seen
    assert not_seen.endswith("A fetch replaces your file in temp, so rename it first.")
    assert of_other.startswith("other-offer.md was saved")


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_a_new_name_goes_to_one_of_two_agents(
    place: str,
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    for folder in ("first", "second", "files"):
        (tmp_path / folder).mkdir()
    files_at: Any = FilesAtServer if place == "server" else FilesAtDisk
    look = files_at.newest
    looked = asyncio.Barrier(2)
    looks = 0

    async def newest(self: Any, name: str) -> Any:
        """Let both agents see that the name is free before one of them saves."""
        nonlocal looks
        looks += 1
        is_first = looks <= 2
        found = await look(self, name)
        if is_first:
            assert found is None
            async with asyncio.timeout(30):
                await looked.wait()
        return found

    monkeypatch.setattr(files_at, "newest", newest)
    line = await open_line(
        name="fees", repository=trial_repository.name, files_at=place
    )
    (project,) = (await api.get("/api/projects")).json()
    url = f"/api/projects/{project['id']}"
    thread = (await api.post(f"{url}/threads", json={"title": "Other"})).json()["id"]
    other = type(line)(api, "fees", thread)
    await line.enter("0", "engineer")
    await other.enter("1", "engineer")
    agent = Agent(AT_ONCE)

    def worker(copies: str) -> AbstractAsyncContextManager[asyncio.Event]:
        return run_worker(
            agent,
            trial_repository.parent,
            tmp_path / copies,
            repositories=trial_repository.parent,
            disk=Disk(tmp_path / "files"),
        )

    async with worker("first"), worker("second"):
        for one in (line, other):
            assert await one.ended() == ["finished"]
    (file,) = (await api.get(f"{url}/files")).json()
    assert (file["name"], file["version"]) == ("offer.md", 1)
    (refused,) = [one for one in agent.returned if "not saved" in one]
    if "It is an attachment" in refused:
        # On a disk the server can hear of the first save after the second agent looked.
        assert place == "disk"
    else:
        assert f"version 1 of it, from the thread {file['thread']}, and you" in refused


@pytest.mark.parametrize("place", ["server", "disk"])
async def test_a_file_that_the_list_leaves_out_is_not_lost(
    place: str,
    api: httpx.AsyncClient,
    open_line: OpenLine,
    run_worker: RunWorker,
    trial_repository: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    told = "benethos_officina_server.domain.projects.told_files"
    monkeypatch.setattr(f"{told}._LISTED", 1)
    for folder in ("copies", "files"):
        (tmp_path / folder).mkdir()
    line = await open_line(
        name="fees", repository=trial_repository.name, files_at=place
    )
    agent = Agent(MANY_FILES)
    for number in range(len(MANY_FILES)):
        await line.enter(str(number), "engineer")
    async with run_worker(
        agent,
        trial_repository.parent,
        tmp_path / "copies",
        repositories=trial_repository.parent,
        disk=Disk(tmp_path / "files"),
    ):
        assert await line.ended() == ["finished"] * 2
    *_, listed, refused = agent.returned
    if place == "server":
        assert "offer.md" not in listed
        assert "[1 more are not shown.]" in listed
    assert "version 1 of it, from the thread Count, and you have not seen" in refused
    (project,) = (await api.get("/api/projects")).json()
    files = (await api.get(f"/api/projects/{project['id']}/files")).json()
    assert {one["name"]: one["version"] for one in files} == {
        "last.md": 1,
        "offer.md": 1,
    }
