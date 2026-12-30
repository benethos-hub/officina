"""The files of a repository, as they lie there now or as a commit holds them."""

from __future__ import annotations

import re
import subprocess
from collections.abc import Callable, Iterable
from pathlib import Path
from typing import Final

# A lock file of a large project has a few megabytes.
_MOST_BYTES: Final = 20_000_000
_SECONDS: Final = 60
# What others wrote and somebody committed. The repository does not pin it.
_OF_OTHERS: Final = re.compile(r"(^|/)(node_modules|site-packages|\.venv|venv)/")
_REMARK: Final = re.compile(r"#\s*(.*)$")
# A sign behind a backslash begins no text in quotes.
_QUOTED: Final = re.compile(r'\\.|"(?:[^"\\]|\\.)*"|\'[^\']*\'')
_MOST_REMARK: Final = 160
# So much of a name is shown. A real one is shorter.
MOST_NAME: Final = 100


class RepositoryError(Exception):
    """Git does not give what was asked for."""


class Files:
    """The files of one state of a repository. Links are left out."""

    def __init__(
        self, names: Iterable[str], read: Callable[[str], bytes | None]
    ) -> None:
        self.names = sorted(one for one in names if not _OF_OTHERS.search(one))
        self._read = read

    def like(self, pattern: str) -> list[str]:
        """Return the paths whose last part has a form, without regard to case."""
        form = re.compile(pattern, re.IGNORECASE)
        return [one for one in self.names if form.fullmatch(one.rpartition("/")[2])]

    def text(self, name: str) -> str:
        """Return the text of a file. One that is missing or too large is empty."""
        if name not in self.names:
            return ""
        content = self._read(name)
        return "" if content is None else content.decode("utf-8-sig", "replace")


def top_of_repository() -> Path:
    """Return the folder of the repository in which the program was started."""
    shown = _git(None, "rev-parse", "--show-toplevel")
    return Path(shown.decode().rstrip("\r\n"))


def files_now(top: Path) -> Files:
    """Return the files as they lie there, with those that no commit holds yet."""
    listed = _git(top, "ls-files", "-z", "-co", "--exclude-standard").decode()
    return Files(set(listed.split("\0")) - {""}, lambda name: _on_disk(top / name))


def _on_disk(file: Path) -> bytes | None:
    try:
        if file.is_symlink() or file.stat().st_size > _MOST_BYTES:
            return None
        return file.read_bytes()
    except OSError:
        # Somebody removed it, and no commit knows of that yet.
        return None


def files_of(top: Path, commit: str) -> Files:
    """Return the files that a commit holds."""
    named = f"{commit}^{{commit}}"
    try:
        found = _git(top, "rev-parse", "--verify", "-q", "--end-of-options", named)
    except RepositoryError:
        raise RepositoryError(f"The repository has no commit {commit!r}.") from None
    known = found.decode().strip()
    listed = _git(top, "ls-tree", "-r", "-l", "-z", known).decode()
    # What is the same today comes from the disk. Git needs a moment for each file.
    changed = _git(top, "diff", "--name-only", "--no-renames", "-z", known).decode()
    others = set(changed.split("\0"))
    contents = {}
    for line in filter(None, listed.split("\0")):
        about, _, name = line.partition("\t")
        mode, _, content, size = about.split()
        if mode.startswith("100") and int(size) <= _MOST_BYTES:
            contents[name] = content

    def read(name: str) -> bytes | None:
        if name not in others:
            return _on_disk(top / name)
        return _git(top, "cat-file", "blob", contents[name])

    return Files(contents, read)


def _git(top: Path | None, *arguments: str) -> bytes:
    place = () if top is None else ("-C", str(top))
    try:
        done = subprocess.run(
            ["git", *place, *arguments],
            capture_output=True,
            check=False,
            timeout=_SECONDS,
        )
    except (OSError, subprocess.TimeoutExpired):
        raise RepositoryError("Git does not run here.") from None
    if done.returncode:
        raise RepositoryError("This folder belongs to no repository.")
    return done.stdout


class Lines:
    """The lines of a file, to say where something stands and what is remarked there."""

    def __init__(self, file: str, text: str) -> None:
        self.file = file
        self.all = text.splitlines()
        self._taken: set[tuple[int, int]] = set()

    def find(self, form: str) -> tuple[str, str]:
        """Return where something stands next, and what is remarked there.

        Each place is found once. So the same words are found again at the next one.
        """
        pattern = re.compile(form)
        for number, line in enumerate(self.all):
            for found in pattern.finditer(line):
                if (number, found.start()) not in self._taken:
                    self._taken.add((number, found.start()))
                    return self.place(number), self.remark(number, found.end())
        return self.file, ""

    def place(self, number: int) -> str:
        return f"{self.file}, line {number + 1}"

    def remark(self, number: int, after: int = 0) -> str:
        """Return the comment behind a place of a line, or the one right above it."""
        line = self.all[number]
        behind = _REMARK.search(_QUOTED.sub("", line[after:]))
        if behind is not None:
            return cut(behind[1], _MOST_REMARK)
        margin, above = _margin(line), []
        for other in reversed(self.all[:number]):
            if not other.lstrip().startswith("#") or _margin(other) != margin:
                break
            above.append(other.strip().lstrip("#").strip())
        return cut(" ".join(reversed(above)), _MOST_REMARK)


def file_of(place: str) -> str:
    """Return the file of a place, as ``Lines`` words it."""
    return place.rpartition(", line ")[0] or place


def _margin(line: str) -> int:
    return len(line) - len(line.lstrip())


def cut(text: str, most: int) -> str:
    """Return a text of the repository on one line, without signs that nobody sees."""
    plain = " ".join("".join(c if c.isprintable() else " " for c in text).split())
    return plain if len(plain) <= most else f"{plain[: most - 3].rstrip()}..."
