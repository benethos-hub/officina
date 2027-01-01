"""A thread is opened again after its result went to a Git server, a real one.

What the next runs leave stays here until somebody takes it. What happens to it then
follows from what became of the first request.
"""

from __future__ import annotations

import asyncio
import itertools
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any

import httpx
import pytest
from pydantic import SecretStr
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.shared.containers import Containers

pytestmark = pytest.mark.example_config


def _engineer() -> Callable[[list[ModelMessage], AgentInfo], ModelResponse]:
    """Stand in for the model. Each run writes a file, and each request gets a text."""
    numbers = itertools.count(1)

    def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if "end_request_to_merge" in {one.name for one in info.output_tools}:
            text = {"text": "It adds a file."}
            return ModelResponse([ToolCallPart("end_request_to_merge", text)])
        if isinstance(messages[-1].parts[-1], ToolReturnPart):
            return ModelResponse([TextPart("It is written.")])
        file = {"path": f"{next(numbers)}.txt", "text": "a"}
        return ModelResponse([ToolCallPart("write_file", file)])

    return answer


class Scene:
    """A thread whose project names a repository at the Git server."""

    def __init__(self, api: httpx.AsyncClient, line: Any, server: Any, name: str):
        self._api = api
        self.line = line
        self._server = server
        self._path = f"/repos/{server.user}/{name}"

    async def work(self) -> dict[str, Any]:
        """Let a run of the thread write a file, and return the run."""
        await self.line.enter("Write.", "engineer")
        assert (await self.line.ended())[-1] == "finished"
        return dict((await self.line.runs())[-1])

    async def post(self, what: str, **body: Any) -> int:
        answer = await self._api.post(f"{self.line.url}/{what}", json=body or None)
        return answer.status_code

    async def take(self) -> dict[str, Any]:
        """Close the thread with its result. Return the result once it is settled."""
        assert await self.post("close", take_result=True) == 200
        async with asyncio.timeout(120):
            while True:
                result = (await self._api.get(self.line.url)).json()["result"]
                if result["state"] not in {"waiting", "requesting"}:
                    assert result["state"] == "requested", result
                    return dict(result)
                await asyncio.sleep(0.02)

    def request(self, number: int) -> Any:
        return self._server.get("GET", f"{self._path}/pulls/{number}")

    def count_requests(self) -> int:
        return len(self._server.get("GET", f"{self._path}/pulls?state=all"))

    def commits(self, number: int) -> list[str]:
        """Return the commits that a request shows, the newest first."""
        found = self._server.get("GET", f"{self._path}/pulls/{number}/commits")
        return [one["sha"] for one in found]

    async def merge(self, number: int, how: str) -> None:
        """Merge a request. Soon after a push the server refuses that for a moment."""
        path = f"{self._path}/pulls/{number}/merge"
        async with asyncio.timeout(30):
            while self._server.ask("POST", path, {"Do": how}).status_code != 200:
                await asyncio.sleep(0.1)

    def refuse(self, number: int) -> None:
        closed = {"state": "closed"}
        self._server.get("PATCH", f"{self._path}/pulls/{number}", closed)

    def start(self) -> str:
        """Return where the branch stands that threads start from."""
        found = self._server.get("GET", f"{self._path}/branches/main")
        return str(found["commit"]["id"])


@pytest.fixture
def without_tls(git_server: Any) -> list[str]:
    return [git_server.address.removeprefix("http://")]


@pytest.fixture
async def scene(
    api: httpx.AsyncClient,
    open_line: Callable[..., Awaitable[Any]],
    run_worker: Callable[..., AbstractAsyncContextManager[asyncio.Event]],
    trial_repository: Path,
    git_server: Any,
    sandbox_image: str,
    tmp_path: Path,
) -> AsyncIterator[Scene]:
    source, copies = tmp_path / "repositories" / "parking", tmp_path / "copies"
    source.parent.mkdir()
    copies.mkdir()
    trial_repository.rename(source)
    with git_server.new_repository() as name:
        token: SecretStr = git_server.new_token(name)
        address = git_server.remote(name)
        sent = git_server.git(source, "push", address, "main", token=token)
        assert sent.returncode == 0
        git_server.wait_for_branch(name, "main")
        fields = {"repository": "parking", "remote": address}
        line = await open_line(name="parking", git_server="forgejo", **fields)
        (project,) = (await api.get("/api/projects")).json()
        credential = {"user": git_server.user, "secret": token.get_secret_value()}
        url = f"/api/projects/{project['id']}/credential"
        assert (await api.put(url, json=credential)).status_code == 200
        # A worker without containers opens no request.
        containers = Containers(sandbox_image)
        try:
            async with run_worker(
                _engineer(), copies, copies, containers, repositories=source.parent
            ):
                yield Scene(api, line, git_server, name)
        finally:
            for folder in copies.iterdir():
                containers.remove(f"officina-{folder.stem.replace('-', '')}")


async def test_later_work_goes_into_the_open_request_once_somebody_takes_it(
    scene: Scene,
) -> None:
    first = await scene.work()
    made = (await scene.take())["request_to_merge"]
    number = made["number"]
    assert await scene.post("reopen") == 200
    second = await scene.work()
    # No way but closing the thread with its result lets that leave the system.
    assert await scene.post("bring-in") == 409
    assert await scene.post("close", take_result=False) == 200
    assert await scene.post("bring-in") == 409
    assert scene.request(number)["head"]["sha"] == first["commit"]
    assert await scene.post("reopen") == 200
    assert scene.commits(number) == [first["commit"]]
    result = await scene.take()
    assert (result["commit"], result["request_to_merge"]) == (second["commit"], made)
    assert scene.commits(number) == [second["commit"], first["commit"]]
    assert scene.count_requests() == 1


@pytest.mark.parametrize("fate", ["merge", "squash", "refused"])
async def test_later_work_gets_a_request_of_its_own_after_the_first_is_done(
    fate: str, scene: Scene
) -> None:
    first = await scene.work()
    number = (await scene.take())["request_to_merge"]["number"]
    if fate == "refused":
        scene.refuse(number)
    else:
        await scene.merge(number, fate)
    assert await scene.post("reopen") == 200
    second = await scene.work()
    # Only a merge lets the start hold the commits of the thread.
    begun = (second["start_branch"], second["start_commit"])
    at_start = fate == "merge"
    assert begun == (
        ("main", scene.start()) if at_start else (first["branch"], first["commit"])
    )
    other = (await scene.take())["request_to_merge"]["number"]
    assert other != number
    shown = [second["commit"]] if at_start else [second["commit"], first["commit"]]
    assert scene.commits(other) == shown
