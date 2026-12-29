"""A file is read below the working directory and nowhere else."""

from __future__ import annotations

import sys
from pathlib import Path

import pytest

from agent_xt_agents.tools.files import (
    MAX_ENTRIES,
    FileRefusedError,
    names_in,
    read_text,
)
from agent_xt_common.texts import MAX_TEXT


@pytest.fixture
def directory(tmp_path: Path) -> Path:
    """A working directory with a file outside of it."""
    (tmp_path / "outside.txt").write_text("private words")
    directory = tmp_path / "work"
    (directory / "folder").mkdir(parents=True)
    (directory / "folder" / "notes.txt").write_text("Grüße\n", encoding="utf-8")
    return directory


@pytest.mark.parametrize("path", ["folder/notes.txt", "folder/../folder/notes.txt"])
def test_a_file_is_read(path: str, directory: Path) -> None:
    assert read_text(directory, path) == "Grüße\n"


def test_a_long_file_is_cut_and_says_so(directory: Path) -> None:
    (directory / "long.txt").write_text("a" * (MAX_TEXT + 1))
    text = read_text(directory, "long.txt")
    assert text.startswith("a" * MAX_TEXT + "\n[The file goes on.")
    (directory / "fits.txt").write_text("a" * MAX_TEXT)
    assert read_text(directory, "fits.txt") == "a" * MAX_TEXT


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("../outside.txt", "outside the working directory"),
        ("folder/../../outside.txt", "outside the working directory"),
        ("/etc/hosts", "absolute"),
        ("\\outside.txt", "absolute"),
        ("C:outside.txt", "absolute"),
        ("folder", "is a folder"),
        ("", "is a folder"),
        ("missing.txt", "no file"),
        ("a\x00b", "not valid|no file"),
    ],
)
def test_a_path_is_refused_with_a_reason(
    path: str, reason: str, directory: Path
) -> None:
    with pytest.raises(FileRefusedError, match=reason):
        read_text(directory, path)


def test_an_absolute_path_is_refused_also_inside(directory: Path) -> None:
    with pytest.raises(FileRefusedError, match="absolute"):
        read_text(directory, str(directory / "folder" / "notes.txt"))


def test_a_link_that_points_outside_is_refused(directory: Path) -> None:
    link = directory / "link.txt"
    try:
        link.symlink_to(directory.parent / "outside.txt")
    except OSError:
        pytest.skip("this system lets the user create no links")
    with pytest.raises(FileRefusedError, match="outside the working directory"):
        read_text(directory, "link.txt")


def _link_folder(link: Path, target: Path) -> None:
    """Make a link to a folder. Windows allows a junction to every user."""
    if sys.platform == "win32":
        import _winapi

        _winapi.CreateJunction(str(target), str(link))
    else:
        link.symlink_to(target, target_is_directory=True)


def test_a_file_behind_a_linked_folder_outside_is_refused(directory: Path) -> None:
    _link_folder(directory / "out", directory.parent)
    assert (directory / "out" / "outside.txt").read_text() == "private words"
    with pytest.raises(FileRefusedError, match="outside the working directory"):
        read_text(directory, "out/outside.txt")
    _link_folder(directory / "in", directory / "folder")
    assert read_text(directory, "in/notes.txt") == "Grüße\n"


def test_a_file_that_is_no_text_is_refused(directory: Path) -> None:
    (directory / "picture").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(FileRefusedError, match="no text file"):
        read_text(directory, "picture")


def test_a_folder_is_listed_in_order(directory: Path) -> None:
    (directory / "b.txt").touch()
    (directory / "a.txt").touch()
    assert names_in(directory, ".") == "a.txt\nb.txt\nfolder/"
    assert names_in(directory, "folder") == "notes.txt"
    (directory / "empty").mkdir()
    assert names_in(directory, "empty") == "The folder is empty."


def test_a_long_list_is_cut_and_says_so(directory: Path) -> None:
    for number in range(MAX_ENTRIES + 2):
        (directory / "folder" / f"{number}.txt").touch()
    lines = names_in(directory, "folder").splitlines()
    assert len(lines) == MAX_ENTRIES + 1
    assert lines[-1] == "[3 more are not shown.]"


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("..", "outside the working directory"),
        ("folder/notes.txt", "is a file"),
        ("missing", "There is no folder"),
    ],
)
def test_a_folder_that_cannot_be_listed_is_refused(
    path: str, reason: str, directory: Path
) -> None:
    with pytest.raises(FileRefusedError, match=reason):
        names_in(directory, path)
