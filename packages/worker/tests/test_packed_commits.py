"""What comes out of a sandbox as packed commits is looked at before Git takes it."""

from __future__ import annotations

import subprocess
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_worker.copies.branches import give_branch, unpack
from benethos_officina_worker.copies.git import GitError, OnMachine
from given_copies import make_repository

BRANCH = "officina/aaaaaaaa/bbbbbbbb"


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def other(tmp_path: Path) -> Path:
    """A repository of the machine that has nothing to do with the run."""
    folder = tmp_path / "other"
    folder.mkdir()
    (folder / "own.txt").write_text("words of another project")
    make_repository(folder)
    return folder


class Steered(OnMachine):
    """A repository in a sandbox where a program writes the packed file."""

    def __init__(self, folder: Path, content: bytes) -> None:
        super().__init__(folder)
        self._content = content

    def git(
        self, *arguments: str, target: Path | None = None, or_ends_with: int = 0
    ) -> str:
        if target is None:
            return super().git(*arguments, or_ends_with=or_ends_with)
        target.write_bytes(self._content)
        return ""


def _not_packed(other: Path) -> list[bytes]:
    place = (other / ".git").as_posix().encode()
    return [
        b"gitdir: " + place + b"\n",
        b"",
        b"# v4 git bundle\n",
        b"# v2 git bundle" + place,
    ]


@pytest.mark.parametrize("which", range(4))
def test_a_file_that_is_no_bundle_is_not_taken(
    which: int, trial_repository: Path, other: Path, tmp_path: Path
) -> None:
    packed = tmp_path / "work.bundle"
    packed.write_bytes(_not_packed(other)[which])
    with pytest.raises(GitError):
        OnMachine(trial_repository).take(packed, "HEAD:refs/heads/taken")
    assert _git(trial_repository, "branch", "--list", "taken") == ""


def test_no_other_repository_comes_in_with_the_work(
    trial_repository: Path, other: Path, tmp_path: Path
) -> None:
    start = _git(trial_repository, "rev-parse", "HEAD")
    copy = Steered(trial_repository, _not_packed(other)[0])
    packed = tmp_path / "work.bundle"
    with pytest.raises(GitError):
        give_branch(copy, OnMachine(trial_repository), BRANCH, "0" * 40, start, packed)
    assert _git(trial_repository, "branch", "--list", "officina/*") == ""
    assert not packed.exists()


def test_no_other_repository_comes_into_a_copy_below(
    trial_repository: Path, other: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "below"
    with pytest.raises(GitError):
        unpack(
            Steered(trial_repository, _not_packed(other)[0]), folder, BRANCH, uuid4()
        )
    assert _git(folder, "for-each-ref") == ""


@pytest.mark.parametrize("version", [2, 3])
def test_packed_commits_are_taken(
    version: int, trial_repository: Path, other: Path, tmp_path: Path
) -> None:
    packed = tmp_path / "work.bundle"
    _git(
        other,
        "bundle",
        "create",
        "--quiet",
        f"--version={version}",
        str(packed),
        "HEAD",
    )
    OnMachine(trial_repository).take(packed, "HEAD:refs/heads/taken")
    assert _git(trial_repository, "show", "taken:own.txt") == "words of another project"


def test_a_commit_with_a_folder_of_git_is_not_taken(
    trial_repository: Path, other: Path, tmp_path: Path
) -> None:
    """Git itself makes no such commit. A program in a sandbox can."""
    blob = _git(other, "rev-parse", "HEAD:own.txt")
    entry = b"100644 .git\0" + bytes.fromhex(blob)
    tree = subprocess.run(
        ["git", "hash-object", "-t", "tree", "--literally", "-w", "--stdin"],
        cwd=other,
        input=entry,
        check=True,
        capture_output=True,
    ).stdout.decode()
    author = ("-c", "user.name=Any", "-c", "user.email=any@example.org")
    commit = _git(other, *author, "commit-tree", tree.strip(), "-m", "Any")
    _git(other, "branch", "planted", commit)
    packed = tmp_path / "work.bundle"
    _git(other, "bundle", "create", "--quiet", str(packed), "planted")
    with pytest.raises(GitError):
        OnMachine(trial_repository).take(packed, "planted:refs/heads/taken")
    assert _git(trial_repository, "branch", "--list", "taken") == ""


def test_packed_commits_that_are_not_the_work_leave_no_branch(
    trial_repository: Path, other: Path, tmp_path: Path
) -> None:
    """The work was looked at, and another commit came out."""
    made = tmp_path / "made.bundle"
    _git(other, "bundle", "create", "--quiet", str(made), "HEAD")
    start = _git(trial_repository, "rev-parse", "HEAD")
    copy = Steered(trial_repository, made.read_bytes())
    with pytest.raises(GitError):
        give_branch(
            copy,
            OnMachine(trial_repository),
            BRANCH,
            "0" * 40,
            start,
            tmp_path / "work.bundle",
        )
    assert _git(trial_repository, "branch", "--list", "officina/*") == ""
