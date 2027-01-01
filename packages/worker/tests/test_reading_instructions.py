"""The worker reads what a repository says to agents at a commit."""

from __future__ import annotations

from collections.abc import Callable
from pathlib import Path

import pytest

from benethos_officina_worker.copies.git import OnMachine
from benethos_officina_worker.copies.instructions import (
    LARGEST,
    InstructionsFound,
    instructions_at,
)
from running_git import run_git

Commit = Callable[[Path, str, str], str]


def _at(repository: Path, commit: str = "HEAD") -> InstructionsFound | None:
    return instructions_at(OnMachine(repository), commit)


def test_a_large_file_is_cut_behind_a_line(
    trial_repository: Path, commit_file: Commit
) -> None:
    line = "x" * 99 + "\n"
    commit_file(trial_repository, "AGENTS.md", line * 400)
    found = _at(trial_repository)
    assert found is not None
    assert found.text == (line * (LARGEST // 100)).strip()
    assert found.cut_from is not None
    assert found.cut_from > LARGEST
    # A single line is cut too, and no character of it is broken into an error.
    commit_file(trial_repository, "AGENTS.md", "x" * (LARGEST + 1))
    found = _at(trial_repository)
    assert found == InstructionsFound("x" * LARGEST, LARGEST + 1)
    commit_file(trial_repository, "AGENTS.md", "x" * LARGEST)
    assert _at(trial_repository) == InstructionsFound("x" * LARGEST)


@pytest.mark.parametrize("content", [b"", b" \n\n", b"a\0b"])
def test_a_file_without_a_text_counts_as_none(
    content: bytes, trial_repository: Path
) -> None:
    (trial_repository / "AGENTS.md").write_bytes(content)
    _commit(trial_repository)
    assert _at(trial_repository) is None


def test_a_file_in_another_encoding_is_read(trial_repository: Path) -> None:
    file = trial_repository / "AGENTS.md"
    file.write_bytes(b"\xef\xbb\xbfGr\xc3\xbc\xc3\x9fe.\r\nAn \xfc.\r\n")
    _commit(trial_repository)
    found = _at(trial_repository)
    assert found is not None
    assert found.text.splitlines() == ["Grüße.", "An \ufffd."]


def test_what_is_no_file_is_not_followed(trial_repository: Path) -> None:
    content = run_git(trial_repository, "rev-parse", "HEAD:README.md")
    # Git keeps a link as a file of its own kind, so this needs no right on Windows.
    entry = f"120000,{content},AGENTS.md"
    run_git(trial_repository, "update-index", "--add", "--cacheinfo", entry)
    _commit(trial_repository, all_files=False)
    assert _at(trial_repository) is None
    run_git(trial_repository, "rm", "--quiet", "--cached", "AGENTS.md")
    (trial_repository / "AGENTS.md").unlink(missing_ok=True)
    (trial_repository / "AGENTS.md").mkdir()
    (trial_repository / "AGENTS.md" / "a.md").write_text("Run the tests.")
    (trial_repository / "docs").mkdir(exist_ok=True)
    (trial_repository / "docs" / "AGENTS.md").write_text("Run the tests.")
    _commit(trial_repository)
    assert _at(trial_repository) is None


def _commit(repository: Path, *, all_files: bool = True) -> None:
    if all_files:
        run_git(repository, "add", "--all")
    author = ("-c", "user.name=Any", "-c", "user.email=any@example.org")
    run_git(repository, *author, "commit", "--quiet", "--message", "Any")
