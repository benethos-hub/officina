"""The branch of a thread moves forward only."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.events import ThreadBranchData
from benethos_officina_worker.copies.branches import move_branch, stored_commit
from benethos_officina_worker.copies.git import GitError, OnMachine

CommitFile = Callable[[Path, str, str], str]
LASTING = "officina/parking_1/count_2"


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def work(trial_repository: Path, commit_file: CommitFile) -> Path:
    """A repository with the branches ``one`` and ``two``, which begins at ``one``."""
    for name in ("one", "two"):
        _git(trial_repository, "switch", "--quiet", "--create", name)
        commit_file(trial_repository, f"{name}.txt", "words")
    _git(trial_repository, "switch", "--quiet", "main")
    return trial_repository


def _moved(repository: Path, branch: str) -> str | None:
    thread = move_branch(OnMachine(repository), LASTING, branch)
    if thread is None:
        return None
    assert thread.branch == LASTING
    return thread.outcome


def _is_at(repository: Path) -> str:
    return _git(repository, "rev-parse", LASTING)


def test_a_branch_moves_forward_and_never_back(work: Path) -> None:
    for name in ("one", "two"):
        assert _moved(work, name) == "moved"
        assert _is_at(work) == _git(work, "rev-parse", name)
    # A worker that was lost before it reported does the same again. By then the
    # branch can hold more.
    for name in ("two", "one"):
        assert _moved(work, name) == "moved"
        assert _is_at(work) == _git(work, "rev-parse", "two")


def test_no_hook_runs_when_a_branch_moves(work: Path) -> None:
    hooks = work / ".git" / "hooks"
    hooks.mkdir(exist_ok=True)
    hook = hooks / "reference-transaction"
    hook.write_text("#!/bin/sh\necho words > ran-by-the-hook\n", newline="\n")
    hook.chmod(0o755)
    assert _moved(work, "one") == "moved"
    assert list(work.rglob("ran-by-the-hook")) == []
    # Git by itself runs it.
    _git(work, "branch", "another")
    assert list(work.rglob("ran-by-the-hook")) != []


def test_the_longest_name_of_a_branch_is_given(work: Path) -> None:
    longest = f"officina/{'p' * 60}_{uuid4()}/{'c' * 60}_{uuid4()}"
    repository = OnMachine(work)
    for name in ("one", "two"):
        moved = move_branch(repository, longest, name)
        assert moved == ThreadBranchData(branch=longest, outcome="moved")
        assert stored_commit(repository, longest) == _git(work, "rev-parse", name)


def test_a_branch_that_holds_something_else_stays(
    work: Path, commit_file: CommitFile
) -> None:
    _git(work, "switch", "--quiet", "--create", LASTING)
    commit = commit_file(work, "person.txt", "words")
    _git(work, "switch", "--quiet", "main")
    assert _moved(work, "one") == "beside"
    assert _is_at(work) == commit


def test_a_branch_that_is_checked_out_in_a_second_work_tree_stays(
    work: Path, tmp_path: Path
) -> None:
    assert _moved(work, "one") == "moved"
    _git(work, "worktree", "add", "--quiet", str(tmp_path / "second"), LASTING)
    assert _moved(work, "two") == "in_use"
    assert _is_at(work) == _git(work, "rev-parse", "one")


def test_a_name_that_git_cannot_give_leaves_no_branch(work: Path) -> None:
    # A branch cannot lie below another branch.
    _git(work, "branch", LASTING.rpartition("/")[0])
    assert _moved(work, "one") is None


def test_a_branch_that_another_one_moved_is_looked_at_again(work: Path) -> None:
    class Slow(OnMachine):
        """Another worker moves the branch just before this one does."""

        def git(self, *arguments: str, target: Path | None = None) -> str:
            if arguments[0] == "fetch" and not self.late:
                self.late = True
                _git(work, "branch", LASTING, "two")
                raise GitError("fetch")
            return super().git(*arguments, target=target)

        late = False

    thread = move_branch(Slow(work), LASTING, "one")
    assert thread is not None
    assert thread.outcome == "moved"
    assert _is_at(work) == _git(work, "rev-parse", "two")
