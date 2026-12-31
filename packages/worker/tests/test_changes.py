"""A file is changed inside the working copy, and nothing of Git is."""

from __future__ import annotations

from pathlib import Path

import pytest

from benethos_officina_common.messaging.files import MAX_FILE
from benethos_officina_worker.tools.changes import change_text, write_text
from benethos_officina_worker.tools.files import FileRefusedError


@pytest.fixture
def directory(tmp_path: Path) -> Path:
    """A working copy with a file outside of it."""
    (tmp_path / "outside.txt").write_text("private words")
    directory = tmp_path / "work"
    (directory / ".git").mkdir(parents=True)
    (directory / ".git" / "config").write_text("[core]")
    (directory / "notes.txt").write_bytes(b"one\ntwo\nthree\n")
    return directory


def _content(directory: Path) -> dict[Path, bytes]:
    return {file: file.read_bytes() for file in directory.iterdir() if file.is_file()}


def test_a_file_is_made_and_replaced(directory: Path) -> None:
    said = write_text(directory, "new/folder/a.txt", "Grüße\r\n")
    assert said == "new/folder/a.txt was made."
    file = directory / "new" / "folder" / "a.txt"
    # The ends of the lines stay as they were given.
    assert file.read_bytes() == "Grüße\r\n".encode()
    assert write_text(directory, "new/folder/a.txt", "") == (
        "new/folder/a.txt was replaced."
    )
    assert file.read_bytes() == b""


@pytest.mark.parametrize(
    ("passage", "new", "after"),
    [
        ("two\n", "2\n2\n", b"one\n2\n2\nthree\n"),
        ("one\ntwo", "", b"\nthree\n"),
    ],
)
def test_the_one_place_of_a_passage_is_replaced(
    passage: str, new: str, after: bytes, directory: Path
) -> None:
    assert change_text(directory, "notes.txt", passage, new) == "notes.txt was changed."
    assert (directory / "notes.txt").read_bytes() == after


def test_a_file_keeps_its_ends_of_lines(directory: Path) -> None:
    """The tool that reads shows the lines alone, so the model gives no ``\\r``."""
    (directory / "notes.txt").write_bytes(b"one\r\ntwo\r\nthree\r\n")
    change_text(directory, "notes.txt", "one\ntwo\n", "1\n2\n")
    assert (directory / "notes.txt").read_bytes() == b"1\r\n2\r\nthree\r\n"


@pytest.mark.parametrize(
    ("path", "passage", "reason"),
    [
        ("notes.txt", "four", "does not stand in notes.txt"),
        ("notes.txt", "one\ntwo\nfour", "does not stand in notes.txt"),
        ("notes.txt", "", "The passage is empty"),
        ("missing.txt", "one", "There is no file missing.txt"),
        ("picture", "one", "no text in UTF-8"),
        ("twice.txt", "aa", "more than once"),
    ],
)
def test_a_passage_that_is_not_there_once_changes_nothing(
    path: str, passage: str, reason: str, directory: Path
) -> None:
    (directory / "picture").write_bytes(b"\xff\xfe\x00")
    # The two places overlap.
    (directory / "twice.txt").write_text("aaa")
    before = _content(directory)
    with pytest.raises(FileRefusedError, match=reason):
        change_text(directory, path, passage, "new")
    assert _content(directory) == before


@pytest.mark.parametrize(
    ("path", "reason"),
    [
        ("../outside.txt", "outside the working directory"),
        ("/etc/hosts", "absolute"),
        ("C:outside.txt", "absolute"),
        (".", "is a folder"),
        ("notes.txt/a.txt", "cannot be written"),
        (".git/config", "belongs to Git"),
        (".git/hooks/pre-commit", "belongs to Git"),
        ("folder/../.git/config", "belongs to Git"),
        # A folder of its own below, which Git would take for a repository.
        ("folder/.git/config", "belongs to Git"),
        (".git", "belongs to Git"),
        # Names that Windows or macOS take for the same folder.
        (".GIT/config", "belongs to Git"),
        (".git./config", "belongs to Git"),
        (".git /config", "belongs to Git"),
        (".git::$INDEX_ALLOCATION/config", "belongs to Git|not valid"),
    ],
)
def test_a_path_that_may_not_be_written_is_refused(
    path: str, reason: str, directory: Path
) -> None:
    with pytest.raises(FileRefusedError, match=reason):
        write_text(directory, path, "words")
    assert (directory / ".git" / "config").read_text() == "[core]"
    assert (directory.parent / "outside.txt").read_text() == "private words"
    assert {entry.name for entry in directory.iterdir()} == {".git", "notes.txt"}


def test_a_passage_in_a_file_of_git_is_not_replaced(directory: Path) -> None:
    with pytest.raises(FileRefusedError, match="belongs to Git"):
        change_text(directory, ".git/config", "core", "alias")


def test_a_link_out_of_the_copy_is_not_followed(directory: Path) -> None:
    link = directory / "link.txt"
    try:
        link.symlink_to(directory.parent / "outside.txt")
    except OSError:
        pytest.skip("this system lets the user create no links")
    with pytest.raises(FileRefusedError, match="outside the working directory"):
        write_text(directory, "link.txt", "words")
    # A link into the folder of Git is the same as the folder itself.
    (directory / "inner").symlink_to(directory / ".git", target_is_directory=True)
    with pytest.raises(FileRefusedError, match="belongs to Git"):
        write_text(directory, "inner/config", "words")


def test_a_text_that_cannot_be_stored_is_refused(directory: Path) -> None:
    with pytest.raises(FileRefusedError, match="not valid"):
        write_text(directory, "a.txt", "\ud800")
    assert not (directory / "a.txt").exists()


def test_a_file_that_is_too_large_to_hold_is_not_changed(directory: Path) -> None:
    large = directory / "large.log"
    with large.open("wb") as opened:
        opened.write(b"one\n")
        opened.truncate(MAX_FILE + 1)
    with pytest.raises(FileRefusedError, match="megabytes"):
        change_text(directory, "large.log", "one", "two")
    assert large.stat().st_size == MAX_FILE + 1
    assert large.read_bytes()[:4] == b"one\n"


def test_a_file_as_large_as_the_limit_is_changed(directory: Path) -> None:
    large = directory / "large.log"
    with large.open("wb") as opened:
        opened.write(b"one\n")
        opened.truncate(MAX_FILE)
    assert change_text(directory, "large.log", "one", "two") == "large.log was changed."
    assert large.read_bytes()[:4] == b"two\n"
