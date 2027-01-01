"""A run starts at the remote of its project, and a person hears why it cannot."""

from __future__ import annotations

import asyncio
import shutil
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic import SecretStr
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo

from answering import answer_beside
from benethos_officina_common.messaging.credentials import Credential
from benethos_officina_common.messaging.turns import Remote, RemoteState, Source
from benethos_officina_worker.copies import repositories as repository_module
from benethos_officina_worker.copies.branches import clone, unpack
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import OnMachine
from benethos_officina_worker.copies.remotes import fetch, place_of, tags_of
from benethos_officina_worker.copies.repositories import Repositories, Start
from benethos_officina_worker.shared.signing_in import SignIn
from given_messages import given
from running_git import run_git

RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
CommitFile = Callable[[Path, str, str], str]


@pytest.fixture
def source(trial_repository: Path, tmp_path: Path) -> Path:
    """The repository of the project, below a folder of repositories."""
    source = tmp_path / "repositories" / "parking"
    shutil.copytree(trial_repository, source)
    return source


@pytest.fixture
def ahead(
    source: Path, git_remote: Any, commit_file: CommitFile, tmp_path: Path
) -> str:
    """Let the remote have a commit that the folder lacks, and return the commit."""
    other = tmp_path / "other"
    shutil.copytree(source, other)
    commit = commit_file(other, "new.txt", "of the remote")
    git_remote.take(other, "main")
    return commit


@pytest.fixture
def sign_in(git_remote: Any) -> SignIn:
    return SignIn(git_remote.address, git_remote.credential)


def test_a_fetch_moves_no_branch_of_the_folder(
    source: Path, git_remote: Any, ahead: str, sign_in: SignIn
) -> None:
    before = run_git(source, "for-each-ref", "refs/heads"), run_git(source, "status")
    found = RemoteState(branch="main", commit=ahead)
    for branch in (None, "main"):
        remote = Remote(address=git_remote.address, branch=branch)
        assert fetch(source, remote, sign_in) == found
    after = run_git(source, "for-each-ref", "refs/heads"), run_git(source, "status")
    assert after == before
    # The credential is in no file of the folder.
    for file in source.rglob("*"):
        if file.is_file():
            assert git_remote.secret.encode() not in file.read_bytes()
    assert git_remote.secret not in f"{sign_in} {sign_in!r}"


def test_a_fetch_follows_no_remote_to_another_address(
    source: Path, git_remote: Any, ahead: str
) -> None:
    asked: list[str] = []

    class Elsewhere(BaseHTTPRequestHandler):
        def do_GET(self) -> None:
            asked.append(self.path)
            self.send_response(302)
            self.send_header("Location", f"{there}{self.path}")
            self.end_headers()

        def log_message(self, format: str, *arguments: Any) -> None:
            pass

    there = git_remote.address.removesuffix("/parking.git")
    with ThreadingHTTPServer(("127.0.0.1", 0), Elsewhere) as server:
        answer_beside(server)
        address = f"http://127.0.0.1:{server.server_port}/parking.git"
        remote = Remote(address=address, branch="main")
        with pytest.raises(CopyError):
            fetch(source, remote, None)
        server.shutdown()
    assert asked
    assert git_remote.refused == git_remote.signed_in == 0


def test_a_branch_that_the_remote_lost_is_forgotten(
    source: Path, git_remote: Any, ahead: str, sign_in: SignIn
) -> None:
    remote = Remote(address=git_remote.address, branch="team")
    git_remote.git("branch", "team", "main")
    assert fetch(source, remote, sign_in) == RemoteState(branch="team", commit=ahead)
    git_remote.git("branch", "--delete", "--force", "team")
    # A folder of branches takes its name.
    git_remote.git("branch", "team/next", "main")
    assert fetch(source, remote, sign_in) is None
    place = place_of(git_remote.address)
    names = run_git(source, "for-each-ref", "--format=%(refname)", place).splitlines()
    assert names == [f"{place}main", f"{place}team/next"]


def test_a_copy_gets_the_branches_of_the_remote(
    source: Path, git_remote: Any, ahead: str, sign_in: SignIn, tmp_path: Path
) -> None:
    address = git_remote.address
    fetch(source, Remote(address=address, branch=None), sign_in)
    copy = tmp_path / "copy"
    assert clone(source, copy, "work", uuid4(), ahead, place_of(address)) == ahead
    assert run_git(copy, "rev-parse", "origin/main") == ahead
    # An agent below gets a copy of the copy, and it is told of the same branches.
    below = tmp_path / "below"
    run_git(copy, "update-ref", "refs/remotes/origin/team/next", ahead)
    assert unpack(OnMachine(copy), below, "part", uuid4()) == ahead
    names = ("for-each-ref", "--format=%(refname) %(objectname)", "refs/remotes")
    assert run_git(below, *names) == run_git(copy, *names)
    assert len(run_git(below, *names).splitlines()) == 2
    # Nothing in the copies names a folder of this machine.
    for file in (*(copy / ".git").rglob("*"), *(below / ".git").rglob("*")):
        if file.is_file() and "objects" not in file.parts:
            assert tmp_path.name.encode() not in file.read_bytes()


def _reason(source: Path, remote: Remote, sign_in: SignIn | None) -> str:
    with pytest.raises(CopyError) as refused:
        fetch(source, remote, sign_in)
    return str(refused.value)


@pytest.mark.parametrize("branch", [None, "main"])
def test_a_remote_that_gives_nothing_is_explained(
    branch: str | None,
    source: Path,
    git_remote: Any,
    ahead: str,
    sign_in: SignIn,
    caplog: pytest.LogCaptureFixture,
) -> None:
    address = git_remote.address
    remote = Remote(address=address, branch=branch)
    wrong = Credential(user="one", secret=SecretStr(git_remote.secret[::-1]))
    assert _reason(source, remote, None) == (
        "The remote asks for a credential, and the project has none. When the"
        " repository is open to everybody, look at the address."
    )
    assert _reason(source, remote, SignIn(address, wrong)) == (
        "The remote refused the credential of the project."
    )
    # The credential is for one address. No other one on the same host gets it.
    before = git_remote.signed_in
    other = Remote(address=address.replace("parking", "other"), branch=branch)
    assert "asks for a credential" in _reason(source, other, None)
    assert "refused" in _reason(source, other, sign_in)
    assert git_remote.signed_in == before
    unknown = SignIn(other.address, git_remote.credential)
    assert "no such repository" in _reason(source, other, unknown)
    git_remote.__exit__()
    assert _reason(source, remote, sign_in) == (
        "The remote of the project could not be reached. The address has to be the one"
        " for cloning, which at some servers ends with .git."
    )
    assert "Git failed" in caplog.text
    assert git_remote.secret not in caplog.text


def _source(address: str, branch: str | None, named: str | None = None) -> Source:
    return given(
        Source,
        repository="parking",
        branch=branch,
        commit=None,
        thread_branch=None,
        remote=Remote(address=address, branch=named),
    )


def test_a_run_goes_on_where_its_thread_ended(
    source: Path, git_remote: Any, ahead: str, sign_in: SignIn, commit_file: CommitFile
) -> None:
    repositories = Repositories(source.parent)
    run_git(source, "switch", "--quiet", "--create", "officina/one")
    left = commit_file(source, "one.txt", "of the thread")
    state = RemoteState(branch="main", commit=ahead)
    begun = repositories.start_of(_source(git_remote.address, None), sign_in)
    assert begun == Start("main", ahead, state)
    # What the thread left is in the folder. The state of the remote is told all the
    # same.
    goes_on = _source(git_remote.address, "officina/one")
    assert repositories.start_of(goes_on, sign_in) == Start("officina/one", left, state)
    gone = _source(git_remote.address, None, "team")
    with pytest.raises(CopyError, match="The remote of the project has no branch team"):
        repositories.start_of(gone, sign_in)
    # A thread that left work does not need that branch.
    goes_on = _source(git_remote.address, "officina/one", "team")
    assert repositories.start_of(goes_on, sign_in) == Start("officina/one", left)


def test_a_run_begins_at_the_remote_once_that_holds_the_work_of_its_thread(
    source: Path, git_remote: Any, ahead: str, sign_in: SignIn
) -> None:
    # Somebody merged it there, and more came since.
    run_git(source, "branch", "officina/one", "main")
    state = RemoteState(branch="main", commit=ahead)
    goes_on = _source(git_remote.address, "officina/one")
    begun = Repositories(source.parent).start_of(goes_on, sign_in)
    assert begun == Start("main", ahead, state)


def test_an_empty_remote_has_nothing_to_start_from(
    source: Path, git_remote: Any, sign_in: SignIn
) -> None:
    with pytest.raises(CopyError, match="has no branch to start from"):
        Repositories(source.parent).start_of(_source(git_remote.address, None), sign_in)


def _cloning(address: str, *, make: bool = True) -> Source:
    return given(
        Source,
        repository="cloned",
        branch=None,
        commit=None,
        thread_branch=None,
        remote=Remote(address=address, branch=None),
        make=make,
    )


def test_a_repository_that_is_missing_is_cloned(
    source: Path, git_remote: Any, ahead: str, sign_in: SignIn, tmp_path: Path
) -> None:
    git_remote.git("branch", "team", "main")
    git_remote.git("tag", "first", "main")
    repositories = Repositories(source.parent)
    address = git_remote.address
    start = repositories.start_of(_cloning(address), sign_in)
    assert start == Start("main", ahead, RemoteState(branch="main", commit=ahead))
    folder = source.parent / "cloned"
    # What is checked out is the start, and no branch or commit is its own.
    assert run_git(folder, "rev-parse", "HEAD") == ahead
    assert run_git(folder, "for-each-ref", "refs/heads") == ""
    place, tags = place_of(address), tags_of(address)
    named = ("for-each-ref", "--format=%(refname)")
    assert run_git(folder, *named, place).split() == [f"{place}main", f"{place}team"]
    assert run_git(folder, *named, tags).split() == [f"{tags}first"]
    # The credential is in no file of the folder.
    for file in folder.rglob("*"):
        if file.is_file():
            assert git_remote.secret.encode() not in file.read_bytes()
    # A copy knows the branches of the remote and gets none beside them.
    copy = tmp_path / "copy"
    clone(folder, copy, "work", uuid4(), ahead, place)
    refs = run_git(copy, "for-each-ref", "--format=%(refname)").splitlines()
    assert refs == [
        "refs/heads/work",
        "refs/remotes/origin/main",
        "refs/remotes/origin/team",
    ]
    # From then on it is one as every other.
    assert repositories.start_of(_cloning(address), sign_in) == start
    assert repositories.start_of(_cloning(address, make=False), sign_in) == start
    assert sorted(one.name for one in source.parent.iterdir()) == ["cloned", "parking"]


def test_a_repository_that_everybody_reads_is_cloned_without_a_credential(
    source: Path, git_remote_at: Callable[..., Any]
) -> None:
    with git_remote_at("127.0.0.1", public=True) as remote:
        remote.take(source, "main")
        start = Repositories(source.parent).start_of(_cloning(remote.address))
    assert start.commit == run_git(source, "rev-parse", "main")


def test_a_remote_that_names_its_commits_the_longer_way_is_cloned(
    source: Path, git_remote: Any, sign_in: SignIn, tmp_path: Path
) -> None:
    longer = tmp_path / "longer"
    longer.mkdir()
    run_git(longer, "init", "--quiet", "--object-format=sha256", "-b", "main")
    author = ("-c", "user.name=A person", "-c", "user.email=person@example.org")
    run_git(longer, *author, "commit", "--quiet", "--allow-empty", "-m", "Begin")
    shutil.rmtree(git_remote.repository)
    run_git(
        tmp_path, "clone", "--quiet", "--bare", str(longer), str(git_remote.repository)
    )
    start = Repositories(source.parent).start_of(_cloning(git_remote.address), sign_in)
    assert start.commit == run_git(longer, "rev-parse", "main")


@pytest.mark.parametrize(
    ("signed_in", "reason"),
    [(False, "asks for a credential"), (True, "has no branch to start from")],
)
def test_a_clone_that_fails_leaves_no_folder(
    signed_in: bool, reason: str, source: Path, git_remote: Any, sign_in: SignIn
) -> None:
    repositories = Repositories(source.parent)
    with pytest.raises(CopyError, match=reason):
        repositories.start_of(
            _cloning(git_remote.address), sign_in if signed_in else None
        )
    assert list(source.parent.iterdir()) == [source]


def test_a_clone_that_breaks_off_leaves_no_folder(
    source: Path,
    git_remote: Any,
    ahead: str,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fail(*arguments: Any) -> None:
        raise OSError

    monkeypatch.setattr(repository_module, "fetch", fail)
    with pytest.raises(CopyError, match="could not be made"):
        Repositories(source.parent).start_of(_cloning(git_remote.address), sign_in)
    assert list(source.parent.iterdir()) == [source]


def test_two_workers_that_clone_at_once_make_one_repository(
    source: Path,
    git_remote: Any,
    ahead: str,
    sign_in: SignIn,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The one that comes second takes the clone of the first."""
    repositories, wanted = Repositories(source.parent), _cloning(git_remote.address)
    rename, first = Path.rename, []

    def after_another(self: Path, target: Path) -> Path:
        monkeypatch.setattr(Path, "rename", rename)
        first.append(repositories.start_of(wanted, sign_in))
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", after_another)
    assert [repositories.start_of(wanted, sign_in)] == first
    assert sorted(one.name for one in source.parent.iterdir()) == ["cloned", "parking"]


def test_a_thread_whose_work_was_lost_with_the_folder_is_told_the_branch(
    source: Path, git_remote: Any, ahead: str, sign_in: SignIn
) -> None:
    lost = _cloning(git_remote.address).model_copy(update={"branch": "officina/one"})
    with pytest.raises(CopyError, match="at the branch officina/one"):
        Repositories(source.parent).start_of(lost, sign_in)
    # The clone stays, and a new thread starts there.
    start = Repositories(source.parent).start_of(_cloning(git_remote.address), sign_in)
    assert start.commit == ahead


class TestOfARun:
    """The server hands the credential to the worker that has the first turn."""

    @pytest.fixture
    def without_tls(self, git_remote: Any) -> list[str]:
        return [git_remote.host]

    async def test_every_agent_of_a_run_starts_at_the_remote(
        self,
        open_line: OpenLine,
        api: httpx.AsyncClient,
        run_worker: RunWorker,
        source: Path,
        git_remote: Any,
        ahead: str,
        tmp_path: Path,
        caplog: pytest.LogCaptureFixture,
    ) -> None:
        def answer(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
            """Read a file, or let another agent do it."""
            last = messages[-1].parts[-1]
            if isinstance(last, ToolReturnPart):
                return ModelResponse([TextPart(str(last.content))])
            prompt = messages[0].parts[0]
            assert isinstance(prompt, UserPromptPart)
            if "hand on" in str(prompt.content):
                spawned = {"type": "engineer", "task": "read it"}
                return ModelResponse([ToolCallPart("spawn_agent", spawned)])
            return ModelResponse([ToolCallPart("read_file", {"path": "new.txt"})])

        copies = tmp_path / "copies"
        copies.mkdir()
        fields = {"repository": "parking", "remote": git_remote.address}
        line = await open_line(name="parking", **fields)
        await line.enter("read it", "reader")
        async with run_worker(answer, copies, copies, repositories=source.parent):
            # The project has no credential yet.
            assert await line.ended() == ["failed"]
            reason = (await line.events())[-1]["data"]["message"]["text"]
            assert reason == (
                "The remote asks for a credential, and the project has none. When the"
                " repository is open to everybody, look at the address."
            )
            (project,) = (await api.get("/api/projects")).json()
            url = f"/api/projects/{project['id']}/credential"
            sent = {"user": git_remote.user, "secret": git_remote.secret}
            assert (await api.put(url, json=sent)).status_code == 200
            await line.enter("read it", "reader")
            await api.post(f"{line.url}/go-on")
            await line.enter("hand on", "lead")
            assert await line.ended() == ["failed", "finished", "finished"]
        for place, run in enumerate((await line.runs())[1:], 1):
            events = await line.events(place)
            assert "of the remote" in events[-1]["data"]["result"]["text"]
            assert (run["start_branch"], run["start_commit"]) == ("main", ahead)
            assert (run["remote_branch"], run["remote_commit"]) == ("main", ahead)
            assert git_remote.secret not in str(events)
        assert git_remote.secret not in caplog.text
