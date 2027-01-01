"""Work of the agents below that the owner of a copy did not merge is not lost."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.event_data import CopyKeptData
from benethos_officina_common.messaging.turns import CloseCopy, Workplace
from benethos_officina_worker.copies import closing
from benethos_officina_worker.copies.branches import (
    branch_of,
    folder_of,
    give_branch,
)
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.git import GitError
from benethos_officina_worker.copies.notes import any_made_from
from benethos_officina_worker.turns.closing import close_copy
from benethos_officina_worker.turns.workplace import PlaceOfAgent, WorkplaceOfAgent
from given_copies import copies_of
from given_messages import given
from running_git import run_git

RUN = uuid4()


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
    run_git(folder, "merge", "--quiet", "--no-edit", first)
    assert copies.not_merged(RUN, above) == [second]
    # Work that is merged and not committed can still be lost.
    run_git(folder, "merge", "--quiet", "--no-ff", "--no-commit", second)
    assert copies.not_merged(RUN, above) == [second]
    run_git(folder, "commit", "--quiet", "--no-edit")
    assert copies.not_merged(RUN, above) == []


def test_only_the_names_that_the_worker_gives_are_looked_for(copies: Copies) -> None:
    copy = _copy()
    folder = copies.open(RUN, copy, new=True).working_copy
    begin = run_git(folder, "rev-parse", "HEAD")
    (folder / "own.txt").write_text("words")
    run_git(folder, "add", "own.txt")
    run_git(folder, "commit", "--quiet", "--message", "Add a file")
    of_run = folder_of(RUN)
    for name in (
        "notes",
        f"{of_run}/notes",
        f"{of_run}/0a0a0a0a/notes",
        f"{of_run}/0b0b0b0b-later",
        f"{folder_of(uuid4())}/0a0a0a0a",
    ):
        run_git(folder, "branch", name)
    # Its own branch has a commit that the last one lacks, and all the others too.
    run_git(folder, "switch", "--quiet", "--create", "work", begin)
    assert run_git(folder, "branch", "--list", branch_of(RUN, copy.owner)) != ""
    assert copies.not_merged(RUN, copy) == []
    # A name that stands for other work already gets a number at its end.
    for name in (f"{of_run}/0c0c0c0c", f"{of_run}/0c0c0c0c-2"):
        run_git(folder, "branch", name, branch_of(RUN, copy.owner))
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
        around = await PlaceOfAgent(copies, RUN, no_tree, workplace=one).open()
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
    run_git(folder, "merge", "--quiet", "--no-edit", first)
    stored = copies.store(RUN, above)
    assert stored is not None
    # A worker can be lost before it reports what it did, so it comes twice.
    for _ in range(2):
        (left,) = copies.store_from_below(RUN, above)
        assert (left.branch, left.origin) == (second, None)
    copies.remove(above)
    assert copies.store_from_below(RUN, above) == ()
    names = run_git(trial_repository, "branch", "--list", "--format=%(refname:short)")
    assert {stored.branch, second} <= set(names.splitlines())
    assert first not in names
    assert run_git(trial_repository, "rev-parse", second) == left.commit
    assert run_git(trial_repository, "show", f"{second}:second.txt") == "words"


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
    assert run_git(trial_repository, "show", f"{branch}:deep.txt") == "words"


def test_a_name_that_is_in_use_gets_a_number_on_each_level(
    copies: Copies, trial_repository: Path
) -> None:
    top = _copy()
    in_top = copies.open(RUN, top, new=True).working_copy
    middle = _copy(top.owner)
    copies.open(RUN, middle, new=True)
    branch = _work_below(copies, middle, "deep.txt")
    run_git(in_top, "commit", "--quiet", "--allow-empty", "--message", "Other work")
    run_git(in_top, "branch", branch)
    run_git(trial_repository, "branch", f"{branch}-2")
    (left,) = copies.store_from_below(RUN, middle)
    assert left.branch == f"{branch}-2"
    copies.remove(middle)
    assert copies.not_merged(RUN, top) == [f"{branch}-2"]
    (left,) = copies.store_from_below(RUN, top)
    assert left.branch == f"{branch}-2-2"
    assert run_git(trial_repository, "show", f"{left.branch}:deep.txt") == "words"


def test_a_branch_that_cannot_be_stored_keeps_the_copy_and_not_the_work(
    copies: Copies, trial_repository: Path, tmp_path: Path
) -> None:
    above = _copy()
    folder = copies.open(RUN, above, new=True).working_copy
    run_git(folder, "switch", "--quiet", "--create", f"{folder_of(RUN)}/0a0a0a0a")
    (folder / "first.txt").write_text("words")
    run_git(folder, "add", "first.txt")
    run_git(folder, "commit", "--quiet", "--message", "Add a file")
    # The commit is there, and the list of its files is not.
    tree = run_git(folder, "rev-parse", "HEAD^{tree}")
    run_git(folder, "switch", "--quiet", "-")
    (folder / "own.txt").write_text("words")
    lost = folder / ".git" / "objects" / tree[:2] / tree[2:]
    lost.chmod(0o600)
    lost.unlink()
    stored = copies.store(RUN, above)
    assert stored is not None
    assert run_git(trial_repository, "show", f"{stored.branch}:own.txt") == "words"
    with pytest.raises(CopyError, match="A branch from below could not be stored"):
        copies.store_from_below(RUN, above)
    assert (tmp_path / "copies" / f"{above.owner}.closing").is_dir()


def _many_below(copies: Copies, above: Workplace, number: int) -> set[str]:
    """Let agents below leave so many branches in a copy and return their names."""
    folder = copies.open(RUN, above, new=True).working_copy
    first = _work_below(copies, above, "first.txt")
    names = {first, *(f"{folder_of(RUN)}/{one:08x}" for one in range(number - 1))}
    for name in names - {first}:
        run_git(folder, "branch", name, first)
    return names


def _branches(repository: Path) -> set[str]:
    listed = run_git(repository, "branch", "--list", "--format=%(refname:short)")
    return {one for one in listed.splitlines() if one.startswith(folder_of(RUN))}


def test_every_branch_goes_along_however_many_there_are(
    copies: Copies, trial_repository: Path, tmp_path: Path
) -> None:
    above = _copy()
    names = _many_below(copies, above, 102)
    # Most of them are there from an attempt before, which saves the test some time.
    folder = tmp_path / "copies" / str(above.owner) / "working-copy"
    before = sorted(names)[:-3]
    run_git(
        trial_repository,
        *("fetch", "--quiet", str(folder)),
        *(f"refs/heads/{name}:refs/heads/{name}" for name in before),
    )
    assert copies.store(RUN, above) is None
    left = copies.store_from_below(RUN, above)
    assert {one.branch for one in left} == names
    assert _branches(trial_repository) == names


def test_a_copy_with_more_branches_than_a_message_can_name_stays(
    copies: Copies,
    trial_repository: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
) -> None:
    monkeypatch.setattr(closing, "MAX_BRANCHES_LEFT", 2)
    above = _copy()
    names = _many_below(copies, above, 3)
    task = CloseCopy(id=uuid4(), run_id=RUN, source=None, workplace=above)
    with pytest.raises(CopyError, match="3 branches from below are too many"):
        asyncio.run(close_copy(copies, task, 1))
    closed = asyncio.run(close_copy(copies, task, 3))
    assert closed.left == ()
    assert closed.kept == CopyKeptData(folder=f"{above.owner}.closing")
    assert "3 branches from below are too many." in caplog.text
    # None was taken along, and all of them are still in the copy.
    assert _branches(trial_repository) == set()
    kept = tmp_path / "copies" / closed.kept.folder / "working-copy"
    assert _branches(kept) >= names


def test_an_attempt_names_what_one_before_it_took_along(
    copies: Copies,
    trial_repository: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    def fails(_: Path) -> None:
        monkeypatch.undo()
        raise CopyError("A container could not be removed.")

    above = _copy()
    names = _many_below(copies, above, 2)
    task = CloseCopy(id=uuid4(), run_id=RUN, source=None, workplace=above)
    monkeypatch.setattr(closing, "remove_folder", fails)
    with pytest.raises(CopyError):
        asyncio.run(close_copy(copies, task, 1))
    assert _branches(trial_repository) == names
    # The copy is gone after the second one, and a worker can be lost before it reports.
    for attempt in (2, 3):
        closed = asyncio.run(close_copy(copies, task, attempt))
        assert {one.branch for one in closed.left} == names
        assert closed.kept is None
    # It holds back no copy that it came from, and nothing is left once it is let go.
    assert not any_made_from(above.owner, tmp_path / "copies")
    copies.let_go(above)
    assert list((tmp_path / "copies").iterdir()) == []


def test_the_last_attempt_names_what_went_along_before_one_failed(
    copies: Copies, trial_repository: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def fails_later(*arguments: Any) -> str:
        if _branches(trial_repository):
            raise GitError("fetch")
        return give_branch(*arguments)

    above = _copy()
    names = _many_below(copies, above, 2)
    task = CloseCopy(id=uuid4(), run_id=RUN, source=None, workplace=above)
    monkeypatch.setattr(closing, "give_branch", fails_later)
    closed = asyncio.run(close_copy(copies, task, 3))
    assert closed.kept == CopyKeptData(folder=f"{above.owner}.closing")
    (left,) = closed.left
    assert {left.branch} == _branches(trial_repository) < names


def test_a_copy_that_an_agent_removed_holds_nothing_back(copies: Copies) -> None:
    place = given(Workplace, owner=uuid4(), origin=None, keeps_work=False)
    remove_folder(copies.open(RUN, place, new=True).working_copy)
    assert copies.store(RUN, place) is None
    assert copies.store_from_below(RUN, place) == ()
