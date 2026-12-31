"""A worker packs the repository of a project and hands it to the server in parts."""

from __future__ import annotations

import asyncio
import shutil
import subprocess
import tempfile
from collections.abc import Callable
from io import BytesIO
from pathlib import Path
from typing import Any
from uuid import uuid4
from zipfile import ZipFile

import pytest

from benethos_officina_common.messages import to_bytes
from benethos_officina_common.messaging.packs import (
    MAX_LEFT_OUT,
    BeginPack,
    PackFailed,
    SavePackPart,
)
from benethos_officina_common.messaging.turns import PackRepository, Remote, Source
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.remotes import fetch
from benethos_officina_worker.copies.repositories import (
    NeverFetchedError,
    NoStartError,
    Repositories,
    Start,
)
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.shared.signing_in import SignIn
from benethos_officina_worker.turns.packing import pack_repository
from benethos_officina_worker.turns.worker import Worker
from given_messages import given

CommitFile = Callable[[Path, str, str], str]
ADDRESS = "https://git.example/team/parking.git"


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _source(**fields: Any) -> Source:
    empty = dict.fromkeys(("branch", "commit", "thread_branch", "remote"))
    return given(Source, **{"repository": "parking"} | empty | fields)


@pytest.fixture
def folder(trial_repository: Path, tmp_path: Path) -> Path:
    """The repository of a project below the folder of the worker."""
    folder = tmp_path / "repositories" / "parking"
    shutil.copytree(trial_repository, folder)
    return folder


@pytest.fixture
def copies(folder: Path, tmp_path: Path) -> Copies:
    return Copies(Repositories(folder.parent), None)


class Server:
    """Notes what a worker says about a pack. It can want no more after a while."""

    def __init__(self, wants: int = 1_000) -> None:
        self.wants = wants
        self.told: list[BeginPack | SavePackPart | PackFailed] = []

    async def tell(self, request: BeginPack | SavePackPart | PackFailed) -> bool:
        self.told.append(request)
        return len(self.told) <= self.wants

    @property
    def parts(self) -> list[SavePackPart]:
        return [one for one in self.told if isinstance(one, SavePackPart)]

    @property
    def content(self) -> bytes:
        return b"".join(one.content for one in self.parts)


def _task(most: int = 200_000_000, **fields: Any) -> PackRepository:
    return PackRepository(id=uuid4(), source=_source(**fields), most_bytes=most)


def test_a_pack_holds_what_a_new_thread_would_start_from(
    copies: Copies, folder: Path, commit_file: CommitFile
) -> None:
    first, branch = _git(folder, "rev-parse", "HEAD"), _git(folder, "branch", "--show")
    assert copies.known_start(_source())[1] == Start(branch, first)
    _git(folder, "switch", "--quiet", "--create", "team/next")
    second = commit_file(folder, "new.txt", "new")
    _git(folder, "switch", "--quiet", branch)
    for name in ("branch", "start_branch"):
        found = copies.known_start(_source(**{name: "team/next"}))
        assert found == (folder, Start("team/next", second))
    # A branch that the project names comes before the one that the threads moved.
    both = _source(branch=branch, start_branch="team/next")
    assert copies.known_start(both)[1] == Start(branch, first)
    _git(folder, "switch", "--quiet", "--detach", second)
    assert copies.known_start(_source())[1] == Start(None, second)
    with pytest.raises(NoStartError):
        copies.known_start(_source(branch="gone"))


def test_of_a_remote_it_is_what_was_fetched_last(
    copies: Copies, folder: Path, git_remote: Any, commit_file: CommitFile
) -> None:
    git_remote.take(folder, "main")
    sign_in = SignIn(git_remote.address, git_remote.credential)
    named, unnamed, gone = (
        Remote(address=git_remote.address, branch=branch)
        for branch in ("main", None, "gone")
    )
    for remote in (named, unnamed, gone):
        with pytest.raises(NeverFetchedError):
            copies.known_start(_source(remote=remote))
    first = _git(folder, "rev-parse", "HEAD")
    fetch(folder, named, sign_in)
    # The remote was not asked yet which branch it names.
    with pytest.raises(NeverFetchedError):
        copies.known_start(_source(remote=unnamed))
    # A second branch does not make it unclear, and a second fetch keeps the name.
    _git(folder, "branch", "aside")
    git_remote.take(folder, "aside")
    for _ in range(2):
        fetch(folder, unnamed, sign_in)
    commit_file(folder, "new.txt", "not fetched")
    git_remote.take(folder, "main")
    for remote in (named, unnamed):
        found = copies.known_start(_source(remote=remote))[1]
        assert found == Start("main", first)
    with pytest.raises(NoStartError):
        copies.known_start(_source(remote=gone))


async def test_a_pack_travels_in_parts(
    copies: Copies, folder: Path, commit_file: CommitFile
) -> None:
    # Letters without an order do not become smaller.
    noise = "".join(uuid4().hex for _ in range(60_000))
    commit = commit_file(folder, "noise.txt", noise)
    server, task = Server(), _task()
    assert await pack_repository(copies, task, 2, server.tell)
    begins, *parts = server.told
    assert begins == BeginPack(pack=task.id, attempt=2)
    assert len(parts) == len(server.parts) > 1
    assert [one.number for one in server.parts] == list(range(1, len(parts) + 1))
    assert {(one.commit, one.attempt, one.size) for one in server.parts} == {
        (commit, 2, len(server.content))
    }
    with ZipFile(BytesIO(server.content)) as archive:
        assert archive.read("noise.txt").decode() == noise
        listed = _git(folder, "ls-tree", "-r", "--name-only", "HEAD").splitlines()
        assert archive.namelist() == listed


async def test_of_many_that_are_left_out_the_first_are_named(
    copies: Copies, folder: Path
) -> None:
    head = _git(folder, "rev-parse", "HEAD")
    for number in range(MAX_LEFT_OUT + 2):
        one = f"160000,{head},{number:03}{'x' * 300 if number == 0 else ''}"
        _git(folder, "update-index", "--add", "--cacheinfo", one)
    who = ("-c", "user.name=Ada", "-c", "user.email=ada@example.org")
    _git(folder, *who, "commit", "--quiet", "-m", "Add repositories")
    server = Server()
    assert await pack_repository(copies, _task(), 1, server.tell)
    (part,) = server.parts
    assert (len(part.left_out), part.more_left_out) == (MAX_LEFT_OUT, 2)
    assert {one.what for one in part.left_out} == {"repository"}
    assert [len(one.path) for one in part.left_out[:2]] == [200, 3]


async def test_no_credential_and_no_place_goes_along(
    folder: Path, copies: Copies, git_remote: Any, tmp_path: Path
) -> None:
    git_remote.take(folder, "main")
    remote = Remote(address=git_remote.address, branch="main")
    fetch(folder, remote, SignIn(git_remote.address, git_remote.credential))
    # A made-up credential, as a person can have it in the settings of Git.
    held = "https://ada:secret-word@git.example/a.git"  # pragma: allowlist secret
    _git(folder, "remote", "add", "origin", held)
    hook = folder / ".git" / "hooks" / "post-checkout"
    hook.parent.mkdir(exist_ok=True)
    hook.write_text("#!/bin/sh\n")
    server = Server()
    assert await pack_repository(copies, _task(remote=remote), 1, server.tell)
    with ZipFile(BytesIO(server.content)) as archive:
        names = archive.namelist()
        inside = b"".join(map(archive.read, names)) + archive.comment
    assert names
    assert not [one for one in names if ".git" in one.split("/")]
    said = b"".join(map(to_bytes, server.told))
    for word in (git_remote.secret, "secret-word", tmp_path.name, git_remote.address):
        assert word.encode() not in inside + server.content + said


@pytest.mark.parametrize("wants", [0, 1, 2])
async def test_a_worker_stops_when_nobody_waits(
    wants: int, copies: Copies, folder: Path, commit_file: CommitFile
) -> None:
    commit_file(folder, "noise.txt", "".join(uuid4().hex for _ in range(100_000)))
    server = Server(wants)
    assert await pack_repository(copies, _task(), 1, server.tell)
    assert len(server.told) == wants + 1


@pytest.fixture
def places(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> Path:
    """The folder for what lies on the machine for a short time."""
    places = tmp_path / "places"
    places.mkdir()
    monkeypatch.setattr(tempfile, "tempdir", str(places))
    return places


@pytest.mark.parametrize(
    ("fields", "reason"),
    [
        ({"repository": "other"}, "no_repository"),
        ({"branch": "gone"}, "no_commit"),
        ({"remote": Remote(address=ADDRESS, branch=None)}, "never_fetched"),
        ({}, "broken"),
    ],
)
async def test_the_third_attempt_says_why_there_is_no_pack(
    fields: dict[str, Any], reason: str, copies: Copies, folder: Path, places: Path
) -> None:
    if reason == "broken":
        stored = _git(folder, "ls-tree", "-r", "--object-only", "HEAD").split()[0]
        file = folder / ".git" / "objects" / stored[:2] / stored[2:]
        file.chmod(0o600)
        file.unlink()
    server, task = Server(), _task(**fields)
    for attempt in (1, 2):
        assert not await pack_repository(copies, task, attempt, server.tell)
    assert await pack_repository(copies, task, 3, server.tell)
    failed = PackFailed.model_validate(
        {"pack": task.id, "attempt": 3, "reason": reason}
    )
    assert server.told[-2:] == [BeginPack(pack=task.id, attempt=3), failed]
    assert (len(server.told), server.parts) == (4, [])
    assert list(places.iterdir()) == []


async def test_a_pack_that_is_too_large_is_not_tried_again(
    copies: Copies, places: Path
) -> None:
    server, task = Server(), _task(most=100)
    assert await pack_repository(copies, task, 1, server.tell)
    failed = PackFailed(pack=task.id, attempt=1, reason="too_large")
    assert server.told[1:] == [failed]
    assert list(places.iterdir()) == []


class Taken:
    """A task that a worker holds. It notes what became of it."""

    def __init__(self, task: PackRepository, attempt: int, done: asyncio.Event) -> None:
        self.task, self.attempt, self._done = task, attempt, done
        self.became: str | None = None

    async def in_progress(self) -> None:
        pass

    async def confirm(self) -> None:
        self.became = "confirmed"
        self._done.set()

    async def give_back(self) -> None:
        self.became = "given back"
        self._done.set()


@pytest.mark.parametrize(
    ("repository", "attempt", "became"),
    [
        ("parking", 1, "confirmed"),
        ("other", 1, "given back"),
        ("other", 3, "confirmed"),
    ],
)
async def test_the_task_goes_to_another_worker_at_once(
    repository: str, attempt: int, became: str, copies: Copies
) -> None:
    stop, server = asyncio.Event(), Server()
    taken = Taken(_task(repository=repository), attempt, stop)

    class Connection:
        tell_of_pack = staticmethod(server.tell)

        async def next_task(self, wait: float) -> Any:
            return taken

        async def send_worker_sign(self, sign: Any) -> None:
            pass

    connection: Any = Connection()
    model_for: Any = None
    async with asyncio.timeout(20):
        await Worker(connection, model_for, copies).run(stop)
    assert taken.became == became


async def test_a_server_that_is_away_is_no_failure_of_the_pack(copies: Copies) -> None:
    async def away(_: Any) -> bool:
        raise ServerConnectionError("gone")

    with pytest.raises(ServerConnectionError):
        await pack_repository(copies, _task(), 3, away)
