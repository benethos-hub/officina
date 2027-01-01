"""A worker finds the repository of a project below one folder."""

from __future__ import annotations

import shutil
import subprocess
from collections.abc import Callable
from pathlib import Path

import pytest
from pydantic import ValidationError

from benethos_officina_common.messaging.turns import Source
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.repositories import Repositories, Start
from given_copies import make_repository
from given_messages import given
from running_git import run_git


def _source(name: str, *, make: bool = False) -> Source:
    return given(
        Source,
        repository=name,
        branch=None,
        commit=None,
        thread_branch=None,
        remote=None,
        make=make,
    )


@pytest.fixture
def folder(tmp_path: Path, trial_repository: Path) -> Path:
    """A folder with two repositories, a plain folder and a file."""
    folder = tmp_path / "repositories"
    folder.mkdir()
    for name in ("parking", "library"):
        shutil.copytree(trial_repository, folder / name)
    (folder / "plain").mkdir()
    (folder / "file").write_text("words")
    return folder


def test_a_repository_is_found_by_its_name(folder: Path, tmp_path: Path) -> None:
    repositories = Repositories(folder)
    assert repositories.of(_source("parking")) == folder / "parking"
    assert repositories.of(_source("library")) == folder / "library"


@pytest.mark.parametrize(
    ("name", "reason"),
    [
        ("other", "This worker has no repository with the name other."),
        ("file", "This worker has no repository with the name file."),
        ("plain", "The folder plain of this worker is no Git repository"),
    ],
)
def test_what_is_no_repository_is_refused_without_a_path(
    name: str, reason: str, folder: Path, tmp_path: Path
) -> None:
    with pytest.raises(CopyError, match=reason) as refused:
        Repositories(folder).of(_source(name))
    assert tmp_path.name not in str(refused.value)


def test_a_folder_inside_of_a_repository_is_none(trial_repository: Path) -> None:
    (trial_repository / "inner").mkdir()
    with pytest.raises(CopyError, match="no Git repository"):
        Repositories(trial_repository).of(_source("inner"))


def test_a_worker_without_the_folder_says_so(tmp_path: Path) -> None:
    with pytest.raises(CopyError, match="without a folder of repositories"):
        Repositories().of(_source("parking"))


@pytest.mark.parametrize(
    "name",
    ["", ".", "..", "../parking", "a/b", "a\\b", "/parking", "c:parking", "parking\n"]
    + [".git", ".parking", "a..b", "-a", "a b", "ä", "a" * 101],
)
def test_a_name_leads_out_of_the_folder_in_no_task(name: str) -> None:
    with pytest.raises(ValidationError):
        _source(name)


def test_a_name_of_a_hundred_characters_is_taken() -> None:
    # The longest name makes no folder here. Its path gets too long on Windows below
    # a deep folder of the tests.
    assert _source("a" * 100).repository == "a" * 100


@pytest.mark.parametrize("name", ["Parking", "parking_lot", "parking.lot", "2-cars"])
def test_a_name_leads_directly_below_the_folder(name: str, tmp_path: Path) -> None:
    _make(tmp_path / name)
    found = Repositories(tmp_path).of(_source(name))
    assert found.resolve().parent == tmp_path.resolve()


def test_a_repository_is_made_with_one_empty_commit(tmp_path: Path) -> None:
    repositories = Repositories(tmp_path)
    with pytest.raises(CopyError, match="no repository with the name fees"):
        repositories.start_of(_source("fees"))
    start = repositories.start_of(_source("fees", make=True))
    assert start.branch == "main"
    folder = tmp_path / "fees"
    assert run_git(folder, "log", "--format=%H %ae") == (
        f"{start.commit} officina@example.org"
    )
    assert run_git(folder, "ls-files") == ""
    # From then on it is one as every other.
    assert repositories.start_of(_source("fees", make=True)) == start
    assert repositories.start_of(_source("fees")) == start
    assert list(tmp_path.iterdir()) == [folder]


def test_two_workers_that_begin_at_once_make_one_repository(
    tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The one that comes second takes the repository of the first."""
    repositories, source = Repositories(tmp_path), _source("fees", make=True)
    rename, first = Path.rename, []

    def after_another(self: Path, target: Path) -> Path:
        monkeypatch.setattr(Path, "rename", rename)
        first.append(repositories.start_of(source))
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", after_another)
    assert [repositories.start_of(source)] == first
    assert list(tmp_path.iterdir()) == [tmp_path / "fees"]


@pytest.mark.parametrize("named", [None, "main", "gone"])
def test_a_run_begins_at_the_start_once_that_holds_the_work_of_its_thread(
    named: str | None, tmp_path: Path, commit_file: Callable[[Path, str, str], str]
) -> None:
    repository = tmp_path / "parking"
    repository.mkdir()
    make_repository(repository)
    run_git(repository, "switch", "--quiet", "--create", "thread")
    left = commit_file(repository, "one.txt", "of the thread")
    run_git(repository, "switch", "--quiet", "main")
    source = _source("parking").model_copy(
        update={"branch": "thread", "start_branch": named}
    )
    repositories = Repositories(tmp_path)
    assert repositories.start_of(source) == Start("thread", left)
    run_git(repository, "merge", "--quiet", "--ff-only", "thread")
    newest = commit_file(repository, "two.txt", "of another thread")
    begun = Start("thread", left) if named == "gone" else Start("main", newest)
    assert repositories.start_of(source) == begun


def test_what_is_there_is_not_made_again(folder: Path, tmp_path: Path) -> None:
    repositories = Repositories(folder)
    before = repositories.start_of(_source("parking"))
    assert repositories.start_of(_source("parking", make=True)) == before
    with pytest.raises(CopyError, match="no Git repository"):
        repositories.start_of(_source("plain", make=True))
    assert list((folder / "plain").iterdir()) == []


def test_a_repository_that_cannot_be_made_is_refused_without_a_path(
    tmp_path: Path,
) -> None:
    repositories = Repositories(tmp_path / "missing")
    with pytest.raises(CopyError, match="could not be made") as refused:
        repositories.start_of(_source("fees", make=True))
    assert tmp_path.name not in str(refused.value)


def _make(folder: Path) -> None:
    author = ("-c", "user.name=A person", "-c", "user.email=person@example.org")
    commit = (*author, "commit", "--quiet", "--allow-empty", "--message", "Begin")
    folder.mkdir()
    for arguments in (("init", "--quiet"), commit):
        subprocess.run(["git", *arguments], cwd=folder, check=True)
