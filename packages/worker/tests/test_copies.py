"""A working copy is a clone that has nothing to do with its origin any more."""

from __future__ import annotations

import asyncio
import subprocess
from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies import copies as making
from benethos_officina_worker.copies.branches import branch_of
from benethos_officina_worker.copies.closing import PUT_AWAY
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.folders import remove_folder
from benethos_officina_worker.copies.notes import forget
from benethos_officina_worker.copies.places import Places, container_of
from benethos_officina_worker.shared.containers import Box, Containers, Ended
from benethos_officina_worker.shared.parts import PartGoneError
from benethos_officina_worker.tools.changes import write_text
from benethos_officina_worker.tools.files import FileRefusedError
from given_copies import copies_of
from given_messages import given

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
    return copies_of(trial_repository, folder)


def _copy(origin: UUID | None = None) -> Workplace:
    return given(Workplace, owner=uuid4(), origin=origin)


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


def _with_history(repository: Path, entry: bytes) -> str:
    """Put a commit whose tree holds this entry before a sound one, on ``main``."""

    def git(*arguments: str, given: bytes = b"") -> str:
        command = ["git", "-C", str(repository), "-c", "user.name=Trial"]
        command += ["-c", "user.email=trial@example.org", *arguments]
        done = subprocess.run(command, input=given, capture_output=True, check=True)
        return done.stdout.decode().strip()

    sound = git("rev-parse", "HEAD^{tree}")
    tree = entry + b"\0" + bytes.fromhex(sound)
    odd = git("hash-object", "-t", "tree", "-w", "--literally", "--stdin", given=tree)
    old = git("commit-tree", odd, "-m", "Old", "-p", "HEAD")
    new = git("commit-tree", sound, "-m", "New", "-p", old)
    git("update-ref", "refs/heads/main", new)
    return new


def test_a_small_fault_in_an_old_history_keeps_no_copy_from_the_agents_below(
    copies: Copies, trial_repository: Path
) -> None:
    new = _with_history(trial_repository, b"040000 dir")
    above = _copy()
    copies.open(RUN, above, new=True)
    below = _copy(origin=above.owner)
    folder = copies.open(RUN, below, new=True).working_copy
    assert _git(folder, "rev-parse", "HEAD") == new
    (folder / "new.txt").write_text("words")
    assert copies.store(RUN, below) is not None


def test_a_history_that_leads_to_the_folder_of_git_gives_no_copy(
    copies: Copies, trial_repository: Path
) -> None:
    _with_history(trial_repository, b"40000 .git")
    above = _copy()
    copies.open(RUN, above, new=True)
    with pytest.raises(CopyError, match="refused a part of the history"):
        copies.open(RUN, _copy(origin=above.owner), new=True)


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


def test_a_copy_that_was_made_after_it_was_closed_is_removed_by_the_next_task(
    copies: Copies,
    trial_repository: Path,
    folder: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """A stop closes a workplace while another worker still makes it."""
    copy, other = _copy(), copies_of(trial_repository, folder)
    clone = making.Copies._clone

    def slow(self: Copies, *arguments: Any) -> str:
        begin = clone(self, *arguments)
        assert other.store(RUN, copy) is None
        other.remove(copy)
        return begin

    monkeypatch.setattr(making.Copies, "_clone", slow)
    copies.open(RUN, copy, new=True)
    assert list(folder.iterdir())
    assert other.store(RUN, copy) is None
    other.remove(copy)
    assert list(folder.iterdir()) == []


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


class Noted(Containers):
    """Notes what it is asked and runs nothing."""

    def __init__(self) -> None:
        super().__init__("no-image")
        self.ran: list[str] = []
        self.removed: list[str] = []

    async def command(self, box: Box, command: str, within: float) -> Ended:
        return Ended(0, "")

    def run(self, box: Box, *arguments: str, **_: Any) -> str:
        self.ran.append(arguments[0])
        return ""

    def remove(self, name: str) -> None:
        self.removed.append(name)


def _leaves_a_program(folder: Path, mark: Path) -> None:
    """Do what a command can do: Git runs a program when it looks at a file."""
    program = f"touch '{mark.as_posix()}'; cat"
    _git(folder, "config", "filter.f.clean", program)
    (folder / ".gitattributes").write_text("*.txt filter=f\n")
    (folder / "new.txt").write_text("words")


def test_git_never_runs_here_where_a_faster_worker_ran_commands(
    trial_repository: Path,
    folder: Path,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    copy, mark, containers = _copy(), tmp_path / "ran-here", Noted()
    faster = copies_of(trial_repository, folder, containers)
    slower = copies_of(trial_repository, folder, containers)
    clone = making.clone

    def overtaken(*arguments: Any) -> str:
        start = clone(*arguments)
        monkeypatch.setattr(making, "clone", clone)
        opened = faster.open(RUN, copy, new=True).working_copy
        asyncio.run(faster.command(copy, "true", network=False, within=1))
        _leaves_a_program(opened, mark)
        return start

    monkeypatch.setattr(making, "clone", overtaken)
    slower.open(RUN, copy, new=True)
    # A worker without a sandbox reads the same note and leaves the copy alone.
    with pytest.raises(CopyError, match="cannot start a sandbox"):
        Places(folder, None).at_work(copy.owner)
    # The one that notes what it is asked gives no work back.
    with pytest.raises(CopyError):
        slower.store(RUN, copy)
    assert containers.removed == [container_of(copy.owner)]
    assert set(containers.ran) == {"rm", "git"}
    assert not mark.exists()


def test_git_never_runs_here_when_the_worker_has_a_sandbox(
    trial_repository: Path, folder: Path, tmp_path: Path
) -> None:
    """It does not matter what is written down of the workplace."""
    copy, mark, containers = _copy(), tmp_path / "ran-here", Noted()
    copies = copies_of(trial_repository, folder, containers)
    _leaves_a_program(copies.open(RUN, copy, new=True).working_copy, mark)
    with pytest.raises(CopyError):
        copies.store(RUN, copy)
    assert set(containers.ran) == {"rm", "git"}
    copies.let_go(copy)
    copies.remove(copy)
    assert containers.removed == [container_of(copy.owner)] * 2
    assert not mark.exists()


async def test_no_command_starts_when_the_disk_is_nearly_full(
    trial_repository: Path, folder: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    copies, copy = copies_of(trial_repository, folder, Noted()), _copy()
    opened = copies.open(RUN, copy, new=True)
    asked, free = [], 2_000_000_000

    def usage(path: Path) -> SimpleNamespace:
        asked.append(path)
        return SimpleNamespace(free=free)

    monkeypatch.setattr(making.shutil, "disk_usage", usage)
    assert (await copies.command(copy, "true", network=False, within=1)).code == 0
    free -= 1
    with pytest.raises(CopyError, match="disk of the worker is nearly full"):
        await copies.command(copy, "true", network=False, within=1)
    assert asked == [opened.folder] * 2


@pytest.mark.parametrize("taken", [False, True])
def test_git_finds_no_repository_in_a_workplace_that_is_given_up(
    trial_repository: Path, folder: Path, tmp_path: Path, *, taken: bool
) -> None:
    """A person who wants the work goes there and calls Git."""
    copy, mark = _copy(), tmp_path / "ran-here"
    copies = copies_of(trial_repository, folder, Noted())
    opened = copies.open(RUN, copy, new=True)
    _leaves_a_program(opened.working_copy, mark)
    _git(opened.folder, "init", "--quiet")
    if taken:
        (opened.working_copy / PUT_AWAY).mkdir()
        (opened.working_copy / PUT_AWAY / "words.txt").write_text("words")
    with pytest.raises(CopyError):
        copies.store(RUN, copy)
    kept = copies.give_up(copy)
    assert kept is not None
    for place in (kept, kept / "working-copy"):
        with pytest.raises(subprocess.CalledProcessError):
            _git(place, "add", "--all")
        assert not (place / ".git").exists()
    assert not mark.exists()
    # Nothing is lost.
    assert (kept / "working-copy" / "new.txt").read_text() == "words"
    names = [one.name for one in (kept / "working-copy").glob(f"{PUT_AWAY}*")]
    assert len(names) == 1 + taken
    assert any((kept / "working-copy" / name / "HEAD").is_file() for name in names)


def test_a_workplace_without_a_note_is_closed(copies: Copies, folder: Path) -> None:
    copy, places = _copy(), Places(folder, None)
    opened = copies.open(RUN, copy, new=True)
    places.at_work(copy.owner)
    forget(opened.folder)
    with pytest.raises(CopyError, match="is closed"):
        places.at_work(copy.owner)
    with pytest.raises(PartGoneError):
        places.at_work(uuid4())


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
        with pytest.raises(CopyError, match="is no Git repository") as refusal:
            copies_of(source, folder).open(RUN, _copy(), new=True)
        assert str(tmp_path) not in str(refusal.value)
    assert list(folder.iterdir()) == []


def test_a_worker_without_a_folder_for_copies_makes_none(
    trial_repository: Path,
) -> None:
    with pytest.raises(CopyError, match="no folder for workplaces"):
        copies_of(trial_repository).open(RUN, _copy(), new=True)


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


@pytest.mark.parametrize("lock", ["index.lock", "HEAD.lock"])
def test_the_work_is_stored_when_a_killed_git_left_a_lock(
    lock: str, copies: Copies, trial_repository: Path
) -> None:
    copy = _copy()
    folder = copies.open(RUN, copy, new=True).working_copy
    (folder / "new.txt").write_text("words")
    (folder / "uv.lock").write_text("a file of the project")
    (folder / ".git" / lock).touch()
    work = copies.store(RUN, copy)
    assert work is not None
    names = _git(trial_repository, "ls-tree", "--name-only", work.branch)
    assert {"new.txt", "uv.lock"} <= set(names.splitlines())


def test_the_work_is_stored_when_the_copy_asks_for_a_signature(copies: Copies) -> None:
    copy = _copy()
    folder = copies.open(RUN, copy, new=True).working_copy
    (folder / "new.txt").write_text("words")
    _git(folder, "config", "commit.gpgsign", "true")
    _git(folder, "config", "gpg.program", "false")
    assert copies.store(RUN, copy) is not None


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
    with pytest.raises(CopyError, match="is no Git repository"):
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
        patch.setattr("benethos_officina_worker.copies.closing.remove_folder", lost)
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
        copies = copies_of(source, folder)
        for origin in (None, uuid4()):
            assert copies.store(RUN, _copy(origin)) is None
            copies.remove(_copy(origin))
