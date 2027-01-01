"""The work is stored and then the workplace cannot be removed."""

from __future__ import annotations

import asyncio
from pathlib import Path
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.turns import (
    CloseCopy,
    CopyClosed,
    Source,
    Workplace,
)
from benethos_officina_worker.copies import closing
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.turns.closing import close_copy
from given_messages import given
from running_git import run_git

LIMIT = 2_000


def _close(repository: Path, folder: Path, keeps_work: bool) -> CopyClosed:
    """Close a copy with a small and a large file, as often as a worker tries it."""
    source = given(
        Source,
        repository=repository.name,
        branch=None,
        commit=None,
        thread_branch=None,
        remote=None,
        largest_file=LIMIT,
    )
    copies = Copies(Repositories(repository.parent), folder, source=source)
    copy = given(Workplace, owner=uuid4(), origin=None, keeps_work=keeps_work)
    task = CloseCopy(id=uuid4(), run_id=uuid4(), source=None, workplace=copy)
    opened = copies.open(task.run_id, copy, new=True).working_copy
    (opened / "small.txt").write_text("words")
    (opened / "large.txt").write_text("a" * (LIMIT + 1))
    for attempt in (1, 2):
        try:
            return asyncio.run(close_copy(copies, task, attempt))
        except CopyError:
            continue
    return asyncio.run(close_copy(copies, task, 3))


@pytest.mark.parametrize(
    ("keeps_work", "stored"), [(True, ["small.txt"]), (False, None)]
)
def test_what_is_left_holds_no_more_than_a_good_removal_keeps(
    trial_repository: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
    caplog: pytest.LogCaptureFixture,
    *,
    keeps_work: bool,
    stored: list[str] | None,
) -> None:
    def fails(_: Path) -> None:
        raise CopyError("A container could not be removed.")

    def kept(closed: CopyClosed) -> list[str] | None:
        """Return the files of the branch. Nobody is sent to a folder."""
        assert closed.kept is None
        if closed.branch is None:
            return None
        commit = closed.branch.commit
        names = run_git(trial_repository, "show", "--format=", "--name-only", commit)
        return names.splitlines()

    folder = tmp_path / "copies"
    folder.mkdir()
    # The README gives the large file up: it is removed with the workplace.
    assert kept(_close(trial_repository, folder, keeps_work)) == stored
    assert list(folder.iterdir()) == []
    monkeypatch.setattr(closing, "remove_folder", fails)
    assert kept(_close(trial_repository, folder, keeps_work)) == stored
    (left,) = folder.iterdir()
    assert left.suffix == ".removed"
    assert f"The folder {left} is left over." in caplog.text
    assert "was not closed. A container could not be removed." in caplog.text
