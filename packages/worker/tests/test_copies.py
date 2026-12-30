"""A working copy is a clone that has nothing to do with its origin any more."""

from __future__ import annotations

import subprocess
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.branches import branch_of
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.tools.changes import write_text
from benethos_officina_worker.tools.files import FileRefusedError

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
    return Copies(Repositories(trial_repository), folder)


def _copy(origin: UUID | None = None) -> Workplace:
    return Workplace(owner=uuid4(), origin=origin)


def test_a_copy_holds_what_is_committed_in_the_source(
    copies: Copies, trial_repository: Path
) -> None:
    (trial_repository / "README.md").write_text("not committed")
    (trial_repository / "new.txt").write_text("not committed")
    copy = _copy()
    folder = copies.open(RUN, copy, new=True).working_copy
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
    folder = copies.open(RUN, _copy(), new=True).working_copy
    assert _git(folder, "remote") == ""
    name = trial_repository.parent.name
    files = [file for file in (folder / ".git").rglob("*") if file.is_file()]
    assert files
    for file in files:
        assert file.stat().st_nlink == 1, file
        assert name.encode() not in file.read_bytes(), file
    # No hook comes from the settings of the machine.
    hooks = (folder / ".git" / "hooks").iterdir()
    assert [hook.name for hook in hooks] == ["pre-commit"]


def test_a_copy_is_made_from_the_copy_above(
    copies: Copies, trial_repository: Path
) -> None:
    above = _copy()
    folder = copies.open(RUN, above, new=True).working_copy
    (folder / "above.txt").write_text("words")
    _git(folder, "add", "above.txt")
    _git(folder, "commit", "--quiet", "--message", "Add a file")
    below = _copy(origin=above.owner)
    second = copies.open(RUN, below, new=True).working_copy
    assert (second / "above.txt").read_text() == "words"
    assert _git(second, "branch", "--show-current") == branch_of(RUN, below.owner)
    (second / "above.txt").write_text("other words")
    assert (folder / "above.txt").read_text() == "words"
    assert not (trial_repository / "above.txt").exists()


def test_a_copy_begins_with_the_work_of_another_agent(
    copies: Copies, trial_repository: Path
) -> None:
    first = _copy()
    (copies.open(RUN, first, new=True).working_copy / "first.txt").write_text("words")
    work = copies.store(RUN, first)
    assert work is not None
    second = first.model_copy(update={"owner": uuid4(), "start": work.commit})
    folder = copies.open(RUN, second, new=True).working_copy
    assert (folder / "first.txt").read_text() == "words"
    # Without a change of its own it leaves no branch.
    assert copies.store(RUN, second) is None
    gone = second.model_copy(update={"owner": uuid4(), "start": "0a" * 20})
    with pytest.raises(CopyError, match="the work begins is in no branch"):
        copies.open(RUN, gone, new=True)


def test_a_copy_that_is_there_is_opened_as_it_is(copies: Copies) -> None:
    copy = _copy()
    folder = copies.open(RUN, copy, new=True).working_copy
    (folder / "new.txt").write_text("words")
    for new in (True, False):
        assert copies.open(RUN, copy, new=new).working_copy == folder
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
        (target / "working-copy" / "new.txt").write_text("words")
        return rename(self, target)

    monkeypatch.setattr(Path, "rename", after_another)
    opened = copies.open(RUN, copy, new=True).working_copy
    assert (opened / "new.txt").read_text() == "words"
    assert [entry for entry in folder.iterdir() if entry.is_dir()] == [opened.parent]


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
            Copies(Repositories(source), folder).open(RUN, _copy(), new=True)
        assert str(tmp_path) not in str(refusal.value)
    assert list(folder.iterdir()) == []


def test_a_worker_without_a_folder_for_copies_makes_none(
    trial_repository: Path,
) -> None:
    with pytest.raises(CopyError, match="no folder for workplaces"):
        Copies(Repositories(trial_repository), None).open(RUN, _copy(), new=True)


def test_no_setting_and_no_secret_of_the_worker_reaches_git(
    copies: Copies, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    settings = tmp_path / "settings"
    settings.write_text("[core]\n\tautocrlf = true\n[user]\n\tname = A person\n")
    monkeypatch.setenv("GIT_CONFIG_GLOBAL", str(settings))
    # With this variable Git would work in another folder.
    monkeypatch.setenv("GIT_DIR", str(tmp_path / "elsewhere"))
    folder = copies.open(RUN, _copy(), new=True).working_copy
    monkeypatch.delenv("GIT_DIR")
    assert b"\r\n" not in (folder / "parking.py").read_bytes()
    assert _git(folder, "config", "--local", "user.name") == "An agent of Officina"


def test_the_work_comes_back_as_a_branch(
    copies: Copies, trial_repository: Path, folder: Path
) -> None:
    before = _git(trial_repository, "rev-parse", "HEAD")
    copy = _copy()
    opened = copies.open(RUN, copy, new=True).working_copy
    (opened / "first.txt").write_text("one")
    _git(opened, "add", "first.txt")
    _git(opened, "commit", "--quiet", "--message", "Add the first file")
    # The rest was never committed.
    (opened / "second.txt").write_text("two")
    (opened / "README.md").unlink()

    stored = copies.store(RUN, copy)
    assert stored is not None
    assert (stored.branch, stored.origin) == (branch_of(RUN, copy.owner), None)
    log = _git(trial_repository, "log", "--format=%s", f"{before}..{stored.branch}")
    assert log.splitlines() == [
        "Keep what the agent did not commit",
        "Add the first file",
    ]
    names = _git(trial_repository, "diff", "--name-status", before, stored.commit)
    assert names.split() == ["D", "README.md", "A", "first.txt", "A", "second.txt"]
    # The person works on as before.
    assert _git(trial_repository, "rev-parse", "HEAD") == before
    assert _git(trial_repository, "status", "--short") == ""

    copies.remove(copy)
    assert list(folder.iterdir()) == []


def test_to_store_and_to_remove_a_copy_twice_does_no_harm(copies: Copies) -> None:
    copy = _copy()
    (copies.open(RUN, copy, new=True).working_copy / "new.txt").write_text("words")
    first = copies.store(RUN, copy)
    # The worker was lost before it could report the branch, or after.
    assert copies.store(RUN, copy) == first
    copies.remove(copy)
    assert copies.store(RUN, copy) == first
    copies.remove(copy)


def test_an_agent_that_changed_nothing_leaves_no_branch(
    copies: Copies, trial_repository: Path, folder: Path
) -> None:
    copy = _copy()
    opened = copies.open(RUN, copy, new=True).working_copy
    (opened / "README.md").write_bytes((opened / "README.md").read_bytes())
    assert copies.store(RUN, copy) is None
    copies.remove(copy)
    assert copies.store(RUN, copy) is None
    assert _git(trial_repository, "branch", "--list", "officina/*") == ""
    assert list(folder.iterdir()) == []


def test_a_name_that_is_taken_is_left_alone(
    copies: Copies, trial_repository: Path
) -> None:
    copy = _copy()
    (copies.open(RUN, copy, new=True).working_copy / "new.txt").write_text("words")
    name = branch_of(RUN, copy.owner)
    _git(trial_repository, "branch", name)
    _git(trial_repository, "branch", f"{name}-2")
    taken = _git(trial_repository, "rev-parse", name)
    stored = copies.store(RUN, copy)
    assert stored is not None
    assert stored.branch == f"{name}-3"
    assert copies.store(RUN, copy) == stored
    assert _git(trial_repository, "rev-parse", name) == taken


def test_the_work_below_goes_into_the_copy_above(
    copies: Copies, trial_repository: Path
) -> None:
    above = _copy()
    opened = copies.open(RUN, above, new=True).working_copy
    below = _copy(origin=above.owner)
    (copies.open(RUN, below, new=True).working_copy / "new.txt").write_text("words")
    # The other way round the work below would have nowhere to go.
    with pytest.raises(CopyError, match="made from this one is still there"):
        copies.store(RUN, above)
    stored = copies.store(RUN, below)
    assert stored is not None
    assert stored.origin == above.owner
    assert _git(opened, "show", f"{stored.branch}:new.txt") == "words"
    assert _git(trial_repository, "branch", "--list", "officina/*") == ""
    copies.remove(below)
    assert copies.store(RUN, above) is None


def test_work_that_cannot_be_stored_stays(
    copies: Copies, trial_repository: Path, folder: Path
) -> None:
    copy = _copy()
    (copies.open(RUN, copy, new=True).working_copy / "new.txt").write_text("words")
    remove_folder(trial_repository / ".git")
    with pytest.raises(CopyError, match="could not be stored"):
        copies.store(RUN, copy)
    (kept,) = (entry for entry in folder.iterdir() if entry.is_dir())
    assert (kept / "working-copy" / "new.txt").read_text() == "words"


def test_a_copy_that_is_stored_is_not_opened_again(copies: Copies) -> None:
    copy = _copy()
    opened = copies.open(RUN, copy, new=True).working_copy
    copies.store(RUN, copy)
    with pytest.raises(CopyError, match="not on this machine"):
        copies.open(RUN, copy, new=False)
    # A tool that still runs does not make the folder again.
    with pytest.raises(FileRefusedError, match="is closed"):
        write_text(opened, "late.txt", "words")
    assert not opened.exists()


def test_a_worker_that_is_lost_while_it_removes_a_copy_leaves_no_trace(
    copies: Copies, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copy = _copy()
    (copies.open(RUN, copy, new=True).working_copy / "new.txt").write_text("words")
    stored = copies.store(RUN, copy)

    def lost(path: Path) -> None:
        (path / "working-copy" / "new.txt").unlink()
        raise KeyboardInterrupt

    with monkeypatch.context() as patch:
        patch.setattr("benethos_officina_worker.copies.copies.remove_folder", lost)
        with pytest.raises(KeyboardInterrupt):
            copies.remove(copy)
    # What is left of the copy is not taken for the work of the agent.
    assert copies.store(RUN, copy) == stored
    copies.remove(copy)
    assert list(folder.iterdir()) == []


def test_a_copy_that_is_let_go_holds_back_no_other_one(
    copies: Copies, trial_repository: Path, folder: Path
) -> None:
    above = _copy()
    copies.open(RUN, above, new=True)
    below = _copy(origin=above.owner)
    (copies.open(RUN, below, new=True).working_copy / "new.txt").write_text("words")
    copies.let_go(below)
    assert copies.store(RUN, above) is None
    copies.remove(above)
    (kept,) = folder.iterdir()
    assert (kept / "working-copy" / "new.txt").read_text() == "words"


def test_a_copy_that_was_never_made_is_closed_without_a_word(
    trial_repository: Path, folder: Path
) -> None:
    for source in (trial_repository, folder / "gone"):
        copies = Copies(Repositories(source), folder)
        for origin in (None, uuid4()):
            assert copies.store(RUN, _copy(origin)) is None
            copies.remove(_copy(origin))
