"""A version that a file pins, and what there is that is newer."""

from __future__ import annotations

import re
from collections.abc import Iterator
from dataclasses import dataclass
from datetime import datetime, timedelta
from typing import Final

from pinned.repository import MOST_NAME, Files, Lines, cut

_ENTRY: Final = re.compile(
    r"\s*(?:-\s+)?[\"']?(?P<key>[\w-]+)[\"']?\s*:\s+"
    # An anchor may stand in front of the value.
    r"(?:&\S+\s+)?(?P<value>\"[^\"]*\"|'[^']*'|[^\s#\"'].*?)\s*(?:\s#.*)?"
)
# A release that is younger can still be taken back by its author.
_YOUNG: Final = timedelta(days=3)


@dataclass(frozen=True)
class Pin:
    """A version that a file names. Nothing here can try another one."""

    kind: str
    name: str
    version: str
    where: str
    remark: str = ""
    # The checksum that stands beside the version.
    checksum: str = ""
    # Why nobody is asked for it.
    closed: str = ""
    # Which other versions the file allows, if it says so.
    limit: str = ""

    @property
    def title(self) -> str:
        """Return what it is called where it is listed."""
        short = "" if self.version else self.checksum[:19]
        parts = (self.kind, self.name, self.version, short)
        return cut(" ".join(filter(None, parts)), MOST_NAME)


@dataclass(frozen=True)
class Newer:
    """What there is for a pin."""

    # The newest version with the same first number, and the newest of all.
    near: str = ""
    newest: str = ""
    notes: tuple[str, ...] = ()
    page: str = ""


def yaml_files(files: Files) -> Iterator[Lines]:
    """Return the lines of all files in YAML."""
    for name in files.like(r".+\.ya?ml"):
        yield Lines(name, files.text(name))


def entries(lines: Lines) -> Iterator[tuple[int, str, str]]:
    """Return the keys and values of a text in YAML, with the numbers of their lines.

    Only a key with its value on the same line counts, as a version stands there.
    """
    for number, line in enumerate(lines.all):
        found = _ENTRY.fullmatch(line)
        if found is not None:
            yield number, found["key"], found["value"].strip("\"'")


def is_young(day: datetime | None, now: datetime) -> bool:
    return day is not None and now - day < _YOUNG
