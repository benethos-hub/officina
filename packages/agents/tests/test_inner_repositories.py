"""A repository that lies inside of a copy keeps no file of an agent from the branch."""

from __future__ import annotations

import shlex
import subprocess
from collections.abc import Callable
from pathlib import Path
from uuid import uuid4

import pytest

from agent_xt_agents.copies.copies import Copies
from agent_xt_agents.copies.folders import remove_folder
from agent_xt_agents.copies.repositories import Repositories
from agent_xt_common.messaging.turns import Source, Workplace

RUN = uuid4()
LIMIT = 2_000
FILE = "100644"
AUTHOR = ("-c", "user.name=Any", "-c", "user.email=any@example.org")


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True
    )
    return done.stdout.decode().rstrip("\n")


def _begin(folder: Path, *, commits: bool) -> Path:
    """Begin a repository in a new folder that has one file."""
    folder.mkdir(parents=True)
    (folder / "file.txt").write_text("words")
    _git(folder, "init", "--quiet")
    if commits:
        _git(folder, "add", "file.txt")
        _git(folder, *AUTHOR, "commit", "--quiet", "--message", "Any")
    return folder


class Copy:
    """The working copy of an agent, and what its worker does with it."""

    def __init__(self, source: Path, copies: Path, largest: int | None) -> None:
        copies.mkdir()
        made_from = Source(
            repository=source.name,
            branch=None,
            commit=None,
            thread_branch=None,
            remote=None,
            largest_file=largest,
        )
        repositories = Repositories(copies, source.parent)
        self.copies = Copies(repositories, copies, source=made_from)
        self.workplace = Workplace(owner=uuid4(), origin=None)
        self.folder = self.copies.open(RUN, self.workplace, new=True).working_copy
        self._source = source

    def begin(self, name: str, *, commits: bool = True) -> Path:
        return _begin(self.folder / name, commits=commits)

    def commit(self) -> tuple[int, str]:
        """Commit everything as an agent does. Return the code and what Git says."""
        _git(self.folder, "add", "--all")
        done = subprocess.run(
            ["git", "commit", "--quiet", "--message", "Work"],
            cwd=self.folder,
            check=False,
            capture_output=True,
            encoding="utf-8",
        )
        return done.returncode, done.stderr

    def follow(self, said: str, begin: str, name: str) -> None:
        """Run the command of a refusal that begins like this, for one folder."""
        (command,) = (one for one in said.splitlines() if one.startswith(begin))
        command = command.replace("<folder>", shlex.quote(name))
        # Git brings a shell of its own along, also on Windows.
        command = command.replace("<name>", "put-away")
        _git(self.folder, "-c", f"alias.follow=!{command}", "follow")

    def stored(self) -> dict[str, str]:
        """Store the work. Return what is new in the branch, each with its kind."""
        stored = self.copies.store(RUN, self.workplace)
        assert stored is not None
        before, after = (
            _git(self._source, "ls-tree", "-r", "-z", commit).split("\0")[:-1]
            for commit in ("HEAD", stored.branch)
        )
        entries = (one.partition("\t") for one in after if one not in before)
        return {path: about.split()[0] for about, _, path in entries}


Open = Callable[[int | None], Copy]


@pytest.fixture
def open_copy(trial_repository: Path, tmp_path: Path) -> Open:
    """Open a copy with a limit for the files of a commit, or without one."""
    return lambda largest: Copy(trial_repository, tmp_path / "copies", largest)


@pytest.fixture
def copy(open_copy: Open) -> Copy:
    return open_copy(None)


@pytest.mark.parametrize("largest", [LIMIT, None])
def test_a_commit_that_would_lack_files_is_refused(
    open_copy: Open, largest: int | None
) -> None:
    copy = open_copy(largest)
    (copy.folder / "plain.txt").write_text("words")
    copy.begin("drei und ä")
    code, said = copy.commit()
    assert code != 0
    assert "None of the files in there would be in the commit:\ndrei und ä\n" in said
    assert "plain.txt" not in said
    # What the text says helps.
    copy.follow(said, "mv ", "drei und ä")
    assert copy.commit() == (0, "")
    shown = _git(copy.folder, "show", "--format=", "--name-only", "-z").split("\0")
    assert shown[:-1] == ["drei und ä/file.txt", "plain.txt"]


def test_an_agent_can_leave_such_a_folder_out(copy: Copy) -> None:
    (copy.folder / "plain.txt").write_text("words")
    copy.begin("two")
    _, said = copy.commit()
    copy.follow(said, "git rm ", "two")
    assert copy.commit() == (0, "")
    assert copy.stored() == {"plain.txt": FILE}


def test_a_pointer_whose_repository_is_gone_is_refused_too(copy: Copy) -> None:
    folder = copy.begin("two")
    _git(copy.folder, "add", "--all")
    remove_folder(folder / ".git")
    code, said = copy.commit()
    assert code != 0
    copy.follow(said, "mv ", "two")
    assert copy.commit() == (0, "")
    assert copy.stored() == {"two/file.txt": FILE}


def test_a_refusal_names_large_files_and_folders(open_copy: Open) -> None:
    copy = open_copy(LIMIT)
    (copy.folder / "large.txt").write_text("a" * (LIMIT + 1))
    copy.begin("two")
    # A setting of the copy hides a pointer from most calls of Git.
    _git(copy.folder, "config", "diff.ignoreSubmodules", "all")
    _, said = copy.commit()
    assert "megabytes:\nlarge.txt\n" in said
    assert "in the commit:\ntwo\n" in said


def test_the_copy_of_an_agent_below_begins_with_the_files(copy: Copy) -> None:
    copy.begin("two")
    _, said = copy.commit()
    copy.follow(said, "mv ", "two")
    assert copy.commit() == (0, "")
    below = Workplace(owner=uuid4(), origin=copy.workplace.owner)
    folder = copy.copies.open(RUN, below, new=True).working_copy
    assert (folder / "two" / "file.txt").read_text() == "words"
