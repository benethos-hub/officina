"""A file is read below the working directory and nowhere else."""

from __future__ import annotations

import re
import sys
from pathlib import Path

import pytest

from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_worker.shared import below
from benethos_officina_worker.tools import files
from benethos_officina_worker.tools.files import (
    MAX_ENTRIES,
    FileRefusedError,
    names_in,
    read_text,
)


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
    assert read_text(directory, path) == "1\tGrüße"


def test_a_small_file_comes_whole_with_the_numbers_of_its_lines(
    directory: Path,
) -> None:
    (directory / "small.txt").write_bytes(b"one\r\n\n  three")
    assert read_text(directory, "small.txt") == "1\tone\n2\t\n3\t  three"
    (directory / "empty.txt").touch()
    assert read_text(directory, "empty.txt") == "The file is empty."


def test_a_large_file_is_read_in_calls_that_follow_each_other(directory: Path) -> None:
    lines = [f"line {number} " + "a" * (number % 90) for number in range(1, 501)]
    (directory / "large.txt").write_text("\n".join(lines) + "\n")
    found: list[str] = []
    calls = 0
    first_line: int | None = 1
    while first_line is not None:
        answer = read_text(directory, "large.txt", first_line)
        assert len(answer) <= MAX_TEXT
        calls += 1
        *shown, last = answer.split("\n")
        goes_on = re.fullmatch(
            r"\[The file goes on at line (\d+)\. It has 500 lines\.\]", last
        )
        first_line = int(goes_on[1]) if goes_on else None
        found += shown if goes_on else [*shown, last]
    assert calls == 2
    assert found == [f"{number}\t{line}" for number, line in enumerate(lines, 1)]


def test_a_file_that_is_too_large_to_count_is_not_read(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(files, "MOST_READ", 2_000_000)
    (directory / "large.log").write_bytes(b"a\n" * 1_000_000)
    assert read_text(directory, "large.log", 1, 1).startswith("1\ta\n")
    with (directory / "large.log").open("a") as opened:
        opened.write("a")
    with pytest.raises(FileRefusedError, match="more than 2 megabytes"):
        read_text(directory, "large.log", 1, 1)


def test_a_range_of_lines_is_read(directory: Path) -> None:
    (directory / "four.txt").write_text("a\nb\nc\nd\n")
    assert read_text(directory, "four.txt", 2, 2) == (
        "2\tb\n3\tc\n[The file goes on at line 4. It has 4 lines.]"
    )
    assert read_text(directory, "four.txt", 3, 2) == "3\tc\n4\td"
    assert read_text(directory, "four.txt", 4) == "4\td"


@pytest.mark.parametrize(
    ("first_line", "most_lines", "reason"),
    [
        (3, None, "There is no line 3. The last line of two.txt is 2."),
        (0, None, "counted from 1"),
        (1, 0, "at least one line"),
    ],
)
def test_lines_that_are_not_there_are_refused(
    first_line: int, most_lines: int | None, reason: str, directory: Path
) -> None:
    (directory / "two.txt").write_text("a\nb\n")
    with pytest.raises(FileRefusedError, match=reason):
        read_text(directory, "two.txt", first_line, most_lines)


def test_a_line_over_the_limit_is_cut_and_says_so(directory: Path) -> None:
    (directory / "long.txt").write_text("a\n" + "b" * (3 * MAX_TEXT) + "\nc\n")
    # The cut falls on the end of a line as long as there is one.
    assert read_text(directory, "long.txt") == (
        "1\ta\n[The file goes on at line 2. It has 3 lines.]"
    )
    answer = read_text(directory, "long.txt", 2)
    assert len(answer) <= MAX_TEXT
    assert answer.startswith("2\t" + "b" * (MAX_TEXT - 300))
    assert answer.endswith(
        "b\n[Line 2 is too long. Its end is missing.]"
        "\n[The file goes on at line 3. It has 3 lines.]"
    )
    assert read_text(directory, "long.txt", 3) == "3\tc"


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
        ("a\x00b", "not valid"),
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
    assert read_text(directory, "in/notes.txt") == "1\tGrüße"


def test_a_file_that_is_no_text_is_refused(directory: Path) -> None:
    (directory / "picture").write_bytes(b"\xff\xfe\x00")
    with pytest.raises(FileRefusedError, match="no text in UTF-8"):
        read_text(directory, "picture")


def test_a_folder_is_listed_in_order(directory: Path) -> None:
    (directory / "b.txt").write_bytes(b"12345")
    (directory / "a.txt").touch()
    assert names_in(directory, ".") == "a.txt (0 bytes)\nb.txt (5 bytes)\nfolder/"
    size = len((directory / "folder" / "notes.txt").read_bytes())
    assert names_in(directory, "folder") == f"notes.txt ({size} bytes)"
    (directory / "empty").mkdir()
    assert names_in(directory, "empty") == "The folder is empty."


def test_a_file_whose_size_cannot_be_read_is_listed_without_it(
    directory: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    def refuse(*_: object) -> None:
        raise PermissionError

    monkeypatch.setattr(below, "_state", refuse)
    assert names_in(directory, "folder") == "notes.txt"


def test_a_link_to_a_file_outside_is_listed_without_a_size(directory: Path) -> None:
    link = directory / "folder" / "link.txt"
    try:
        link.symlink_to(directory.parent / "outside.txt")
    except OSError:
        pytest.skip("this system lets the user create no links")
    assert names_in(directory, "folder").splitlines()[0] == "link.txt"


def test_a_link_to_a_folder_says_what_it_leads_to_only_inside(directory: Path) -> None:
    _link_folder(directory / "folder" / "out", directory.parent)
    _link_folder(directory / "folder" / "up", directory)
    assert names_in(directory, "folder").splitlines()[1:] == ["out", "up/"]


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


@pytest.fixture
def papers(directory: Path) -> Path:
    """A directory with papers and with files that are none."""
    (directory / "docs" / "plan").mkdir(parents=True)
    (directory / "docs" / "plan" / "goals.md").write_text("Count.", encoding="utf-8")
    (directory / "docs" / "private.md").write_text("no", encoding="utf-8")
    (directory / "README.md").write_text("Read me.", encoding="utf-8")
    return directory


PAPERS = ("docs/plan", "README.md", "missing")


def test_a_coordinator_reads_its_papers(papers: Path) -> None:
    assert read_text(papers, "docs/plan/goals.md", papers=PAPERS) == "1\tCount."
    assert read_text(papers, "README.md", papers=PAPERS) == "1\tRead me."
    assert names_in(papers, "docs/plan", PAPERS) == "goals.md (6 bytes)"
    assert names_in(papers, ".", PAPERS) == "docs/plan/\nREADME.md (8 bytes)"


@pytest.mark.parametrize(
    "path",
    ["docs/private.md", "docs/plan/../private.md", "docs/planned.md", "small.txt"],
)
def test_a_coordinator_reads_nothing_else(path: str, papers: Path) -> None:
    (papers / "docs" / "planned.md").write_text("no", encoding="utf-8")
    with pytest.raises(FileRefusedError, match="none of the papers"):
        read_text(papers, path, papers=PAPERS)
    with pytest.raises(FileRefusedError, match="none of the papers"):
        names_in(papers, "docs", PAPERS)


def test_without_papers_a_coordinator_reads_nothing(papers: Path) -> None:
    assert names_in(papers, ".", ()) == "None of the papers of the project is there."
    with pytest.raises(FileRefusedError, match="none of the papers"):
        read_text(papers, "README.md", papers=())


def test_a_link_leads_to_no_file_beside_the_papers(papers: Path) -> None:
    link = papers / "docs" / "plan" / "link.md"
    try:
        link.symlink_to(papers / "docs" / "private.md")
    except OSError:
        pytest.skip("this system lets this user make no links")
    with pytest.raises(FileRefusedError, match="none of the papers"):
        read_text(papers, "docs/plan/link.md", papers=PAPERS)
    assert "link.md" in names_in(papers, "docs/plan", PAPERS).splitlines()


def test_a_paper_that_is_a_link_opens_nothing(papers: Path) -> None:
    (papers / "src").mkdir()
    (papers / "src" / "private.py").write_text("no", encoding="utf-8")
    _link_folder(papers / "linked", papers / "src")
    listed = ("linked", "README.md")
    for path in ("linked/private.py", "src/private.py"):
        with pytest.raises(FileRefusedError, match="none of the papers"):
            read_text(papers, path, papers=listed)
    with pytest.raises(FileRefusedError, match="none of the papers"):
        names_in(papers, "src", listed)
    assert names_in(papers, ".", listed) == "README.md (8 bytes)"


def test_a_name_that_is_not_utf_8_can_be_sent(directory: Path) -> None:
    # On Linux these are the bytes of a name in Latin-1.
    (directory / "caf\udce9.txt").write_text("a")
    listed = names_in(directory, ".")
    assert listed.encode()
    (line,) = [one for one in listed.splitlines() if one.startswith("caf")]
    assert line == (
        "caf?.txt (1 bytes) [its name is not UTF-8, so no tool opens it by this name]"
    )
