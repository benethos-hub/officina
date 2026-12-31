"""The files that agents without a working copy read are those of one commit."""

from __future__ import annotations

import subprocess
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.turns import Source, Workplace
from benethos_officina_worker.copies import reading
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.repositories import Repositories, Start
from given_messages import given

RUN = uuid4()
CommitFile = Callable[[Path, str, str], str]


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    folder = tmp_path / "copies"
    folder.mkdir()
    return folder


@pytest.fixture
def copies(trial_repository: Path, folder: Path) -> Copies:
    """The copies of a run that works on the trial repository."""
    repositories = Repositories(trial_repository.parent)
    return Copies(repositories, folder).made_from(
        given(
            Source,
            repository=trial_repository.name,
            branch=None,
            commit=None,
            thread_branch=None,
            remote=None,
        )
    )


def test_the_files_are_those_of_the_commit_and_have_no_history(
    copies: Copies, trial_repository: Path, commit_file: CommitFile
) -> None:
    commit = commit_file(trial_repository, "a.txt", "first")
    commit_file(trial_repository, "a.txt", "second")
    (trial_repository / "a.txt").write_text("not committed")
    files = copies.started_at(commit).for_reading(RUN)
    assert (files / "a.txt").read_text() == "first"
    assert (files / "README.md").is_file()
    assert not (files / ".git").exists()
    # They are made once. Nothing of the way there is left.
    assert copies.started_at(commit).for_reading(RUN) == files
    assert list(files.parent.iterdir()) == [files]


def test_no_program_that_the_repository_names_runs(
    copies: Copies, trial_repository: Path, commit_file: CommitFile
) -> None:
    commit_file(trial_repository, ".gitattributes", "*.txt filter=loud\n")
    commit = commit_file(trial_repository, "a.txt", "words")
    _git(trial_repository, "config", "filter.loud.smudge", "sh -c 'echo changed'")
    files = copies.started_at(commit).for_reading(RUN)
    assert (files / "a.txt").read_text() == "words"


def test_the_start_is_looked_up_once(copies: Copies, trial_repository: Path) -> None:
    commit = _git(trial_repository, "rev-parse", "HEAD")
    assert copies.start() == Start("main", commit)
    assert copies.started_at(commit).start() is None
    assert copies.made_from(None).start() is None
    _git(trial_repository, "switch", "--quiet", "--detach")
    assert copies.start() == Start(None, commit)


def test_a_commit_that_no_branch_holds_is_said_to_be_gone(
    copies: Copies, trial_repository: Path, commit_file: CommitFile, folder: Path
) -> None:
    commit = commit_file(trial_repository, "a.txt", "words")
    _git(trial_repository, "reset", "--quiet", "--hard", "HEAD~1")
    gone = copies.started_at(commit)
    copy = given(Workplace, owner=uuid4(), origin=None)
    for attempt in (
        lambda: gone.for_reading(RUN),
        lambda: gone.open(RUN, copy, new=True),
    ):
        with pytest.raises(CopyError, match="is in no branch of the repository"):
            attempt()
    assert list(folder.iterdir()) == []


def test_two_workers_make_the_files_at_the_same_time(
    copies: Copies, trial_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = copies.started_at(_git(trial_repository, "rev-parse", "HEAD"))
    rename = Path.rename

    def after_another(self: Path, target: Path) -> Path:
        monkeypatch.setattr(Path, "rename", rename)
        started.for_reading(RUN)
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", after_another)
    files = started.for_reading(RUN)
    assert list(files.parent.iterdir()) == [files]


def test_the_files_are_removed_and_twice_does_no_harm(
    copies: Copies, trial_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    started = copies.started_at(_git(trial_repository, "rev-parse", "HEAD"))
    files = started.for_reading(RUN)

    def fails(folder: Path) -> None:
        raise PermissionError

    with monkeypatch.context() as patched, pytest.raises(PermissionError):
        patched.setattr(reading, "remove_folder", fails)
        copies.remove_for_reading(RUN)
    # What is half gone is no place to read any more.
    assert not files.exists()
    for _ in range(2):
        copies.remove_for_reading(RUN)
        assert list(files.parent.iterdir()) == []


def test_a_worker_without_a_folder_for_copies_says_so(
    trial_repository: Path, tmp_path: Path
) -> None:
    source = given(
        Source,
        repository=trial_repository.name,
        branch=None,
        commit=_git(trial_repository, "rev-parse", "HEAD"),
        thread_branch=None,
        remote=None,
    )
    repositories = Repositories(trial_repository.parent)
    with pytest.raises(CopyError, match="no folder for workplaces"):
        Copies(repositories, None).made_from(source).for_reading(RUN)
