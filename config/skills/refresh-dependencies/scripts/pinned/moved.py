"""Compare what a repository pins in two states, and put the difference into a table."""

from __future__ import annotations

from collections import Counter
from dataclasses import dataclass, field
from datetime import UTC, datetime
from typing import Final

from pinned import actions, images, languages, node_packages
from pinned.python_projects import python_projects
from pinned.python_versions import Version
from pinned.repository import MOST_NAME, Files, cut, file_of
from pinned.steps import step

_MOST_BYTES: Final = 12_000
_ROWS: Final = (60, 40, 25, 15, 8, 4)
_MOST_FILES: Final = 2
_LIMIT: Final = "limit of"
_NODE: Final = "Node package"
_NONE: Final = "-"
_WHOLE: Final = ("new", "gone")
_STEPS: Final = (
    "major",
    "by date",
    "minor",
    "patch",
    "older",
    "built anew",
    "changed",
    "new",
    "gone",
)


@dataclass(frozen=True)
class _Thing:
    """Something that a file pins."""

    kind: str
    name: str
    file: str


@dataclass
class _Pinned:
    """How a file pins it, and whether the repository names it itself."""

    versions: dict[str, None] = field(default_factory=dict)
    checksums: dict[str, None] = field(default_factory=dict)
    is_own: bool = True

    @property
    def text(self) -> str:
        # Without a version there is a commit or the checksum of an image.
        shown = [one for one in self.versions if one] or [
            one[:19] for one in self.checksums
        ]
        return cut(", ".join(shown), MOST_NAME)


@dataclass(frozen=True)
class _Row:
    what: str
    old: str
    new: str
    step: str
    is_own: bool


class Moved:
    """The difference between two states of a repository."""

    def __init__(self, before: Files, after: Files, commit: str) -> None:
        self._commit = cut(commit, 40)
        old, new = _state(before), _state(after)
        self._rows: dict[_Row, list[str]] = {}
        for thing in {**old, **new}:
            row = _row(thing, old.get(thing), new.get(thing))
            if row is not None:
                self._rows.setdefault(row, []).append(thing.file)
        whole = {(one.what, one.step) for one in self._rows if one.step in _WHOLE}
        for row in list(self._rows):
            # The limit of a package that is new itself says nothing more.
            if (row.what.removeprefix(_LIMIT).lstrip(), row.step) in whole:
                if row.what.startswith(_LIMIT):
                    del self._rows[row]

    @property
    def whole(self) -> str:
        return f"# What moved\n\n{self._text(None)}"

    @property
    def short(self) -> str:
        """Return as much of it as an agent gets to see."""
        texts = (self._text(most) for most in _ROWS)
        fitting = (one for one in texts if len(one.encode()) <= _MOST_BYTES)
        return next(fitting, self._text(_ROWS[-1]))

    def _text(self, most: int | None) -> str:
        if not self._rows:
            return f"Nothing that is pinned moved since {self._commit}."
        text = [f"What moved since {self._commit}: {self._counted()}."]
        for title, is_own in (
            ("Named by the repository itself", True),
            ("Needed by other packages alone", False),
        ):
            rows = [one for one in self._rows if one.is_own is is_own]
            if rows:
                text += ["", f"## {title}", "", *self._table(rows, most)]
        return "\n".join(text)

    def _counted(self) -> str:
        counts = Counter(one.step for one in self._rows)
        return ", ".join(f"{counts[one]} {one}" for one in _STEPS if one in counts)

    def _table(self, rows: list[_Row], most: int | None) -> list[str]:
        rows = sorted(rows, key=lambda one: (_STEPS.index(one.step), one.what.lower()))
        table = ["| What | Old | New | Step | File |", "|---|---|---|---|---|"]
        for one in rows[:most]:
            files = self._rows[one]
            named = ", ".join(files if most is None else files[:_MOST_FILES])
            left = 0 if most is None else len(files) - _MOST_FILES
            named += f" and {left} more" if left > 0 else ""
            cells = (one.what, one.old, one.new, one.step, named)
            table.append(f"| {' | '.join(map(_cell, cells))} |")
        if most is not None and len(rows) > most:
            table += ["", f"{len(rows) - most} more rows stand in the whole table."]
        return table


def _cell(text: str) -> str:
    return text.replace("|", "\\|")


def _state(files: Files) -> dict[_Thing, _Pinned]:
    """Return everything that a state of the repository pins."""
    found: dict[_Thing, _Pinned] = {}

    def add(thing: _Thing, version: str, checksum: str = "", own: bool = True) -> None:
        pinned = found.setdefault(thing, _Pinned(is_own=own))
        pinned.versions[version] = None
        pinned.checksums[checksum] = None

    for project in python_projects(files, datetime.now(UTC)):
        for one in project.pinned.values():
            for version in one.versions:
                thing = _Thing("", one.name, project.file)
                add(thing, str(version), own=one.name in project.direct)
        for limit in (*project.limits, *project.overrides, *project.to_build):
            thing = _Thing(_LIMIT, limit.name, file_of(limit.where))
            # Outside of a lock file an exact version is the pinned one itself.
            if limit.allowed and (
                project.is_locked or limit.name not in project.pinned
            ):
                add(thing, f"`{limit.allowed}`")
    named = node_packages.named(files)
    for (file, name), wanted in named.items():
        add(_Thing(f"{_LIMIT} {_NODE}", name, file), f"`{wanted}`")
    own = {name for _, name in named}
    for node in node_packages.locked(files):
        thing = _Thing(_NODE, node.name, node.file)
        add(thing, node.version, own=node.name in own)
    for pin in (*images.find(files), *actions.find(files), *languages.find(files)):
        add(_Thing(pin.kind, pin.name, file_of(pin.where)), pin.version, pin.checksum)
    return found


def _row(thing: _Thing, old: _Pinned | None, new: _Pinned | None) -> _Row | None:
    what = cut(f"{thing.kind} {thing.name}".strip(), MOST_NAME)
    if old is None or new is None:
        there = old or new
        if there is None:
            return None
        kind = "gone" if new is None else "new"
        texts = (there.text, _NONE) if new is None else (_NONE, there.text)
        return _Row(what, *texts, kind, there.is_own)
    if set(old.versions) != set(new.versions):
        kind = _step(list(old.versions)[-1], list(new.versions)[-1])
    elif set(old.checksums) != set(new.checksums):
        kind = "built anew"
    else:
        return None
    return _Row(what, old.text, new.text, kind, new.is_own)


def _step(old: str, new: str) -> str:
    before, after = Version.read(_begin(old)), Version.read(_begin(new))
    if before is None or after is None:
        return "changed"
    if after.epoch != before.epoch:
        return "major" if after.epoch > before.epoch else "older"
    if after < before:
        return "older"
    return step(before.release, after.release)


def _begin(version: str) -> str:
    """Return a tag such as ``3.13-slim`` without what stands behind its numbers."""
    return version.partition("-")[0]
