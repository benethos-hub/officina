"""Find the Node packages that a repository pins, and ask for newer ones."""

from __future__ import annotations

import json
import posixpath
import re
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Any, Final

from pinned.asking import Asking, NoAnswerError
from pinned.pins import OWN, Newer, Pin, is_young
from pinned.repository import Files, Lines
from pinned.steps import Numbered, newer_alike

KIND: Final = "Node package"
_PUBLIC: Final = "https://registry.npmjs.org/"
_SHORT: Final = "application/vnd.npm.install-v1+json"
_NAME: Final = re.compile(r"(?:@[a-z0-9~-][a-z0-9._~-]*/)?[a-z0-9~-][a-z0-9._~-]*")
_LOCK_FILE: Final = r"package-lock\.json|npm-shrinkwrap\.json"
_FIELDS: Final = ("dependencies", "devDependencies", "optionalDependencies")
# A range that begins with one whole version, such as ^18.2.0.
_BEGINS: Final = re.compile(r"[\^~=v]{0,2}(\d+\.\d+\.\d+)")
_MODULES: Final = "node_modules/"
OTHER: Final = "it does not come from registry.npmjs.org"


@dataclass(frozen=True)
class LockedNode:
    """A package of a lock file of npm."""

    file: str
    name: str
    version: str
    closed: str = ""


def locked(files: Files) -> list[LockedNode]:
    """Return every package that the lock files of npm hold."""
    own, other = _own_names(files), _why_unknown(files)
    found: dict[LockedNode, None] = {}
    for file in files.like(_LOCK_FILE):
        for path, one in _packages(files, file).items():
            _, inside, folder = path.rpartition(_MODULES)
            version, source = one.get("version"), one.get("resolved")
            if not inside or one.get("link") or not isinstance(version, str):
                continue
            name = str(one.get("name") or folder)
            if source:
                closed = "" if str(source).startswith(_PUBLIC) else OTHER
            else:
                closed = OWN if name in own else other
            found[LockedNode(file, name, version, closed)] = None
    return list(found)


def _why_unknown(files: Files) -> str:
    """Return why nobody is asked where no lock file names the source, or nothing.

    A setting can name a registry of its own, and then a name can be private.
    """
    return OTHER if files.like(r"\.npmrc") else ""


def _own_names(files: Files) -> set[str]:
    """Return what the packages of the repository itself are called."""
    names = [_json(files.text(one)).get("name") for one in files.like(r"package\.json")]
    for file in files.like(_LOCK_FILE):
        # A link leads to a folder of the project.
        names += [
            path.rpartition(_MODULES)[2]
            for path, one in _packages(files, file).items()
            if one.get("link")
        ]
    return {one for one in names if isinstance(one, str)}


def _packages(files: Files, file: str) -> dict[str, dict[str, Any]]:
    packages = _json(files.text(file)).get("packages")
    if not isinstance(packages, dict):
        return {}
    return {path: one for path, one in packages.items() if isinstance(one, dict)}


def find(files: Files) -> list[Pin]:
    """Return the packages that a ``package.json`` names itself."""
    locks = {
        posixpath.dirname(file): _packages(files, file)
        for file in files.like(_LOCK_FILE)
    }
    known = {(one.name, one.version): one.closed for one in locked(files)}
    own, other = _own_names(files), _why_unknown(files)
    found: list[Pin] = []
    for file in files.like(r"package\.json"):
        lines = Lines(file, files.text(file))
        folder = posixpath.dirname(file)
        lock, below = _lock_for(folder, locks)
        for name, wanted in _wanted(_json(files.text(file))):
            where, _ = lines.find(rf'"{re.escape(name)}"\s*:\s*"')
            begins = _BEGINS.fullmatch(wanted)
            real, version = _locked_as(lock, below, name)
            version = version or (begins[1] if begins else "")
            # Without a version nothing is pinned.
            if version:
                closed = known.get((real, version), OWN if real in own else other)
                pin = Pin(KIND, real, version, where, closed=closed, limit=wanted)
                found.append(pin)
    return found


def _lock_for(
    folder: str, locks: Mapping[str, dict[str, dict[str, Any]]]
) -> tuple[dict[str, dict[str, Any]], str]:
    """Return the lock file for a folder, and the path of the folder in it."""
    above = folder
    while True:
        if above in locks:
            below = posixpath.relpath(folder or ".", above or ".")
            below = "" if below == "." else below
            if below in locks[above]:
                return locks[above], below
        if not above:
            return {}, ""
        above = posixpath.dirname(above)


def _locked_as(
    lock: Mapping[str, dict[str, Any]], below: str, name: str
) -> tuple[str, str]:
    """Return the name and the version of a package in a lock file.

    A project can choose a name of its own for a package. A link has no version.
    """
    for path in (posixpath.join(below, _MODULES, name), f"{_MODULES}{name}"):
        one = lock.get(path, {})
        if isinstance(version := one.get("version"), str) and not one.get("link"):
            return str(one.get("name") or name), version
    return name, ""


def named(files: Files) -> dict[tuple[str, str], str]:
    """Return what each ``package.json`` allows, by its file and the package."""
    return {
        (file, name): wanted
        for file in files.like(r"package\.json")
        for name, wanted in _wanted(_json(files.text(file)))
    }


def _wanted(data: Mapping[str, Any]) -> Iterator[tuple[str, str]]:
    for field in _FIELDS:
        given = data.get(field)
        for name, wanted in given.items() if isinstance(given, dict) else ():
            if isinstance(wanted, str):
                yield name, wanted


def ask(
    asking: Asking, pins: Iterable[Pin], now: datetime
) -> dict[Pin, Newer | NoAnswerError]:
    """Return what there is for each package, or why nothing is known."""
    those = [one for one in pins if not one.closed]
    names = [one.name for one in those]
    answers, missing = asking.many(lambda name: _ask(asking, name), names)
    return {
        pin: missing[pin.name]
        if pin.name in missing
        else _newer(pin, answers[pin.name], now)
        for pin in those
    }


def _ask(asking: Asking, name: str) -> dict[str, Any]:
    if not _NAME.fullmatch(name.lower()) or len(name) > 214:
        raise NoAnswerError("this is no name of a package")
    answer = asking.ask(_PUBLIC + name.replace("/", "%2f"), accept=_SHORT).data()
    if not isinstance(answer, dict) or not isinstance(answer.get("versions"), dict):
        raise NoAnswerError("registry.npmjs.org answered something unreadable")
    return answer


def _newer(pin: Pin, answer: Mapping[str, Any], now: datetime) -> Newer:
    versions, tags = answer["versions"], answer.get("dist-tags")
    # What its authors recommend. Later ones can be there for a trial.
    latest = Numbered.read(str(tags.get("latest"))) if isinstance(tags, dict) else None
    there = [
        one
        for one, about in versions.items()
        if isinstance(about, dict) and "deprecated" not in about
    ]
    if latest is not None and not latest.after:
        read = [one for one in map(Numbered.read, there) if one is not None]
        there = [one.text for one in read if one.numbers <= latest.numbers]
    near, newest = newer_alike(pin.version, there)
    notes = []
    today = versions.get(pin.version)
    if isinstance(today, dict) and "deprecated" in today:
        notes.append("its author gave up this version")
    if (near or newest) and is_young(_day(answer.get("modified")), now):
        notes.append("something changed there in the last three days")
    last = newest or near
    page = f"https://www.npmjs.com/package/{pin.name}" + (f"/v/{last}" if last else "")
    return Newer(near or "", newest or "", tuple(notes), page)


def _day(given: Any) -> datetime | None:
    try:
        day = datetime.fromisoformat(given)
    except (TypeError, ValueError):
        return None
    return day if day.tzinfo else None


def _json(text: str) -> dict[str, Any]:
    try:
        data = json.loads(text)
    except (ValueError, RecursionError):
        return {}
    return data if isinstance(data, dict) else {}
