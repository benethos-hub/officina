"""Git says which files of a working copy are in the repository or get there."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.turns import Source, Workplace
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.turns.workplace import PlaceOfAgent, WorkplaceOfAgent
from given_messages import given

RUN = uuid4()
LIMIT = 2_000
INNER = "other/inner.md"
# Each file that the test writes, and whether Git says that it gets into the repository.
WRITTEN = {
    "README.md": True,
    "docs/Über uns [1].md": True,
    "docs/plan.md": True,
    # The line that leaves a folder out counts for new files alone.
    "out/kept.md": True,
    "out/table.csv": False,
    "docs/run.log": False,
    # The copy of the agent holds another repository. Its files get there all the same.
    INNER: False,
}


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True
    )
    return done.stdout.decode()


@pytest.fixture
def copies(trial_repository: Path, tmp_path: Path) -> Copies:
    folder = tmp_path / "copies"
    folder.mkdir()
    source = given(
        Source,
        repository=trial_repository.name,
        branch=None,
        commit=None,
        thread_branch=None,
        remote=None,
        largest_file=LIMIT,
    )
    repositories = Repositories(trial_repository.parent)
    return Copies(repositories, folder, source=source)


def _write(folder: Path) -> None:
    """Do what an agent can do with its copy."""
    for name in WRITTEN:
        (folder / name).parent.mkdir(exist_ok=True)
        (folder / name).write_text("words")
    _git(folder, "add", "--force", "out/kept.md")
    (folder / ".gitignore").write_text("out/\n*.log\n")
    other = folder / "other"
    _git(other, "init", "--quiet")
    _git(other, "add", "inner.md")
    author = ("-c", "user.name=Any", "-c", "user.email=any@example.org")
    _git(other, *author, "commit", "--quiet", "--message", "Any")


def test_git_names_the_files_that_come_into_the_branch(
    copies: Copies, trial_repository: Path
) -> None:
    copy = given(Workplace, owner=uuid4(), origin=None)
    folder = copies.open(RUN, copy, new=True).working_copy
    _write(folder)
    found = {name: copies.in_repository(copy, name, 5) for name in WRITTEN}
    assert found == WRITTEN
    assert not copies.in_repository(copy, "gone.md", 5)
    stored = copies.store(RUN, copy)
    assert stored is not None
    listed = _git(trial_repository, "ls-tree", "-r", "-z", "--name-only", stored.branch)
    there = {name: name in listed.split("\0") for name in WRITTEN}
    assert there == WRITTEN | {INNER: True}
    # Nobody can ask a workplace that is closed.
    assert not copies.in_repository(copy, "README.md", 5)
    no_work = given(Workplace, owner=uuid4(), origin=None, keeps_work=False)
    (copies.open(RUN, no_work, new=True).working_copy / "review.md").write_text("x")
    assert not copies.in_repository(no_work, "review.md", 1)


def test_a_file_above_the_limit_does_not_get_there(copies: Copies) -> None:
    copy = given(Workplace, owner=uuid4(), origin=None)
    copies.open(RUN, copy, new=True)
    asked = [copies.in_repository(copy, "README.md", LIMIT + more) for more in (0, 1)]
    assert asked == [True, False]


async def test_an_agent_asks_only_when_it_has_a_copy(copies: Copies) -> None:
    no_tree: Any = None
    for has_copy in (True, False):
        workplace = given(Workplace, owner=uuid4(), has_copy=has_copy, origin=None)
        one = WorkplaceOfAgent(workplace, own=True, new=True)
        around = await PlaceOfAgent(copies, RUN, no_tree, one).open()
        if around.in_repository is None:
            assert not has_copy
        else:
            assert around.in_repository("README.md", 5)
    only_reads = await PlaceOfAgent(copies, RUN, no_tree).open()
    assert only_reads.in_repository is None
