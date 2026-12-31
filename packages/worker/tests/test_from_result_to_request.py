"""A confirmed result becomes a request to merge, through the whole system.

The commands run in a container, and the worker makes the push. The remote is a small
Git server of the test. A hook does there what the push does at Forgejo.
"""

from __future__ import annotations

import asyncio
import json
import re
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
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_worker.shared.containers import Containers

# It gives the pushed commit a request with the number 4 and keeps the options.
HOOK = """\
#!/bin/sh
while read -r old new name; do
    case "$name" in
        refs/for/main/*)
            git update-ref refs/pull/4/head "$new"
            git update-ref -d "$name"
            echo "$name" > asked
            printf '%s\\n' "$GIT_PUSH_OPTION_0" "$GIT_PUSH_OPTION_1" >> asked
            echo "$GIT_PUSH_OPTION_COUNT" >> asked ;;
    esac
done
"""


class Engineer:
    """Stands in for the model of the engineer and for the judge of commands."""

    def __init__(self, address: str) -> None:
        self.address = address
        self.judged: list[str] = []
        self.given: list[str] = []
        self.told = ""

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        ends = {one.name for one in info.output_tools}
        number = sum(isinstance(one, ModelResponse) for one in messages)
        if "end_request_to_merge" in ends:
            return self._asks(messages, number)
        if ends:
            self.judged.append(str(json.loads(_text(messages[0]))))
            verdict = {"reason": "So.", "verdict": "allow"}
            return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
        change = "echo words > new.txt; git add new.txt; git commit --quiet -m Add"
        if number == 0:
            return ModelResponse([ToolCallPart("run_command", {"command": change})])
        return ModelResponse([TextPart("Added.")])

    def _asks(self, messages: list[ModelMessage], number: int) -> ModelResponse:
        assert isinstance(messages[0], ModelRequest)
        self.told = f"{messages[0].instructions}\n{_text(messages[0])}"
        self.given = [_text(one) for one in messages if isinstance(one, ModelRequest)]
        (log,) = re.findall("^git log .*$", self.told, re.MULTILINE)
        calls: list[tuple[str, dict[str, Any]]] = [
            ("run_command", {"command": log}),
            ("run_command", {"command": "cat .git/config; ls .git"}),
            ("run_command", {"command": f"git ls-remote {self.address}"}),
            ("run_command", {"command": "git push origin HEAD:main"}),
            # The first text is refused, and nothing is pushed for it.
            ("end_request_to_merge", {"text": "The password is hunter22."}),
            ("end_request_to_merge", {"text": "It adds words.\n\nNo more."}),
        ]
        return ModelResponse([ToolCallPart(*calls[number])])


def _text(message: ModelMessage) -> str:
    return "\n".join(str(getattr(one, "content", "")) for one in message.parts)


@pytest.fixture
def git_remote(remote_for_containers: Any) -> Any:
    remote = remote_for_containers
    remote.git("config", "receive.advertisePushOptions", "true")
    hook = remote.repository / "hooks" / "post-receive"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text(HOOK, "utf-8", newline="\n")
    hook.chmod(0o755)
    return remote


@pytest.fixture
def without_tls(git_remote: Any) -> list[str]:
    return [git_remote.host]


@pytest.fixture
def config_folder() -> Path:
    return Path(__file__).resolve().parents[3] / "config"


async def test_a_confirmed_result_becomes_a_request_to_merge(
    api: httpx.AsyncClient,
    open_line: Callable[..., Awaitable[Any]],
    run_worker: Callable[..., AbstractAsyncContextManager[asyncio.Event]],
    trial_repository: Path,
    git_remote: Any,
    image_for_commands: str,
    tmp_path: Path,
    caplog: pytest.LogCaptureFixture,
) -> None:
    source, copies = tmp_path / "repositories" / "parking", tmp_path / "copies"
    source.parent.mkdir()
    copies.mkdir()
    trial_repository.rename(source)
    git_remote.take(source, "main")
    fields = {"repository": "parking", "remote": git_remote.address}
    line = await open_line(name="parking", git_server="forgejo", **fields)
    (project,) = (await api.get("/api/projects")).json()
    sent = {"user": git_remote.user, "secret": git_remote.secret}
    url = f"/api/projects/{project['id']}/credential"
    assert (await api.put(url, json=sent)).status_code == 200
    await line.enter("Add words.", "engineer")
    engineer, containers = Engineer(git_remote.address), Containers(image_for_commands)
    try:
        async with run_worker(
            engineer, copies, copies, containers, repositories=source.parent
        ):
            assert await line.ended() == ["finished"]
            await api.post(f"{line.url}/close", json={"take_result": True})
            async with asyncio.timeout(240):
                while (found := (await api.get(line.url)).json()["result"])[
                    "state"
                ] in {"waiting", "requesting"}:
                    await asyncio.sleep(0.02)
            runs = await line.runs()
    finally:
        for folder in copies.iterdir():
            containers.remove(f"officina-{folder.stem.replace('-', '')}")
    page = git_remote.address.removesuffix(".git") + "/pulls/4"
    assert found["state"] == "requested", (runs[-1]["failure"], found)
    assert found["request_to_merge"] == {"number": 4, "address": page}
    assert found["commit"] == runs[0]["commit"]
    assert git_remote.git("rev-parse", "refs/pull/4/head") == found["commit"]
    # The run for it left no work of its own, and main at the remote did not move.
    assert [one["commit"] for one in runs[1:]] == [None]
    assert git_remote.git("rev-parse", "main") != found["commit"]
    asked = (git_remote.repository / "asked").read_text().splitlines()
    assert asked[0].startswith(f"refs/for/main/officina/parking_{project['id']}/count_")
    assert asked[1:] == [
        "title=Count",
        "description={base64}SXQgYWRkcyB3b3Jkcy4KCk5vIG1vcmUu",
        "2",
    ]
    # The server named the branch to merge into, and the push was signed in as well.
    assert "into the branch main." in engineer.told
    assert runs[-1]["answer"].endswith("It adds words.\n\nNo more.")
    _, log, settings, reached, pushed, refused = engineer.given
    assert "Add" in log
    # The copy cannot sign in, and a command reaches no other machine.
    assert "exit code 0" in settings
    assert "extraHeader" not in settings
    assert "officina-remote" not in settings
    assert "exit code 0" not in reached
    assert "A rule refuses it" in pushed
    assert "seems to hold a password" in refused
    events = str(await line.events())
    for text in (*engineer.given, *engineer.judged, events, str(found), caplog.text):
        assert git_remote.secret not in text
