"""An agent works with the remote of its project, and no text shows the credential.

The commands run in containers. The remote is a small Git server of the test.
"""

from __future__ import annotations

import asyncio
import json
import logging
import subprocess
from base64 import b64encode
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.messaging.credentials import (
    AskCredential,
    CredentialGiven,
)
from benethos_officina_common.messaging.events import BranchPushed
from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.shared.containers import Containers
from benethos_officina_worker.turns.remote import RemoteOfAgent, SignIns
from given_copies import copies_of
from given_messages import given

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
RUN = uuid4()
SETTING = ".git/officina-remote"


def _run(*words: str, folder: Path | None = None) -> str:
    done = subprocess.run(words, cwd=folder, check=True, capture_output=True, text=True)
    return done.stdout.strip()


@pytest.fixture
def git_remote(remote_for_containers: Any) -> Any:
    return remote_for_containers


@pytest.fixture
def source(trial_repository: Path, git_remote: Any, tmp_path: Path) -> Path:
    """The folder of the project. The remote has the same branch."""
    source = tmp_path / "repositories" / "parking"
    source.parent.mkdir()
    trial_repository.rename(source)
    git_remote.take(source, "main")
    return source


class Server:
    """Gives the credential and takes the events."""

    def __init__(self, remote: Any) -> None:
        self._remote = remote
        self.pushed: list[tuple[str, str, str]] = []

    async def ask_credential(self, request: AskCredential) -> CredentialGiven:
        assert request.use == "agent"
        return CredentialGiven(credential=self._remote.credential)

    async def add(self, kind: Any, data: Any) -> None:
        assert kind is BranchPushed
        self.pushed.append((data.call_id, data.branch, data.commit))


class Turn:
    """What a turn of an agent does with the remote, without its model."""

    def __init__(self, copies: Copies, copy: Workplace, remote: Any) -> None:
        self.copies, self.copy, self.git_remote = copies, copy, remote
        self.server = Server(remote)
        self.remote = self.next()

    def next(self) -> RemoteOfAgent:
        server: Any = self.server
        self.remote = RemoteOfAgent(
            self.copies,
            self.copy,
            self.git_remote.address,
            SignIns(server, uuid4(), 1),
            server,
        )
        return self.remote

    async def run(self, call_id: str, command: str) -> str:
        await self.remote.put_in()
        ended = await self.copies.command(self.copy, command, network=True, within=60)
        await self.remote.report_pushes(call_id)
        return f"{ended.code} {ended.output}"


@pytest.fixture
async def turn(
    source: Path, git_remote: Any, sandbox_image: str, tmp_path: Path
) -> AsyncIterator[Turn]:
    containers = Containers(sandbox_image)
    (tmp_path / "copies").mkdir()
    copies = copies_of(source, tmp_path / "copies", containers)
    copy = given(Workplace, owner=uuid4(), origin=None)
    copies.open(RUN, copy, new=True)
    turn = Turn(copies, copy, git_remote)
    await turn.remote.begin()
    yield turn
    containers.remove(f"officina-{copy.owner.hex}")


async def test_a_push_is_reported_once_and_only_when_it_arrived(
    turn: Turn, git_remote: Any, source: Path
) -> None:
    change = "echo words > new.txt; git add new.txt; git commit --quiet -m Add"
    assert (await turn.run("one", change)).startswith("0 ")
    said = await turn.run("two", "git push origin HEAD:refs/heads/team/words")
    assert said.startswith("0 "), said
    commit = git_remote.git("rev-parse", "team/words")
    assert commit != _run("git", "rev-parse", "main", folder=source)
    assert turn.server.pushed == [("two", "team/words", commit)]
    # A command that pushes nothing is not blamed for it, in no later turn either.
    await turn.run("three", "git fetch origin && git push origin HEAD:team/words")
    await turn.remote.end()
    await turn.next().begin()
    await turn.run("four", "git status")
    # The copy can say anything. The remote does not know of this one.
    log = ".git/logs/refs/remotes/origin/made-up"
    line = f"{'0' * 40} {commit} A <a@example.org> 1 +0000\\tupdate by push"
    assert (await turn.run("five", f"printf '{line}\\n' > {log}")).startswith("0 ")
    # Neither does it count that the remote refused.
    await turn.run("six", "git push origin HEAD~1:team/words")
    assert len(turn.server.pushed) == 1
    git_remote.git("update-ref", "-d", "refs/heads/team/words")
    await turn.run("seven", "git push origin HEAD:refs/heads/again")
    assert turn.server.pushed[1:] == [("seven", "again", commit)]


async def test_an_unknown_push_is_a_line_in_the_log(
    turn: Turn, git_remote: Any, caplog: pytest.LogCaptureFixture
) -> None:
    leave = "git push origin HEAD:refs/heads/words"
    await turn.run("one", "true")
    await turn.copies.command(turn.copy, leave, network=True, within=60)
    git_remote.__exit__()
    await turn.remote.report_pushes("two")
    assert turn.server.pushed == []
    assert "pushed a branch is not known" in caplog.text
    assert git_remote.secret not in caplog.text


async def test_the_credential_is_in_the_workplace_for_the_turn_alone(
    turn: Turn, git_remote: Any, tmp_path: Path
) -> None:
    folder = turn.copies.open(RUN, turn.copy, new=False).working_copy
    secret = git_remote.secret
    pair = b64encode(f"{git_remote.user}:{secret}".encode()).decode()
    assert not (folder / SETTING).exists()
    shown = await turn.run("one", "git remote -v; git config --get-regexp .")
    # The address holds no credential, and the setting is struck from the result.
    assert git_remote.address in shown
    assert pair in shown
    assert pair not in turn.remote.strike(shown)
    assert (folder / SETTING).stat().st_mode & 0o077 == 0
    await turn.remote.end()
    held = [
        file
        for file in tmp_path.rglob("*")
        if file.is_file() and pair.encode() in file.read_bytes()
    ]
    assert held == []
    said = await turn.copies.command(
        turn.copy, "git push origin HEAD:refs/heads/late", network=True, within=60
    )
    assert said.code != 0
    # The next turn has it again.
    await turn.next().begin()
    assert (await turn.run("two", "git fetch origin")).startswith("0 ")
    # A worker that is lost leaves it. It is gone once the copy is closed.
    assert (folder / SETTING).exists()
    await turn.run("three", "echo words > new.txt")
    assert turn.copies.store(RUN, turn.copy) is not None
    closing = folder.parent.with_suffix(".closing") / folder.name
    assert closing.is_dir()
    assert not (closing / SETTING).exists()
    await turn.remote.end()  # The copy is closed. Nothing is left to take out.


async def test_a_command_without_the_credential_knows_the_remote_all_the_same(
    turn: Turn, git_remote: Any
) -> None:
    folder = turn.copies.open(RUN, turn.copy, new=False).working_copy
    look = "git remote -v; git config --get-regexp .; git fetch origin"
    # Once as the first command of the turn and once behind one that had it.
    for _ in range(2):
        (folder / SETTING).write_text("left there by a worker that was lost")
        await turn.remote.keep_out()
        assert not (folder / SETTING).exists()
        said = await turn.copies.command(turn.copy, look, network=True, within=60)
        assert git_remote.address in said.output
        assert "xtraheader" not in said.output
        assert said.code != 0
        assert (await turn.run("one", "git fetch origin")).startswith("0 ")
    # A push that nothing reported is found later, also with the credential put in anew.
    push = "git push origin HEAD:refs/heads/words"
    await turn.copies.command(turn.copy, push, network=True, within=60)
    await turn.remote.keep_out()
    await turn.run("two", "true")
    assert [branch for _, branch, _ in turn.server.pushed] == ["words"]


async def test_no_list_of_processes_shows_the_credential(
    turn: Turn, git_remote: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    seen: list[str] = []
    popen = subprocess.Popen.__init__

    def note(process: Any, words: Any, *rest: Any, **named: Any) -> None:
        seen.append(repr(words))
        popen(process, words, *rest, **named)

    monkeypatch.setattr(subprocess.Popen, "__init__", note)
    await turn.run("one", "git push origin HEAD:refs/heads/words")
    await turn.remote.end()
    pair = b64encode(f"{git_remote.user}:{git_remote.secret}".encode()).decode()
    assert len(turn.server.pushed) == 1
    assert len(seen) > 5
    assert not any(pair in one or git_remote.secret in one for one in seen)


async def test_a_turn_that_is_cancelled_leaves_no_credential(
    turn: Turn,
) -> None:
    folder = turn.copies.open(RUN, turn.copy, new=False).working_copy
    putting = asyncio.create_task(turn.remote.put_in())
    await asyncio.sleep(0.1)
    putting.cancel()
    with pytest.raises(asyncio.CancelledError):
        await putting
    await turn.remote.end()
    assert not (folder / SETTING).exists()


class TestOfARun:
    """An engineer of the example pushes, through the whole system."""

    @pytest.fixture
    def without_tls(self, git_remote: Any) -> list[str]:
        return [git_remote.host]

    @pytest.fixture
    def config_folder(self) -> Path:
        return Path(__file__).resolve().parents[3] / "config"

    async def test_an_engineer_pushes_a_branch_and_never_sees_the_credential(
        self,
        api: httpx.AsyncClient,
        open_line: OpenLine,
        run_worker: RunWorker,
        source: Path,
        git_remote: Any,
        sandbox_image: str,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        caplog.set_level(logging.DEBUG)
        calls: list[tuple[str, dict[str, str]]] = [
            ("run_command", {"command": "echo words > new.txt; git add new.txt"}),
            ("run_command", {"command": "git commit --quiet --message Add"}),
            (
                "run_command",
                {"command": "git push origin HEAD:refs/heads/receipt"},
            ),
            ("run_command", {"command": "git config --get-regexp http"}),
            ("run_command", {"command": f"base64 {SETTING}"}),
            ("read_file", {"path": SETTING}),
            ("run_command", {"command": f"cp {SETTING} kept.txt; false"}),
        ]
        told: list[str] = []
        judged: list[dict[str, Any]] = []

        def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            if info.output_tools:
                judged.append(json.loads(str(messages[0].parts[0].content)))  # type: ignore[union-attr]
                verdict = {"reason": "So.", "verdict": "allow"}
                return ModelResponse([ToolCallPart(info.output_tools[0].name, verdict)])
            told.extend(
                str(part.content)
                for part in messages[-1].parts
                if isinstance(part, ToolReturnPart)
            )
            number = sum(isinstance(one, ModelResponse) for one in messages)
            if number < len(calls):
                return ModelResponse([ToolCallPart(*calls[number])])
            return ModelResponse([TextPart("Pushed.")])

        copies = tmp_path / "copies"
        copies.mkdir()
        containers = Containers(sandbox_image)
        fields = {"repository": "parking", "remote": git_remote.address}
        line = await open_line(name="parking", **fields)
        (project,) = (await api.get("/api/projects")).json()
        sent = {"user": git_remote.user, "secret": git_remote.secret}
        url = f"/api/projects/{project['id']}/credential"
        assert (await api.put(url, json=sent)).status_code == 200
        await line.enter("Add words and push them.", "engineer")
        try:
            async with run_worker(
                answer, copies, copies, containers, repositories=source.parent
            ):
                assert await line.ended() == ["finished"]
        finally:
            for folder in copies.iterdir():
                containers.remove(f"officina-{folder.stem.replace('-', '')}")
        assert "exit code 0" in told[2], told[2]
        events = await line.events()
        (pushed,) = [one["data"] for one in events if one["kind"] == "branch_pushed"]
        assert pushed["branch"] == "receipt"
        assert pushed["commit"] == git_remote.git("rev-parse", "receipt")
        assert all(one["remote"] for one in judged)
        # The model was told of the setting, and what it holds was struck.
        pair = b64encode(f"{git_remote.user}:{git_remote.secret}".encode()).decode()
        assert all("[credential]" in one for one in told[3:6]), told[3:6]
        for text in (*told, str(events), caplog.text):
            assert pair[:16] not in text
            assert git_remote.secret not in text
