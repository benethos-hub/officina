"""What pypi.org says of a Python package: its releases and what they need."""

from __future__ import annotations

import re
from collections.abc import Iterable
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from pinned.asking import Asking, NoAnswerError
from pinned.python_versions import Range, Requirement, Version, normal_name

_LIST: Final = "application/vnd.pypi.simple.v1+json"
_NAME: Final = re.compile(r"[a-z0-9]+(-[a-z0-9]+)*")
_ENDINGS: Final = (".tar.gz", ".zip")


@dataclass(frozen=True)
class Release:
    """A version of a package that can be installed."""

    version: Version
    # When its first file came. The index always says it.
    day: datetime | None
    python: Range
    # Its author took it back.
    withdrawn: bool


class PythonIndex:
    """Asks pypi.org, and keeps what it answered."""

    def __init__(self, asking: Asking) -> None:
        self._asking = asking
        self._releases: dict[str, list[Release]] = {}
        self._needs: dict[tuple[str, Version], list[Requirement]] = {}
        # Why a package has no releases here.
        self.missing: dict[str, str] = {}

    def load(self, names: Iterable[str]) -> None:
        """Ask for the releases of some packages."""
        known = self._releases.keys() | self.missing.keys()
        new = [one for one in names if one not in known]
        answers, missing = self._asking.many(self._ask_releases, new)
        self._releases |= answers
        self.missing |= {name: str(why) for name, why in missing.items()}

    def load_needs(self, those: Iterable[tuple[str, Version]]) -> None:
        """Ask what some releases need. Without an answer nothing is known of them."""
        new = [one for one in those if one not in self._needs]
        answers, missing = self._asking.many(self._ask_needs, new)
        self._needs |= answers | dict.fromkeys(missing, [])

    def releases(self, name: str) -> list[Release]:
        """Return the releases of a package, the newest one last."""
        return self._releases.get(name, [])

    def needs(self, name: str, version: Version) -> list[Requirement]:
        if (name, version) not in self._needs:
            self.load_needs([(name, version)])
        return self._needs[name, version]

    def _ask_releases(self, name: str) -> list[Release]:
        if not _NAME.fullmatch(name):
            raise NoAnswerError("this is no name of a package")
        answer = self._asking.ask(f"https://pypi.org/simple/{name}/", accept=_LIST)
        files = _at(answer.data(), "files")
        if not isinstance(files, list):
            raise NoAnswerError("pypi.org answered something unreadable")
        found: dict[Version, list[Any]] = {}
        for file in files:
            if (version := _version_of(_at(file, "filename"), name)) is not None:
                found.setdefault(version, []).append(file)
        return [_release(version, found[version]) for version in sorted(found)]

    def _ask_needs(self, release: tuple[str, Version]) -> list[Requirement]:
        name, version = release
        answer = self._asking.ask(f"https://pypi.org/pypi/{name}/{version}/json")
        stated = _at(_at(answer.data(), "info"), "requires_dist")
        texts = [one for one in stated or () if isinstance(one, str)]
        return [one for one in map(Requirement.read, texts) if one is not None]


def _release(version: Version, files: list[Any]) -> Release:
    days = [day for one in files if (day := _day(_at(one, "upload-time"))) is not None]
    python = _at(files[0], "requires-python")
    return Release(
        version,
        min(days, default=None),
        (Range.read(python) if isinstance(python, str) else None) or Range(),
        all(_at(one, "yanked") not in (False, None) for one in files),
    )


def _version_of(file: Any, name: str) -> Version | None:
    """Return the version in the name of a file that can be installed."""
    if not isinstance(file, str):
        return None
    if file.endswith(".whl"):
        parts = file.split("-")
        return Version.read(parts[1]) if len(parts) > 2 else None
    ending = next((one for one in _ENDINGS if file.endswith(one)), None)
    if ending is None:
        return None
    stem = file.removesuffix(ending)
    # A name can hold a hyphen, and so can a version.
    for found in re.finditer("-", stem):
        if normal_name(stem[: found.start()]) == name:
            return Version.read(stem[found.end() :])
    return None


def _day(text: Any) -> datetime | None:
    try:
        day = datetime.fromisoformat(text)
    except (TypeError, ValueError):
        return None
    return day if day.tzinfo else None


def _at(given: Any, key: str) -> Any:
    return given.get(key) if isinstance(given, dict) else None
