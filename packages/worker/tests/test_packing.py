"""The files of a commit become an archive that a person can unpack anywhere."""

from __future__ import annotations

import subprocess
from datetime import UTC, datetime
from io import BytesIO
from pathlib import Path
from zipfile import ZipFile

import pytest

from benethos_officina_common.messaging.packs import LeftOut
from benethos_officina_worker.copies import packing
from benethos_officina_worker.copies.git import GitError, OnMachine
from benethos_officina_worker.copies.packing import Packed, TooLargeError, pack

MOST = 1_000_000


class Trial:
    """A repository whose commits are made without a working tree."""

    def __init__(self, folder: Path) -> None:
        self.folder = folder
        self.git("init", "--quiet", "--template=")

    def git(self, *arguments: str, given: bytes = b"") -> str:
        who = ("-c", "user.name=Ada", "-c", "user.email=ada@example.org")
        done = subprocess.run(
            ["git", *who, *arguments],
            cwd=self.folder,
            input=given,
            check=True,
            capture_output=True,
        )
        return done.stdout.decode().strip()

    def store(self, content: bytes) -> str:
        return self.git("hash-object", "-w", "--stdin", given=content)

    def tree(self, *entries: tuple[str, str, str | bytes]) -> str:
        """Return a folder. An entry has a mode, a name and what it holds."""
        lines = []
        for mode, name, held in entries:
            stored = self.store(held) if isinstance(held, bytes) else held
            kind = {"040000": "tree", "160000": "commit"}.get(mode, "blob")
            lines.append(f"{mode} {kind} {stored}\t{name}\0".encode())
        return self.git("mktree", "-z", "--missing", given=b"".join(lines))

    def commit(self, *entries: tuple[str, str, str | bytes]) -> str:
        return self.git("commit-tree", self.tree(*entries), "-m", "Add files")

    def packed(self, commit: str, most: int = MOST) -> tuple[Packed, bytes]:
        written = BytesIO()
        packed = pack(OnMachine(self.folder), commit, written, most)
        assert packed.size == len(written.getvalue())
        return packed, written.getvalue()


@pytest.fixture
def trial(tmp_path: Path) -> Trial:
    return Trial(tmp_path)


def _names(content: bytes) -> list[str]:
    with ZipFile(BytesIO(content)) as archive:
        assert archive.testzip() is None
        return archive.namelist()


def test_the_files_of_a_commit_are_packed_as_they_are(trial: Trial) -> None:
    deep = trial.tree(("100644", "Straße 5.txt", b"one\r\ntwo\n"))
    commit = trial.commit(
        ("100644", "empty", b""),
        ("100644", "large.bin", bytes(range(256)) * 12_000),
        ("100755", "run.sh", b"#!/bin/sh\n"),
        ("040000", "docs", deep),
    )
    packed, content = trial.packed(commit, 5_000_000)
    assert packed.left_out == ()
    with ZipFile(BytesIO(content)) as archive:
        assert set(archive.namelist()) == {
            *("empty", "large.bin", "run.sh", "docs/Straße 5.txt")
        }
        assert archive.read("large.bin") == bytes(range(256)) * 12_000
        assert archive.read("docs/Straße 5.txt") == b"one\r\ntwo\n"
        modes = {one.filename: one.external_attr >> 16 for one in archive.infolist()}
    assert (modes["run.sh"], modes["empty"]) == (0o100755, 0o100644)
    # The same commit gives the same archive.
    assert trial.packed(commit, 5_000_000)[1] == content


def test_nothing_of_the_repository_has_a_say(trial: Trial, tmp_path: Path) -> None:
    trace = tmp_path / "trace"
    attributes = b"*.txt filter=change export-subst eol=crlf\nleft.txt export-ignore\n"
    commit = trial.commit(
        ("100644", ".gitattributes", attributes),
        ("100644", "kept.txt", b"$Format:%H$\n"),
        ("100644", "left.txt", b"words\n"),
    )
    trial.git("config", "filter.change.smudge", f"touch '{trace.as_posix()}'")
    trial.git("config", "core.fsmonitor", f"touch '{trace.as_posix()}'")
    _, content = trial.packed(commit)
    with ZipFile(BytesIO(content)) as archive:
        assert archive.read("kept.txt") == b"$Format:%H$\n"
        assert archive.read("left.txt") == b"words\n"
    assert not trace.exists()


@pytest.mark.parametrize(
    ("leads_to", "stays"),
    [
        (b"file", True),
        (b"../file", True),
        (b"./../docs/link", True),
        (b"..", True),
        (b"../missing", True),
        (b"../..", False),
        (b"../../etc/passwd", False),
        (b"/etc/passwd", False),
        # A folder in the middle can be a link itself.
        (b"folder/../../file", False),
        (b"C:/Windows", False),
        (b"..\\..\\file", False),
        (b"../.git/config", False),
        (b"../git~1/config", False),
        (b"../.git::$INDEX_ALLOCATION/config", False),
        (b"", False),
        (b"\xff", False),
        (b"a" * 1_001, False),
    ],
)
def test_a_link_does_not_leave_the_repository(
    leads_to: bytes, stays: bool, trial: Trial
) -> None:
    docs = trial.tree(("120000", "link", leads_to))
    commit = trial.commit(("040000", "docs", docs), ("100644", "file", b"words"))
    packed, content = trial.packed(commit)
    assert ("docs/link" in _names(content)) == stays
    out = () if stays else (LeftOut(path="docs/link", what="link"),)
    assert packed.left_out == out
    if stays:
        with ZipFile(BytesIO(content)) as archive:
            assert archive.read("docs/link") == leads_to
            assert archive.getinfo("docs/link").external_attr >> 16 == 0o120777


def test_what_is_not_safe_to_unpack_stays_out(trial: Trial) -> None:
    hook = trial.tree(("100755", "hook", b"#!/bin/sh\n"))
    names = ["..", ".git", ".GIT", ".git. ", "...", "C:x", "a\\b", "a\nb"]
    names += ["GIT~1", ".Git::$INDEX_ALLOCATION", ".git :x"]
    commit = trial.commit(
        ("100644", "file", b"words"),
        ("160000", "other", "1" * 40),
        ("040000", "git~10", hook),
        *(("040000", name, hook) for name in names),
    )
    packed, content = trial.packed(commit)
    assert _names(content) == ["file", "git~10/hook"]
    left = {one.path: one.what for one in packed.left_out}
    unsafe = {f"{name}/hook": "unsafe_name" for name in names}
    assert left == {"other": "repository"} | unsafe


@pytest.mark.parametrize(
    ("seconds", "told", "written"),
    [
        (1_700_000_000, (2023, 11, 14, 22, 13, 20), (2023, 11, 14, 22, 13, 20)),
        # An archive begins with the year 1980 and ends with 2107.
        (0, (1970, 1, 1, 0, 0, 0), (1980, 1, 1, 0, 0, 0)),
        (10**15, (9999, 12, 31, 0, 0, 0), (2107, 12, 31, 0, 0, 0)),
    ],
)
def test_a_pack_tells_the_time_of_its_commit(
    seconds: int, told: tuple[int, ...], written: tuple[int, ...], trial: Trial
) -> None:
    tree = trial.tree(("100644", "file", b"words"))
    text = (
        f"tree {tree}\nauthor Ada <ada@example.org> 5 +0000\n"
        f"committer Ada <ada@example.org> {seconds} +0500\n\nAdd a file\n"
    )
    commit = trial.git(
        *("hash-object", "-t", "commit", "-w", "--stdin"), given=text.encode()
    )
    packed, content = trial.packed(commit)
    assert packed.committed_at == datetime(*told, tzinfo=UTC)  # type: ignore[arg-type,misc]
    with ZipFile(BytesIO(content)) as archive:
        assert archive.getinfo("file").date_time == written


def test_an_archive_that_is_too_large_is_given_up(
    trial: Trial, monkeypatch: pytest.MonkeyPatch
) -> None:
    commit = trial.commit(("100644", "file", b"words" * 1_000), ("100644", "b", b""))
    size = trial.packed(commit)[0].size
    assert trial.packed(commit, size)[0].size == size
    for most in (size - 1, 10):
        with pytest.raises(TooLargeError):
            trial.packed(commit, most)
    monkeypatch.setattr(packing, "MOST_UNPACKED", 4_999)
    with pytest.raises(TooLargeError):
        trial.packed(commit)


def test_an_empty_commit_gives_an_empty_archive(trial: Trial) -> None:
    packed, content = trial.packed(trial.commit())
    assert (_names(content), packed.left_out) == ([], ())


def test_what_the_store_lacks_is_an_error(trial: Trial) -> None:
    with pytest.raises(GitError):
        trial.packed("1" * 40)
    gone = trial.store(b"gone")
    commit = trial.commit(("100644", "file", gone))
    stored = trial.folder / ".git" / "objects" / gone[:2] / gone[2:]
    # Git writes it so that nobody changes it.
    stored.chmod(0o600)
    stored.unlink()
    with pytest.raises(GitError):
        trial.packed(commit)
