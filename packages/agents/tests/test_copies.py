"""A working copy is a clone that has nothing to do with its origin any more."""

from __future__ import annotations

import subprocess
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from agent_xt_agents.copies.copies import Copies, CopyError, branch_of
from agent_xt_common.messaging.turns import WorkingCopy

RUN = uuid4()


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
    return Copies(trial_repository, folder)


def _copy(origin: UUID | None = None) -> WorkingCopy:
    return WorkingCopy(owner=uuid4(), origin=origin)


def test_a_copy_holds_what_is_committed_in_the_source(
    copies: Copies, trial_repository: Path
) -> None:
    (trial_repository / "README.md").write_text("not committed")
    (trial_repository / "new.txt").write_text("not committed")
    copy = _copy()
    folder = copies.open(RUN, copy, new=True)
    assert not (folder / "new.txt").exists()
    assert _git(folder, "status", "--short") == ""
    assert _git(folder, "rev-parse", "HEAD") == _git(
        trial_repository, "rev-parse", "HEAD"
    )
    assert _git(folder, "branch", "--show-current") == branch_of(RUN, copy.owner)
    # A commit of the agent names neither the person nor the machine.
    assert _git(folder, "config", "user.email").endswith("@example.org")


def test_nothing_in_a_copy_leads_back_to_its_origin(
    copies: Copies, trial_repository: Path
) -> None:
    folder = copies.open(RUN, _copy(), new=True)
    assert _git(folder, "remote") == ""
    name = trial_repository.parent.name
    files = [file for file in (folder / ".git").rglob("*") if file.is_file()]
    assert files
    for file in files:
        assert file.stat().st_nlink == 1, file
        assert name.encode() not in file.read_bytes(), file
    assert not (folder / ".git" / "hooks").exists()


def test_a_copy_is_made_from_the_copy_above(
    copies: Copies, trial_repository: Path
) -> None:
    above = _copy()
    folder = copies.open(RUN, above, new=True)
    (folder / "above.txt").write_text("words")
    _git(folder, "add", "above.txt")
    _git(folder, "commit", "--quiet", "--message", "Add a file")
    below = _copy(origin=above.owner)
    second = copies.open(RUN, below, new=True)
    assert (second / "above.txt").read_text() == "words"
    assert _git(second, "branch", "--show-current") == branch_of(RUN, below.owner)
    (second / "above.txt").write_text("other words")
    assert (folder / "above.txt").read_text() == "words"
    assert not (trial_repository / "above.txt").exists()


def test_a_copy_that_is_there_is_opened_as_it_is(copies: Copies) -> None:
    copy = _copy()
    folder = copies.open(RUN, copy, new=True)
    (folder / "new.txt").write_text("words")
    for new in (True, False):
        assert copies.open(RUN, copy, new=new) == folder
    assert (folder / "new.txt").read_text() == "words"


def test_two_workers_make_a_copy_at_the_same_time(
    copies: Copies, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    """The one that comes second takes the copy of the first."""
    copy = _copy()
    rename = Path.rename

    def after_another(self: Path, target: Path) -> Path:
        monkeypatch.setattr(Path, "rename", rename)
        copies.open(RUN, copy, new=True)
        (target / "new.txt").write_text("words")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", after_another)
    opened = copies.open(RUN, copy, new=True)
    assert (opened / "new.txt").read_text() == "words"
    assert list(folder.iterdir()) == [opened]


def test_a_copy_that_is_lost_is_not_made_again(copies: Copies) -> None:
    """The agent would go on as if its work were there."""
    with pytest.raises(CopyError, match="not on this machine"):
        copies.open(RUN, _copy(), new=False)
    with pytest.raises(CopyError, match="of the agent above is not on this machine"):
        copies.open(RUN, _copy(origin=uuid4()), new=True)


def test_a_folder_that_no_copy_can_be_made_from_is_refused(
    tmp_path: Path, folder: Path, trial_repository: Path
) -> None:
    plain, empty = tmp_path / "plain", tmp_path / "empty"
    plain.mkdir()
    empty.mkdir()
    _git(empty, "init", "--quiet")
    # A part of a repository is none itself.
    part = trial_repository / "part"
    part.mkdir()
    for source in (plain, empty, part):
        with pytest.raises(CopyError, match="has to be a Git repository") as refusal:
            Copies(source, folder).open(RUN, _copy(), new=True)
        assert str(tmp_path) not in str(refusal.value)
    assert list(folder.iterdir()) == []


def test_a_worker_without_a_folder_for_copies_makes_none(
    trial_repository: Path,
) -> None:
    with pytest.raises(CopyError, match="no folder for working copies"):
        Copies(trial_repository, None).open(RUN, _copy(), new=True)


def test_no_setting_and_no_secret_of_the_worker_reaches_git(
    copies: Copies, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = tmp_path / "settings"
    settings.write_text("[core]\n\tautocrlf = true\n[user]\n\tname = A person\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    # With this variable Git would work in another folder.
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    folder = copies.open(RUN, _copy(), new=True)
    monkeypatch.delenv("GIT_DIR")
    assert b"\r\n" not in (folder / "parking.py").read_bytes()
    assert _git(folder, "config", "--local", "user.name") == "An agent of agent-xt"
