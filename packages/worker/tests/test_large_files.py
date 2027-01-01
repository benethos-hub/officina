"""A file above the limit of a repository comes into no commit."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.turns import Source, Workplace
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from given_messages import given

RUN = uuid4()
LIMIT = 2_000
SMALL, LARGE = "a" * LIMIT, "a" * (LIMIT + 1)
Open = Callable[[int | None], tuple[Copies, Workplace, Path]]


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


def _commit(folder: Path) -> tuple[int, str]:
    """Commit everything as an agent does. Return the code and what Git says."""
    _git(folder, "add", "--all")
    done = subprocess.run(
        ["git", "commit", "--quiet", "--message", "Work"],
        cwd=folder,
        check=False,
        capture_output=True,
        encoding="utf-8",
    )
    return done.returncode, done.stderr


@pytest.fixture
def open_copy(trial_repository: Path, tmp_path: Path) -> Open:
    """Open a copy of a repository with a limit for its files, or without one."""

    def open_copy(largest: int | None) -> tuple[Copies, Workplace, Path]:
        folder = tmp_path / "copies"
        folder.mkdir()
        repositories = Repositories(trial_repository.parent)
        source = given(
            Source,
            repository=trial_repository.name,
            branch=None,
            commit=None,
            thread_branch=None,
            remote=None,
            largest_file=largest,
        )
        copies, copy = Copies(repositories, folder, source=source), uuid4()
        workplace = given(Workplace, owner=copy, origin=None)
        return copies, workplace, copies.open(RUN, workplace, new=True).working_copy

    return open_copy


def test_a_commit_of_an_agent_with_a_large_file_is_refused(open_copy: Open) -> None:
    _, _, folder = open_copy(LIMIT)
    (folder / "small.txt").write_text(SMALL)
    (folder / "größe 1.txt").write_text(LARGE)
    code, said = _commit(folder)
    assert code != 0
    assert "Nothing was committed. These files are above 0.002 megabytes:" in said
    assert "\ngröße 1.txt\n" in said
    assert "small.txt" not in said
    # What the text says helps.
    _git(folder, "restore", "--staged", "größe 1.txt")
    _git(folder, "commit", "--quiet", "--message", "Work")
    assert _git(folder, "show", "--format=", "--name-only") == "small.txt"


def test_a_large_file_that_nobody_changed_holds_no_commit_up(
    open_copy: Open,
    trial_repository: Path,
    commit_file: Callable[[Path, str, str], str],
) -> None:
    commit_file(trial_repository, "large.txt", LARGE)
    copies, copy, folder = open_copy(LIMIT)
    (folder / "one.txt").write_text(SMALL)
    assert _commit(folder) == (0, "")
    (folder / "two.txt").write_text(SMALL)
    stored = copies.store(RUN, copy)
    assert stored is not None
    changed = _git(trial_repository, "diff", "--name-only", f"HEAD..{stored.branch}")
    assert changed.split() == ["one.txt", "two.txt"]


def test_what_is_too_large_is_left_out_when_the_work_is_stored(
    open_copy: Open, trial_repository: Path, caplog: pytest.LogCaptureFixture
) -> None:
    copies, copy, folder = open_copy(LIMIT)
    (folder / "small.txt").write_text(SMALL)
    for name in ("large [1].txt", "README.md"):
        (folder / name).write_text(LARGE)
    stored = copies.store(RUN, copy)
    assert stored is not None
    changed = _git(trial_repository, "diff", "--name-only", f"HEAD..{stored.branch}")
    # The file that was there before keeps what it had.
    assert changed == "small.txt"
    assert "2 files are too large and were not committed." in caplog.text


def test_nothing_but_a_large_file_leaves_no_branch(open_copy: Open) -> None:
    copies, copy, folder = open_copy(LIMIT)
    (folder / "large.txt").write_text(LARGE)
    assert copies.store(RUN, copy) is None


def test_a_repository_without_a_limit_takes_every_file(
    open_copy: Open, trial_repository: Path
) -> None:
    copies, copy, folder = open_copy(None)
    (folder / "one.txt").write_text(LARGE)
    assert _commit(folder) == (0, "")
    (folder / "two.txt").write_text(LARGE)
    stored = copies.store(RUN, copy)
    assert stored is not None
    changed = _git(trial_repository, "diff", "--name-only", f"HEAD..{stored.branch}")
    assert changed.split() == ["one.txt", "two.txt"]
