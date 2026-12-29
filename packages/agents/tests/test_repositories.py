"""A worker finds the repository of a project below one folder."""

from __future__ import annotations

import shutil
import subprocess
from pathlib import Path

import pytest
from pydantic import ValidationError

from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.copies.repositories import Repositories
from agent_xt_common.messaging.turns import Source


def _source(name: str) -> Source:
    return Source(
        repository=name, branch=None, commit=None, thread_branch=None, remote=None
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
    repositories = Repositories(tmp_path, folder)
    assert repositories.of(_source("parking")) == folder / "parking"
    assert repositories.of(_source("library")) == folder / "library"
    # Without a source it is the folder that the worker was started on.
    assert repositories.of(None) == tmp_path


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
        Repositories(tmp_path, folder).of(_source(name))
    assert tmp_path.name not in str(refused.value)


def test_a_folder_inside_of_a_repository_is_none(trial_repository: Path) -> None:
    (trial_repository / "inner").mkdir()
    with pytest.raises(CopyError, match="no Git repository"):
        Repositories(trial_repository, trial_repository).of(_source("inner"))


def test_a_worker_without_the_folder_says_so(tmp_path: Path) -> None:
    with pytest.raises(CopyError, match="without a folder of repositories"):
        Repositories(tmp_path).of(_source("parking"))


@pytest.mark.parametrize(
    "name",
    ["", ".", "..", "../parking", "a/b", "a\\b", "/parking", "c:parking", "parking\n"]
    + [".git", ".parking", "a..b", "-a", "a b", "ä", "a" * 101],
)
def test_a_name_leads_out_of_the_folder_in_no_task(name: str) -> None:
    with pytest.raises(ValidationError):
        _source(name)


@pytest.mark.parametrize(
    "name", ["Parking", "parking_lot", "parking.lot", "2-cars", "a" * 100]
)
def test_a_name_leads_directly_below_the_folder(name: str, tmp_path: Path) -> None:
    _make(tmp_path / name)
    found = Repositories(tmp_path, tmp_path).of(_source(name))
    assert found.resolve().parent == tmp_path.resolve()


def _make(folder: Path) -> None:
    author = ("-c", "user.name=A person", "-c", "user.email=person@example.org")
    commit = (*author, "commit", "--quiet", "--allow-empty", "--message", "Begin")
    folder.mkdir()
    for arguments in (("init", "--quiet"), commit):
        subprocess.run(["git", *arguments], cwd=folder, check=True)
