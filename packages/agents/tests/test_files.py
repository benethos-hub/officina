"""A file is read below the working directory and nowhere else."""

from __future__ import annotations

from pathlib import Path

import pytest

from agent_xt_agents.files import FileRefusedError, read_text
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


def test_a_file_that_is_no_text_is_refused(directory: Path) -> None:
    (directory / "picture").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(FileRefusedError, match="no text file"):
        read_text(directory, "picture")
