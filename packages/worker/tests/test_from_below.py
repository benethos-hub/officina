"""Work of the agents below that the owner of a copy did not merge is not lost."""

from __future__ import annotations

import subprocess
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.branches import branch_of, folder_of
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.turns.workplace import PlaceOfAgent, WorkplaceOfAgent
from given_copies import copies_of
from given_messages import given

RUN = uuid4()


def _git(folder: Path, *arguments: str) -> str:
    done = subprocess.run(
        ["git", *arguments], cwd=folder, check=True, capture_output=True, text=True
    )
    return done.stdout.strip()


@pytest.fixture
def copies(trial_repository: Path, tmp_path: Path) -> Copies:
    (tmp_path / "copies").mkdir()
    return copies_of(trial_repository, tmp_path / "copies")


def _copy(origin: UUID | None = None) -> Workplace:
    return given(Workplace, owner=uuid4(), origin=origin)


def _work_below(copies: Copies, above: Workplace, name: str) -> str:
    """Let an agent below write a file and return the branch of its work."""
    below = _copy(above.owner)
    folder = copies.open(RUN, below, new=True).working_copy
    (folder / name).write_text("words")
    stored = copies.store(RUN, below)
    copies.remove(below)
    assert stored is not None
    return stored.branch


def test_a_branch_from_below_is_named_until_it_is_merged(copies: Copies) -> None:
    above = _copy()
    folder = copies.open(RUN, above, new=True).working_copy
    assert copies.not_merged(RUN, above) == []
    first = _work_below(copies, above, "first.txt")
    second = _work_below(copies, above, "second.txt")
    assert set(copies.not_merged(RUN, above)) == {first, second}
    _git(folder, "merge", "--quiet", "--no-edit", first)
    assert copies.not_merged(RUN, above) == [second]
    # Work that is merged and not committed can still be lost.
    _git(folder, "merge", "--quiet", "--no-ff", "--no-commit", second)
    assert copies.not_merged(RUN, above) == [second]
    _git(folder, "commit", "--quiet", "--no-edit")
    assert copies.not_merged(RUN, above) == []


def test_only_the_names_that_the_worker_gives_are_looked_for(copies: Copies) -> None:
    copy = _copy()
    folder = copies.open(RUN, copy, new=True).working_copy
    begin = _git(folder, "rev-parse", "HEAD")
    (folder / "own.txt").write_text("words")
    _git(folder, "add", "own.txt")
    _git(folder, "commit", "--quiet", "--message", "Add a file")
    of_run = folder_of(RUN)
    for name in (
        "notes",
        f"{of_run}/notes",
        f"{of_run}/0a0a0a0a/notes",
        f"{of_run}/0b0b0b0b-later",
        f"{folder_of(uuid4())}/0a0a0a0a",
    ):
        _git(folder, "branch", name)
    # Its own branch has a commit that the last one lacks, and all the others too.
    _git(folder, "switch", "--quiet", "--create", "work", begin)
    assert _git(folder, "branch", "--list", branch_of(RUN, copy.owner)) != ""
    assert copies.not_merged(RUN, copy) == []
    # A name that stands for other work already gets a number at its end.
    for name in (f"{of_run}/0c0c0c0c", f"{of_run}/0c0c0c0c-2"):
        _git(folder, "branch", name, branch_of(RUN, copy.owner))
    assert len(copies.not_merged(RUN, copy)) == 2


def test_nothing_is_named_when_git_cannot_say_it(copies: Copies) -> None:
    assert copies.not_merged(RUN, _copy()) == []
    copy = _copy()
    folder = copies.open(RUN, copy, new=True).working_copy
    _work_below(copies, copy, "first.txt")
    (folder / ".git" / "HEAD").write_text("nothing")
    assert copies.not_merged(RUN, copy) == []


async def test_only_who_has_a_copy_of_its_own_that_counts_can_ask(
    copies: Copies,
) -> None:
    no_tree: Any = None

    async def asks(place: Workplace, *, own: bool = True) -> bool:
        one = WorkplaceOfAgent(place, own=own, new=own)
        around = await PlaceOfAgent(copies, RUN, no_tree, one).open()
        return around.not_merged is not None

    copy = _copy()
    assert await asks(copy)
    assert not await asks(copy, own=False)
    assert not await asks(
        given(Workplace, owner=uuid4(), origin=None, keeps_work=False)
    )
    assert not await asks(given(Workplace, owner=uuid4(), origin=None, has_copy=False))


def test_what_is_not_merged_goes_along_beside_the_work(
    copies: Copies, trial_repository: Path
) -> None:
    above = _copy()
    folder = copies.open(RUN, above, new=True).working_copy
    first = _work_below(copies, above, "first.txt")
    second = _work_below(copies, above, "second.txt")
    _git(folder, "merge", "--quiet", "--no-edit", first)
    stored = copies.store(RUN, above)
    assert stored is not None
    # A worker can be lost before it reports what it did, so it comes twice.
    for _ in range(2):
        (left,) = copies.store_from_below(RUN, above)
        assert (left.branch, left.origin) == (second, None)
    copies.remove(above)
    assert copies.store_from_below(RUN, above) == ()
    names = _git(trial_repository, "branch", "--list", "--format=%(refname:short)")
    assert {stored.branch, second} <= set(names.splitlines())
    assert first not in names
    assert _git(trial_repository, "rev-parse", second) == left.commit
    assert _git(trial_repository, "show", f"{second}:second.txt") == "words"


def test_it_goes_along_from_level_to_level(
    copies: Copies, trial_repository: Path
) -> None:
    top = _copy()
    copies.open(RUN, top, new=True)
    middle = _copy(top.owner)
    copies.open(RUN, middle, new=True)
    branch = _work_below(copies, middle, "deep.txt")
    # The one in the middle did nothing itself.
    assert copies.store(RUN, middle) is None
    (left,) = copies.store_from_below(RUN, middle)
    assert (left.branch, left.origin) == (branch, top.owner)
    copies.remove(middle)
    assert copies.not_merged(RUN, top) == [branch]
    assert copies.store(RUN, top) is None
    (left,) = copies.store_from_below(RUN, top)
    assert (left.branch, left.origin) == (branch, None)
    assert _git(trial_repository, "show", f"{branch}:deep.txt") == "words"


def test_a_name_that_is_in_use_gets_a_number_on_each_level(
    copies: Copies, trial_repository: Path
) -> None:
    top = _copy()
    in_top = copies.open(RUN, top, new=True).working_copy
    middle = _copy(top.owner)
    copies.open(RUN, middle, new=True)
    branch = _work_below(copies, middle, "deep.txt")
    _git(in_top, "commit", "--quiet", "--allow-empty", "--message", "Other work")
    _git(in_top, "branch", branch)
    _git(trial_repository, "branch", f"{branch}-2")
    (left,) = copies.store_from_below(RUN, middle)
    assert left.branch == f"{branch}-2"
    copies.remove(middle)
    assert copies.not_merged(RUN, top) == [f"{branch}-2"]
    (left,) = copies.store_from_below(RUN, top)
    assert left.branch == f"{branch}-2-2"
    assert _git(trial_repository, "show", f"{left.branch}:deep.txt") == "words"


def test_a_branch_that_cannot_be_stored_keeps_the_copy_and_not_the_work(
    copies: Copies, trial_repository: Path, tmp_path: Path
) -> None:
    above = _copy()
    folder = copies.open(RUN, above, new=True).working_copy
    _git(folder, "switch", "--quiet", "--create", f"{folder_of(RUN)}/0a0a0a0a")
    (folder / "first.txt").write_text("words")
    _git(folder, "add", "first.txt")
    _git(folder, "commit", "--quiet", "--message", "Add a file")
    # The commit is there, and the list of its files is not.
    tree = _git(folder, "rev-parse", "HEAD^{tree}")
    _git(folder, "switch", "--quiet", "-")
    (folder / "own.txt").write_text("words")
    lost = folder / ".git" / "objects" / tree[:2] / tree[2:]
    lost.chmod(0o600)
    lost.unlink()
    stored = copies.store(RUN, above)
    assert stored is not None
    assert _git(trial_repository, "show", f"{stored.branch}:own.txt") == "words"
    with pytest.raises(CopyError, match="A branch from below could not be stored"):
        copies.store_from_below(RUN, above)
    assert (tmp_path / "copies" / f"{above.owner}.closing").is_dir()


def test_a_copy_that_an_agent_removed_holds_nothing_back(copies: Copies) -> None:
    place = given(Workplace, owner=uuid4(), origin=None, keeps_work=False)
    remove_folder(copies.open(RUN, place, new=True).working_copy)
    assert copies.store(RUN, place) is None
    assert copies.store_from_below(RUN, place) == ()
