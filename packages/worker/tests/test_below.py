"""A path that changes after it was looked at leads no tool out of a workplace.

The process that would change it in a container runs beside the worker. Here the change
comes right after the look, so the tests need no race.
"""

from __future__ import annotations

import os
import sys
from collections.abc import Callable
from pathlib import Path

import pytest

from benethos_officina_worker.shared.below import (
    NotPlainError,
    PathChangedError,
    files_below,
    move,
    open_to_read,
    remove,
    remove_whole,
    state_of,
    write,
)
from benethos_officina_worker.tools import changes, files
from benethos_officina_worker.tools.files import FileRefusedError

pytestmark = pytest.mark.skipif(
    sys.platform == "win32", reason="no command runs beside a worker on Windows"
)

CHANGED = "The path changed while it was opened."


@pytest.fixture
def part(tmp_path: Path) -> Path:
    """A part of a workplace. A folder outside has files of the same names."""
    for folder in ("workplace/part/folder/deep", "outside/deep"):
        (tmp_path / folder).mkdir(parents=True)
        (tmp_path / folder / "note.txt").write_text(folder)
        (tmp_path / folder).with_name("note.txt").write_text(folder)
    (tmp_path / "outside" / "note.txt").write_text("private words")
    return tmp_path / "workplace" / "part"


def _swap(folder: Path, outside: Path) -> None:
    folder.rename(folder.with_name("moved"))
    folder.symlink_to(outside, target_is_directory=True)


@pytest.fixture(params=["folder", "."])
def swapped(
    request: pytest.FixtureRequest, part: Path, monkeypatch: pytest.MonkeyPatch
) -> Path:
    """The part, of which a folder or the part itself is swapped after each look."""
    looked = files.inside
    outside = part.parent.parent / "outside"
    if request.param == ".":
        (outside / "folder").symlink_to(outside, target_is_directory=True)

    def look(directory: Path, path: str) -> Path:
        found = looked(directory, path)
        _swap(part / request.param, outside)
        return found

    monkeypatch.setattr(files, "inside", look)
    monkeypatch.setattr(changes, "inside", look)
    return part


@pytest.mark.parametrize(
    "use",
    [
        lambda part: files.read_text(part, "folder/note.txt"),
        lambda part: files.read_text(part, "folder/deep/note.txt"),
        lambda part: files.names_in(part, "folder"),
        lambda part: files.names_in(part, "folder/deep"),
        lambda part: changes.write_text(part, "folder/note.txt", "new"),
        lambda part: changes.write_text(part, "folder/new/note.txt", "new"),
        lambda part: changes.change_text(part, "folder/note.txt", "private", "new"),
        lambda part: changes.content_of(part, "folder/note.txt"),
        lambda part: changes.put(part, "folder/note.txt", b"new"),
    ],
)
def test_a_folder_that_became_a_link_is_refused(
    use: Callable[[Path], object], swapped: Path
) -> None:
    outside = swapped.parent.parent / "outside"
    before = sorted(outside.iterdir())
    with pytest.raises(FileRefusedError, match=CHANGED):
        use(swapped)
    assert sorted(outside.iterdir()) == before
    assert (outside / "note.txt").read_text() == "private words"


def test_a_file_that_became_a_link_is_refused(part: Path) -> None:
    note, outside = part / "folder" / "note.txt", part.parent.parent / "outside"
    note.unlink()
    note.symlink_to(outside / "note.txt")
    with pytest.raises(PathChangedError):
        open_to_read(part, note)
    with pytest.raises(PathChangedError):
        write(part, note, b"new")
    assert (outside / "note.txt").read_text() == "private words"


def test_a_pipe_in_the_place_of_a_file_holds_nobody(part: Path) -> None:
    os.mkfifo(part / "pipe")
    with pytest.raises(FileRefusedError, match="pipe is no plain file"):
        files.read_text(part, "pipe")
    # Nobody reads from it, and then somebody does.
    with pytest.raises(FileRefusedError, match="pipe is no plain file"):
        changes.write_text(part, "pipe", "words")
    reader = os.open(part / "pipe", os.O_RDONLY | os.O_NONBLOCK)
    try:
        with pytest.raises(NotPlainError):
            write(part, part / "pipe", b"words")
        assert os.read(reader, 10) == b""
    finally:
        os.close(reader)


def test_a_link_goes_and_not_what_it_leads_to(part: Path) -> None:
    outside = part.parent.parent / "outside"
    _swap(part / "folder", outside)
    with pytest.raises(PathChangedError):
        remove(part, part / "folder" / "note.txt")
    (part / "link").symlink_to(outside / "note.txt")
    remove(part, part / "link")
    assert not (part / "link").is_symlink()
    assert (outside / "note.txt").read_text() == "private words"


def test_a_whole_folder_goes_and_not_what_a_link_leads_to(part: Path) -> None:
    outside = part.parent.parent / "outside"
    (part / "folder" / "deep" / "link").symlink_to(outside, target_is_directory=True)
    remove_whole(part, part / "folder")
    assert not (part / "folder").exists()
    remove_whole(part, part / "folder")
    # A link in the place of the folder, and one above it.
    (part / "folder").symlink_to(outside, target_is_directory=True)
    with pytest.raises(PathChangedError):
        remove_whole(part, part / "folder" / "deep")
    remove_whole(part, part / "folder")
    assert not (part / "folder").is_symlink()
    assert (outside / "deep" / "note.txt").read_text() == "outside/deep"


def test_what_moves_is_a_link_and_not_what_it_leads_to(part: Path) -> None:
    workplace, outside = part.parent, part.parent.parent / "outside"
    move(workplace, part / "folder" / "deep", workplace / "deep")
    assert (workplace / "deep" / "note.txt").read_text() == "workplace/part/folder/deep"
    (part / "link").symlink_to(outside, target_is_directory=True)
    move(workplace, part / "link", workplace / "link")
    assert (workplace / "link").is_symlink()
    # A link in the path to it, and one in the path to its new place.
    _swap(part / "folder", outside)
    for place, target in (
        (part / "folder" / "note.txt", workplace / "note.txt"),
        (workplace / "deep", part / "folder" / "new"),
    ):
        with pytest.raises(PathChangedError):
            move(workplace, place, target)
    assert (outside / "note.txt").read_text() == "private words"
    assert not (outside / "new").exists()


def test_a_new_file_can_be_a_program(part: Path) -> None:
    write(part, part / "run.sh", b"#!/bin/sh", runs=True)
    write(part, part / "plain.sh", b"#!/bin/sh")
    assert os.access(part / "run.sh", os.X_OK)
    assert not os.access(part / "plain.sh", os.X_OK)


def test_the_files_below_a_folder_are_found_without_its_links(part: Path) -> None:
    (part / "link").symlink_to(part.parent.parent / "outside")
    (part / "linked.txt").symlink_to(part.parent.parent / "outside" / "note.txt")
    os.mkfifo(part / "pipe")
    found = {str(path) for path, _ in files_below(part, lambda name: name == "deep")}
    assert found == {"folder/note.txt"}
    _swap(part, part.parent.parent / "outside")
    assert list(files_below(part, lambda _: False)) == []


def test_no_open_folder_is_left(part: Path) -> None:
    def opened() -> int:
        return len(os.listdir("/proc/self/fd"))

    before = opened()
    write(part, part / "a" / "b" / "c.txt", b"new")
    open_to_read(part, part / "a" / "b" / "c.txt").close()
    state_of(part, part / "a" / "b")
    for path in ("a", "a/missing/c.txt", "a/b/c.txt/d"):
        with pytest.raises(OSError, match=r"folder|No such|Not a"):
            open_to_read(part, part / path)
    assert opened() == before
