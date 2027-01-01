"""A worker moves the branch that threads start from forward to a result."""

from __future__ import annotations

import asyncio
import itertools
import shutil
import subprocess
from collections.abc import Awaitable, Callable
from contextlib import AbstractAsyncContextManager
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.messages import (
    ModelMessage,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
)
from pydantic_ai.models.function import AgentInfo

from benethos_officina_common.messaging.turns import (
    BringIn,
    BroughtIn,
    Source,
    Workplace,
)
from benethos_officina_worker.copies.bringing_in import Brought, bring_in
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.turns.closing import bring_result_in
from given_copies import copies_of
from given_messages import given, usual
from running_git import run_git

Git = Callable[..., str]
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]
OpenLine = Callable[..., Awaitable[Any]]
CommitFile = Callable[[Path, str, str], str]
Both = Callable[..., tuple[str, str]]


@pytest.fixture
def git(trial_repository: Path) -> Git:
    author = ("-c", "user.name=A person", "-c", "user.email=person@example.org")

    def git(*arguments: str) -> str:
        return run_git(trial_repository, *author, *arguments)

    return git


@pytest.fixture
def start(git: Git) -> str:
    """The branch that is checked out."""
    return git("rev-parse", "--abbrev-ref", "HEAD")


@pytest.fixture
def work(trial_repository: Path, git: Git, start: str, commit_file: CommitFile) -> str:
    """A commit that follows the start and lies in another branch."""
    git("switch", "--quiet", "--create", "work")
    commit = commit_file(trial_repository, "new.txt", "new")
    git("switch", "--quiet", start)
    return commit


def test_the_start_moves_with_the_files_that_are_checked_out(
    trial_repository: Path, git: Git, start: str, work: str
) -> None:
    for _ in range(2):
        found = bring_in(trial_repository, work, None, with_files=True)
        assert found == Brought(start, "brought_in")
        assert git("rev-parse", start) == work
        assert (trial_repository / "new.txt").read_text() == "new"
        assert git("status", "--short") == ""


def test_a_branch_that_is_checked_out_nowhere_moves_alone(
    trial_repository: Path, git: Git, start: str, work: str
) -> None:
    git("branch", "team/next")
    found = bring_in(trial_repository, work, "team/next", with_files=False)
    assert found == Brought("team/next", "brought_in")
    assert git("rev-parse", "team/next") == work
    assert git("rev-parse", start) != work
    assert not (trial_repository / "new.txt").exists()


def test_a_start_that_has_other_work_stays(
    trial_repository: Path, git: Git, start: str, work: str, commit_file: CommitFile
) -> None:
    other = commit_file(trial_repository, "other.txt", "other")
    found = bring_in(trial_repository, work, start, with_files=True)
    assert found == Brought(start, "beside")
    assert git("rev-parse", start) == other


def test_a_branch_in_which_a_person_works_stays(
    trial_repository: Path, git: Git, start: str, work: str, tmp_path: Path
) -> None:
    before = git("rev-parse", start)
    found = bring_in(trial_repository, work, None, with_files=False)
    assert found == Brought(start, "in_use")
    # Another folder with the branch counts too.
    git("switch", "--quiet", "work")
    git("worktree", "add", "--quiet", str(tmp_path / "beside"), start)
    for with_files in (True, False):
        found = bring_in(trial_repository, work, start, with_files=with_files)
        assert found == Brought(start, "in_use")
    assert git("rev-parse", start) == before


@pytest.mark.parametrize("ignored", [True, False])
def test_a_file_of_a_person_is_not_written_over(
    ignored: bool, trial_repository: Path, git: Git, start: str, work: str
) -> None:
    before = git("rev-parse", start)
    (trial_repository / "new.txt").write_text("mine")
    if ignored:
        (trial_repository / ".git" / "info").mkdir(exist_ok=True)
        (trial_repository / ".git" / "info" / "exclude").write_text("new.txt")
    found = bring_in(trial_repository, work, None, with_files=True)
    assert found == Brought(start, "in_use")
    assert git("rev-parse", start) == before
    assert (trial_repository / "new.txt").read_text() == "mine"


@pytest.fixture
def both(trial_repository: Path, git: Git, start: str, commit_file: CommitFile) -> Both:
    """Two lines of work that changed the same file or two different ones."""

    def both(*, same: bool) -> tuple[str, str]:
        git("switch", "--quiet", "--create", "work")
        name = "both.txt" if same else "mine.txt"
        work = commit_file(trial_repository, name, "of the thread")
        git("switch", "--quiet", start)
        return work, commit_file(trial_repository, "both.txt", "of the start")

    return both


def _merge(git: Git, branch: str) -> None:
    """Merge a branch. A conflict stays open. Every other failure is one of the test."""
    try:
        git("merge", "--no-edit", branch)
    except subprocess.CalledProcessError as error:
        assert "CONFLICT" in error.stdout, error.stderr


def _join(folder: Path, git: Git, work: str, start: str, *, text: str | None) -> str:
    """Merge the start into the work as an agent does, and return the commit."""
    git("switch", "--quiet", "--create", "joined", work)
    _merge(git, start)
    if text is not None:
        (folder / "both.txt").write_text(text)
        git("add", "both.txt")
        git("commit", "--quiet", "--message", "Bring both together")
    joined = git("rev-parse", "HEAD")
    git("switch", "--quiet", start)
    return joined


def test_a_merge_that_git_makes_too_moves_the_start(
    trial_repository: Path, git: Git, start: str, both: Both
) -> None:
    work, _ = both(same=False)
    joined = _join(trial_repository, git, work, start, text=None)
    found = bring_in(trial_repository, joined, start, with_files=True, joins=work)
    assert found == Brought(start, "brought_in")
    assert git("rev-parse", start) == joined
    assert (trial_repository / "mine.txt").read_text() == "of the thread"


@pytest.mark.parametrize("same", [True, False])
def test_what_an_agent_did_on_its_own_is_to_be_checked(
    trial_repository: Path, git: Git, start: str, both: Both, *, same: bool
) -> None:
    """It solved a conflict, or it changed a file that had none."""
    work, known = both(same=same)
    joined = _join(trial_repository, git, work, start, text="of both")
    found = bring_in(trial_repository, joined, start, with_files=True, joins=work)
    assert found == Brought(start, "to_check", known, ("both.txt",))
    # Looking at it changed nothing.
    assert git("rev-parse", start) == known
    assert git("status", "--short") == ""
    # Once somebody has checked it, it is brought in.
    found = bring_in(trial_repository, joined, start, with_files=True)
    assert found == Brought(start, "brought_in")


@pytest.mark.parametrize("removed_by", ["start", "work"])
def test_a_conflict_that_is_solved_as_git_leaves_it_is_to_be_checked(
    trial_repository: Path, git: Git, start: str, removed_by: str
) -> None:
    """Git writes the file of one side for these conflicts, without any marks."""
    logo, gone = trial_repository / "logo.bin", trial_repository / "gone.txt"

    def commit(side: str) -> str:
        logo.write_bytes(b"\0" + side.encode())
        if side == removed_by:
            gone.unlink()
        else:
            gone.write_text(side)
        git("add", "--all")
        git("commit", "--quiet", "--message", side)
        return git("rev-parse", "HEAD")

    commit("before")
    git("switch", "--quiet", "--create", "work")
    work = commit("work")
    git("switch", "--quiet", start)
    known = commit("start")
    # The agent takes the picture of the start and keeps the file that one side removed.
    git("switch", "--quiet", "--create", "joined", work)
    _merge(git, start)
    git("checkout", "--theirs", "logo.bin")
    git("add", "logo.bin", "gone.txt")
    git("commit", "--quiet", "--message", "Bring both together")
    joined = git("rev-parse", "HEAD")
    git("switch", "--quiet", start)
    # The two trees are equal, so that they alone do not show the conflicts.
    merge = ["git", "merge-tree", "--write-tree", "--no-messages", start, work]
    done = subprocess.run(merge, cwd=trial_repository, capture_output=True, text=True)
    assert done.stdout.split()[0] == git("rev-parse", f"{joined}^{{tree}}")
    found = bring_in(trial_repository, joined, start, with_files=True, joins=work)
    assert found == Brought(start, "to_check", known, ("gone.txt", "logo.bin"))
    assert git("rev-parse", start) == known


def test_a_doubt_is_looked_at_although_git_does_the_same(
    trial_repository: Path, git: Git, start: str, both: Both
) -> None:
    work, known = both(same=False)
    joined = _join(trial_repository, git, work, start, text=None)
    ways = {"with_files": True, "joins": work, "in_doubt": True}
    found = bring_in(trial_repository, joined, start, **ways)
    assert found == Brought(start, "to_check", known)


def test_a_merge_has_to_hold_the_newest_start_and_the_work(
    trial_repository: Path,
    git: Git,
    start: str,
    both: Both,
    commit_file: CommitFile,
) -> None:
    work, known = both(same=False)
    joined = _join(trial_repository, git, work, start, text=None)
    # The agent began anew from the start and left the work out.
    git("switch", "--quiet", "--detach", known)
    without = commit_file(trial_repository, "other.txt", "x")
    git("switch", "--quiet", start)
    found = bring_in(trial_repository, without, start, with_files=True, joins=work)
    assert found == Brought(start, "lost")
    commit_file(trial_repository, "later.txt", "x")
    found = bring_in(trial_repository, joined, start, with_files=True, joins=work)
    assert found == Brought(start, "beside")


def test_a_copy_whose_work_does_not_count_leaves_no_branch(
    trial_repository: Path, git: Git, tmp_path: Path
) -> None:
    (tmp_path / "copies").mkdir()
    copies = copies_of(trial_repository, tmp_path / "copies")
    place = given(Workplace, owner=uuid4(), origin=None, keeps_work=False)
    before = git("for-each-ref")
    run = uuid4()
    folder = copies.open(run, place, new=True).working_copy
    (folder / "left.txt").write_text("x")
    assert copies.store(run, place) is None
    copies.remove(place)
    assert git("for-each-ref") == before
    assert list((tmp_path / "copies").iterdir()) == []


def test_work_below_a_copy_that_does_not_count_goes_along(
    trial_repository: Path, git: Git, tmp_path: Path
) -> None:
    (tmp_path / "copies").mkdir()
    copies = copies_of(trial_repository, tmp_path / "copies")
    above = given(Workplace, owner=uuid4(), origin=None, keeps_work=False)
    below = given(Workplace, owner=uuid4(), origin=above.owner)
    run = uuid4()
    copy = copies.open(run, above, new=True).working_copy
    (copies.open(run, below, new=True).working_copy / "part.txt").write_text("x")
    stored = copies.store(run, below)
    assert stored is not None
    # The agent above gets the work of the other one, as it always does.
    assert (stored.origin, stored.thread) == (above.owner, None)
    there = git("-C", str(copy), "show", "--name-only", "--format=", stored.branch)
    assert there.split() == ["part.txt"]
    copies.remove(below)
    # To merge it there is of no use, since that copy is not stored.
    git("-C", str(copy), "merge", "--quiet", "--no-edit", stored.branch)
    assert copies.store(run, above) is None
    (left,) = copies.store_from_below(run, above)
    assert (left.branch, left.commit) == (stored.branch, stored.commit)
    copies.remove(above)
    names = git("for-each-ref", "--format=%(refname:short)", "refs/heads/officina")
    assert names.splitlines() == [stored.branch]


def test_without_a_branch_nothing_can_be_said(
    trial_repository: Path, git: Git, work: str
) -> None:
    with pytest.raises(CopyError, match="has no branch team/next"):
        bring_in(trial_repository, work, "team/next", with_files=True)
    git("switch", "--quiet", "--detach")
    with pytest.raises(CopyError, match="No branch is checked out"):
        bring_in(trial_repository, work, None, with_files=True)


def test_a_worker_gives_up_after_some_attempts(
    trial_repository: Path, start: str, work: str, tmp_path: Path
) -> None:
    folder = tmp_path / "repositories"
    folder.mkdir()
    copies = Copies(Repositories(folder), None)
    source = given(
        Source,
        repository="parking",
        branch=None,
        commit=work,
        thread_branch=None,
        remote=None,
    )
    task = given(
        BringIn,
        id=uuid4(),
        run_id=uuid4(),
        source=source,
        start_branch=None,
        commit=work,
        with_files=True,
    )
    for attempt in (1, 2):
        with pytest.raises(CopyError, match="no repository"):
            asyncio.run(bring_result_in(copies, task, attempt))
    failed = asyncio.run(bring_result_in(copies, task, 3))
    assert failed == given(BroughtIn, task=task.id, state="failed", branch=None)
    shutil.copytree(trial_repository, folder / "parking")
    brought = asyncio.run(bring_result_in(copies, task, 1))
    assert brought == given(BroughtIn, task=task.id, state="brought_in", branch=start)


def test_an_unexpected_error_ends_the_attempts_too(
    monkeypatch: pytest.MonkeyPatch, caplog: pytest.LogCaptureFixture, tmp_path: Path
) -> None:
    def fails(*_: Any) -> None:
        raise OSError("made-up-value")

    copies = Copies(Repositories(tmp_path), None)
    monkeypatch.setattr(copies, "bring_in", fails)
    task = BringIn.model_construct(**usual(BringIn, id=uuid4(), run_id=uuid4()))
    for attempt in (1, 2):
        with pytest.raises(OSError, match="made-up-value"):
            asyncio.run(bring_result_in(copies, task, attempt))
    failed = asyncio.run(bring_result_in(copies, task, 3))
    assert failed == given(BroughtIn, task=task.id, state="failed", branch=None)
    assert "OSError in benethos_officina_worker.turns.closing" in caplog.text
    assert "made-up-value" not in caplog.text


def _builds_on_the_first(
    messages: list[ModelMessage], info: AgentInfo
) -> ModelResponse:
    """Read the file. Write it when it is not there, or else say what it holds."""
    last = messages[-1].parts[-1]
    if not isinstance(last, ToolReturnPart):
        return ModelResponse([ToolCallPart("read_file", {"path": "fees.txt"})])
    if "There is no file" in str(last.content):
        call = {"path": "fees.txt", "text": "Three euros."}
        return ModelResponse([ToolCallPart("write_file", call)])
    return ModelResponse([TextPart(f"I found: {last.content}")])


async def test_a_thread_finds_the_confirmed_work_of_the_one_before(
    whole_server: Any, open_line: OpenLine, run_worker: RunWorker, tmp_path: Path
) -> None:
    api = whole_server.api
    for folder in ("repositories", "copies"):
        (tmp_path / folder).mkdir()
    first = await open_line(name="fees", makes_repository=True)
    await first.enter("a", "engineer")
    async with run_worker(
        _builds_on_the_first,
        tmp_path,
        tmp_path / "copies",
        repositories=tmp_path / "repositories",
    ):
        assert await first.ended() == ["finished"]
        closed = await api.post(f"{first.url}/close", json={"take_result": True})
        assert closed.json()["result"]["state"] == "waiting"
        async with asyncio.timeout(20):
            while (found := (await api.get(first.url)).json()["result"])[
                "state"
            ] == "waiting":
                await asyncio.sleep(0.02)
        (run,) = await first.runs()
        assert found == {
            "state": "brought_in",
            "taken": True,
            "commit": run["commit"],
            "start_branch": "main",
            "reason": None,
            "said": None,
            "confirmed_by_user": whole_server.user,
            "request_to_merge": None,
            "counts_to": None,
        }
        path = f"/api/projects/{closed.json()['project_id']}/threads"
        other = (await api.post(path, json={"title": "Other"})).json()["id"]
        url = f"/api/threads/{other}/runs"
        await api.post(url, json={"task": "b", "type": "engineer"})
        async with asyncio.timeout(20):
            while (run := (await api.get(url)).json()[0])["answer"] is None:
                await asyncio.sleep(0.02)
    assert run["answer"] == "I found: 1\tThree euros."
    assert run["start_commit"] == found["commit"]
    # A person who opens the folder of the repository sees the work.
    (repository,) = (tmp_path / "repositories").iterdir()
    assert (repository / "fees.txt").read_text() == "Three euros."


class _Threads:
    """Two threads of a project in which each run writes a file of its own."""

    def __init__(self, api: Any, lines: dict[str, str]) -> None:
        self._api = api
        self._urls = lines

    async def run(self, name: str) -> dict[str, Any]:
        """Let a run of a thread write a file, and return the run."""
        url = f"{self._urls[name]}/runs"
        count = len((await self._api.get(url)).json())
        await self._api.post(url, json={"task": "Write.", "type": "engineer"})
        async with asyncio.timeout(30):
            while (run := (await self._api.get(url)).json()[count])["answer"] is None:
                await asyncio.sleep(0.02)
        return dict(run)

    async def take(self, name: str) -> dict[str, Any]:
        """Close a thread with its result. Return the result once it is settled."""
        url = self._urls[name]
        await self._api.post(f"{url}/close", json={"take_result": True})
        async with asyncio.timeout(30):
            while True:
                result = (await self._api.get(url)).json()["result"]
                if result["state"] not in ("waiting", "joining"):
                    return dict(result)
                await asyncio.sleep(0.02)

    async def open_again(self, name: str) -> None:
        answer = await self._api.post(f"{self._urls[name]}/reopen")
        assert answer.status_code == 200, answer.text


async def test_a_thread_that_is_opened_again_goes_on_from_the_newest_start(
    whole_server: Any, open_line: OpenLine, run_worker: RunWorker, tmp_path: Path
) -> None:
    """So no agent has to bring its next result together with what others did."""
    api, numbers = whole_server.api, itertools.count(1)

    def writes(messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if isinstance(messages[-1].parts[-1], ToolReturnPart):
            return ModelResponse([TextPart("It is written.")])
        call = {"path": f"{next(numbers)}.txt", "text": "a"}
        return ModelResponse([ToolCallPart("write_file", call)])

    for folder in ("repositories", "copies"):
        (tmp_path / folder).mkdir()
    line = await open_line(name="fees", makes_repository=True)
    (project,) = (await api.get("/api/projects")).json()
    path = f"/api/projects/{project['id']}/threads"
    other = (await api.post(path, json={"title": "Other"})).json()["id"]
    threads = _Threads(api, {"one": line.url, "other": f"/api/threads/{other}"})
    async with run_worker(
        writes,
        tmp_path,
        tmp_path / "copies",
        repositories=tmp_path / "repositories",
    ):
        await threads.run("one")
        assert (await threads.take("one"))["state"] == "brought_in"
        await threads.run("other")
        start = await threads.take("other")
        await threads.open_again("one")
        run = await threads.run("one")
        assert (run["start_branch"], run["start_commit"]) == ("main", start["commit"])
        result = await threads.take("one")
    assert (result["state"], result["commit"]) == ("brought_in", run["commit"])
    # No agent had anything to bring together.
    assert len(await line.runs()) == 2
    (repository,) = (tmp_path / "repositories").iterdir()
    files = {one.name for one in repository.iterdir() if one.name != ".git"}
    assert files == {"1.txt", "2.txt", "3.txt"}
