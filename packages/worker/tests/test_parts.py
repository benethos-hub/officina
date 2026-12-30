"""The parts of a workplace, and what becomes of each of them."""

from __future__ import annotations

import json
import subprocess
import sys
from pathlib import Path
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.origin import SETTINGS
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.shared.parts import CACHE, PartGoneError, Parts, is_of_git

RUN = uuid4()
NAMES = {"working-copy", "temp", "skills"}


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


def _part(parts: Parts, name: str) -> Path:
    part = getattr(parts, name.replace("-", "_"))
    assert isinstance(part, Path)
    return part


def test_a_workplace_has_three_parts(copies: Copies, folder: Path) -> None:
    copy = _copy()
    parts = copies.open(RUN, copy, new=True)
    assert parts.folder == folder / str(copy.owner)
    assert {one.name for one in parts.folder.iterdir()} == NAMES | {CACHE}
    assert (parts.working_copy / ".git").is_dir()
    assert list(parts.temp.iterdir()) == list(parts.skills.iterdir()) == []


def test_nothing_beside_the_copy_reaches_a_branch(
    copies: Copies, trial_repository: Path, folder: Path
) -> None:
    copy = _copy()
    parts = copies.open(RUN, copy, new=True)
    (parts.temp / "notes.txt").write_text("words")
    (parts.skills / "skill.txt").write_text("words")
    assert copies.store(RUN, copy) is None
    copies.remove(copy)
    assert _git(trial_repository, "branch", "--list", "officina/*") == ""
    # Beside a change in the copy they stay out as well.
    copy = _copy()
    parts = copies.open(RUN, copy, new=True)
    for part in (parts.temp, parts.skills, parts.working_copy):
        (part / f"{part.name}.txt").write_text("words")
    stored = copies.store(RUN, copy)
    assert stored is not None
    changed = _git(trial_repository, "diff", "--name-only", f"HEAD..{stored.branch}")
    assert changed == "working-copy.txt"
    copies.remove(copy)
    assert list(folder.iterdir()) == []


def test_a_workplace_without_a_copy_leaves_nothing(
    trial_repository: Path, folder: Path
) -> None:
    # Whatever the worker was started on is not looked at.
    for source in (trial_repository, folder / "gone"):
        copies = Copies(Repositories(source), folder)
        workplace = Workplace(owner=uuid4(), has_copy=False, origin=None)
        parts = copies.open(RUN, workplace, new=True)
        names = {one.name for one in parts.folder.iterdir()}
        assert names == NAMES - {"working-copy"} | {CACHE}
        assert parts.of(None) == parts.temp
        with pytest.raises(PartGoneError, match="has no working copy"):
            parts.of("working-copy")
        (parts.temp / "notes.txt").write_text("words")
        again = copies.open(RUN, workplace, new=False)
        assert (again.of("temp") / "notes.txt").exists()
        for _ in range(2):
            assert copies.store(RUN, workplace) is None
            copies.remove(workplace)
        assert list(folder.iterdir()) == []
    assert _git(trial_repository, "branch", "--list", "officina/*") == ""


def test_an_agent_below_with_a_copy_of_its_own_gets_empty_parts(copies: Copies) -> None:
    above = _copy()
    (copies.open(RUN, above, new=True).temp / "notes.txt").write_text("words")
    # One that works in the copy of the agent above gets the same workplace.
    assert (copies.open(RUN, above, new=False).temp / "notes.txt").exists()
    below = copies.open(RUN, _copy(origin=above.owner), new=True)
    assert list(below.temp.iterdir()) == []


@pytest.mark.parametrize("name", sorted(NAMES))
def test_a_part_that_is_a_link_is_refused(
    copies: Copies, tmp_path: Path, name: str
) -> None:
    parts = copies.open(RUN, _copy(), new=True)
    outside = tmp_path / "outside"
    outside.mkdir()
    (parts.folder / name).rename(tmp_path / "before")
    try:
        (parts.folder / name).symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this machine makes no links")
    with pytest.raises(PartGoneError, match=name):
        _part(parts, name)


def test_an_empty_part_comes_back_and_the_copy_does_not(copies: Copies) -> None:
    parts = copies.open(RUN, _copy(), new=True)
    for name in ("temp", "skills"):
        (parts.folder / name).rmdir()
        assert _part(parts, name).is_dir()
    # What programs keep has no part of its own. It is there before each command.
    (parts.folder / CACHE).rmdir()
    parts.make()
    assert (parts.folder / CACHE).is_dir()
    parts.working_copy.rename(parts.folder / "away")
    with pytest.raises(PartGoneError, match="working-copy"):
        _ = parts.working_copy
    # Nothing is made again in a workplace that is closed.
    parts.folder.rename(parts.folder.with_suffix(".closing"))
    with pytest.raises(PartGoneError, match="temp"):
        _ = parts.temp
    assert not parts.folder.exists()


def test_the_copy_of_an_older_worker_is_left_as_it_is(
    copies: Copies, folder: Path
) -> None:
    copy = _copy()
    old = folder / str(copy.owner)
    old.mkdir()
    (old / "new.txt").write_text("words")
    note = {"origin": None, "start": "0a" * 20, "container": False}
    old.with_suffix(".json").write_text(json.dumps(note))
    with pytest.raises(CopyError, match="an older worker"):
        copies.open(RUN, copy, new=False)
    with pytest.raises(CopyError, match="could not be stored"):
        copies.store(RUN, copy)
    kept = copies.give_up(copy)
    assert kept == old.with_suffix(".closing")
    assert (kept / "new.txt").read_text() == "words"


@pytest.mark.parametrize("linked", [False, True])
def test_a_copy_that_is_given_up_loses_the_credential_and_nothing_outside(
    copies: Copies, tmp_path: Path, *, linked: bool
) -> None:
    copy = _copy()
    git = copies.open(RUN, copy, new=True).working_copy / ".git"
    outside = tmp_path / "outside"
    outside.mkdir()
    for folder in (git, outside):
        (folder / SETTINGS).write_text("made up")
    if linked:
        git.rename(git.with_name("moved"))
        try:
            git.symlink_to(outside, target_is_directory=True)
        except OSError:
            pytest.skip("this machine makes no links")
    kept = copies.give_up(copy)
    assert kept is not None
    # Without a container a worker on Windows opens such a path as a whole.
    if sys.platform != "win32":
        assert (outside / SETTINGS).exists()
    assert (kept / "working-copy" / ".git" / SETTINGS).exists() == linked


@pytest.mark.parametrize(
    ("path", "of_git"),
    [
        (".git", True),
        ("folder/.git/config", True),
        # Names that Windows or macOS take for the same folder.
        (".GIT/config", True),
        (".git./config", True),
        (".git /config", True),
        (".git::$INDEX_ALLOCATION/config", True),
        (".gitignore", False),
        (".github/workflows/tests.yml", False),
        ("parking.git/config", False),
        ("git/config", False),
    ],
)
def test_a_path_of_git_is_known_in_every_spelling(path: str, of_git: bool) -> None:
    assert is_of_git(Path(path)) is of_git
