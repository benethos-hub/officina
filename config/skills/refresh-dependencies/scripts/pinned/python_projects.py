"""Find what a repository pins of Python packages, and what limits it sets."""

from __future__ import annotations

import posixpath
import re
import tomllib
from collections.abc import Iterable, Iterator, Mapping
from dataclasses import dataclass, field, replace
from datetime import UTC, datetime, timedelta
from typing import Any, Final

from pinned.pins import OWN
from pinned.python_versions import Range, Requirement, Version, normal_name
from pinned.repository import Files, Lines

_PUBLIC: Final = "https://pypi.org/simple"
_SOURCES: Final = {
    "git": "it comes from a Git repository",
    "url": "it comes from an address",
    "path": "it comes from a file",
    "directory": "it comes from a folder",
}
_OTHER_INDEX: Final = "it comes from another index than pypi.org"
_MAYBE_OTHER: Final = "the project names another index than pypi.org"
# Such as P1W, P30D and PT12H.
_SPAN: Final = re.compile(r"P(?:(\d{1,5})W)?(?:(\d{1,5})D)?(?:T(?:(\d{1,6})H)?.*)?")
_OTHER_INDEX_OPTION: Final = re.compile(
    r"\s*(?:-i|-f|--index-url|--extra-index-url|--find-links)[ =]*(\S+)"
)
# The name of a package in the files setup.py and setup.cfg.
_NAME_IN_SETUP: Final = re.compile(
    r"(?:^|[\s(,])name\s*=\s*[\"']?([\w.-]+)", re.MULTILINE
)


@dataclass(frozen=True)
class Limit:
    """What a file of the repository allows of a package."""

    requirement: Requirement
    where: str
    remark: str = ""

    @property
    def name(self) -> str:
        return self.requirement.name

    @property
    def allowed(self) -> str:
        """Return the versions that it allows. Nothing stands for all of them."""
        return str(self.requirement.range or "")


@dataclass(frozen=True)
class Pinned:
    """A package that a file pins."""

    name: str
    # The last one is for the newest Python. Others can be there for an older one.
    versions: tuple[Version, ...]
    # Why nobody is asked for it.
    closed: str = ""
    # The packages that it needs, as the lock file names them.
    needs: tuple[str, ...] = ()

    @property
    def version(self) -> Version:
        return self.versions[-1]


@dataclass
class Project:
    """What one lock file, one list or one ``pyproject.toml`` says of its packages."""

    file: str
    python: Range = field(default_factory=Range)
    pinned: dict[str, Pinned] = field(default_factory=dict)
    limits: list[Limit] = field(default_factory=list)
    # What takes the place of every other limit on the same package.
    overrides: list[Limit] = field(default_factory=list)
    # What is needed to build the project. No lock file holds it.
    to_build: list[Limit] = field(default_factory=list)
    # From when on a release is too young for the project.
    before: datetime | None = None
    # The same for single packages. Nothing means that no release is too young.
    before_of: dict[str, datetime | None] = field(default_factory=dict)
    # Packages without a pinned version that nobody is asked for, with the reason.
    closed: dict[str, str] = field(default_factory=dict)
    # A list names one exact version of each package.
    is_list: bool = False
    # A lock file holds everything that the project needs. The other two do not.
    is_locked: bool = False

    @property
    def direct(self) -> set[str]:
        """Return the packages that the project itself names."""
        return {one.name for one in (*self.limits, *self.overrides)}

    def close(self, names: Iterable[str], why: str) -> None:
        """Let nobody be asked for some packages.

        A lock file says where each package comes from, and that counts more.
        """
        self.closed = dict.fromkeys(names, why) | self.closed
        if not self.is_locked:
            self.pinned = {
                name: replace(one, closed=self.closed.get(name, one.closed))
                for name, one in self.pinned.items()
            }


def python_projects(files: Files, now: datetime) -> list[Project]:
    """Return everything that names Python packages and that the program can read."""
    projects: list[Project] = []
    members: set[str] = set()
    for name in files.like(r"uv\.lock"):
        project, seen = _locked(files, name, now)
        projects.append(project)
        members |= seen
    for name in files.like(r"pyproject\.toml"):
        if name not in members:
            projects.append(_unlocked(files, name))
    for name in files.like(r".+\.(txt|in)"):
        if (listed := _list(name, files.text(name))) is not None:
            projects.append(listed)
    own = _own_names(files)
    for project in projects:
        project.close(own, OWN)
    return [one for one in projects if one.pinned or one.limits or one.to_build]


def _own_names(files: Files) -> set[str]:
    """Return what the packages of the repository itself are called."""
    names = set()
    for file in files.like(r"pyproject\.toml"):
        data = _toml(files.text(file))
        poetry = _table(_table(data.get("tool")).get("poetry"))
        names |= {
            _text(one.get("name")) for one in (_table(data.get("project")), poetry)
        }
    for file in files.like(r"setup\.(py|cfg)"):
        names |= set(_NAME_IN_SETUP.findall(files.text(file)))
    return {normal_name(one) for one in names if one}


def _locked(files: Files, name: str, now: datetime) -> tuple[Project, set[str]]:
    """Return what a lock file of uv holds, and the ``pyproject.toml`` it is made of."""
    lock = _toml(files.text(name))
    folder = posixpath.dirname(name)
    project = Project(name, Range.read(_text(lock.get("requires-python"))) or Range())
    project.is_locked = True
    options = _table(lock.get("options")) if _leaves_out_young(files, folder) else {}
    project.before = _moment(options, now)
    for one, given in _table(options.get("exclude-newer-package")).items():
        project.before_of[normal_name(one)] = (
            _moment(given, now, "timestamp", "span")
            if isinstance(given, dict)
            else _day(given)
        )
    places = {posixpath.join(folder, "pyproject.toml")}
    found: dict[str, list[Pinned]] = {}
    for package in _tables(lock.get("package")):
        source = _table(package.get("source"))
        own = source.get("virtual", source.get("editable"))
        if isinstance(own, str):
            # Its folder can also lie outside of the repository.
            project.close([normal_name(_text(package.get("name")))], OWN)
            at = posixpath.join(folder, own, "pyproject.toml")
            places.add(posixpath.normpath(at))
        elif (pinned := _package(package, source)) is not None:
            found.setdefault(pinned.name, []).append(pinned)
    for package_name, those in found.items():
        project.pinned[package_name] = Pinned(
            package_name,
            tuple(sorted({each.version for each in those})),
            next((each.closed for each in those if each.closed), ""),
            tuple(sorted({need for each in those for need in each.needs})),
        )
    for place in sorted(places):
        _take_limits(project, place, files.text(place))
    return project, places


def _leaves_out_young(files: Files, folder: str) -> bool:
    """Say whether a project leaves out young releases.

    The lock file keeps the day also when the settings do not name it any more. Then it
    does not count at the next upgrade.
    """
    uv = _toml(files.text(posixpath.join(folder, "uv.toml")))
    data = _toml(files.text(posixpath.join(folder, "pyproject.toml")))
    uv |= _table(_table(data.get("tool")).get("uv"))
    return any(one.startswith("exclude-newer") for one in uv)


def _package(package: Mapping[str, Any], source: Mapping[str, Any]) -> Pinned | None:
    version = Version.read(_text(package.get("version")))
    name = normal_name(_text(package.get("name")))
    if version is None or not name:
        return None
    closed = next((why for kind, why in _SOURCES.items() if kind in source), "")
    if not closed and _text(source.get("registry")).rstrip("/") != _PUBLIC:
        closed = _OTHER_INDEX
    needs = [package.get("dependencies")]
    needs += _table(package.get("optional-dependencies")).values()
    names = {_text(one.get("name")) for those in needs for one in _tables(those)}
    return Pinned(name, (version,), closed, tuple(map(normal_name, sorted(names))))


def _unlocked(files: Files, name: str) -> Project:
    text = files.text(name)
    about = _table(_toml(text).get("project"))
    project = Project(name, Range.read(_text(about.get("requires-python"))) or Range())
    _take_limits(project, name, text)
    for limit in project.limits:
        exact = limit.requirement.range and limit.requirement.range.exact
        if exact:
            why = project.closed.get(limit.name, "")
            project.pinned[limit.name] = Pinned(limit.name, (exact,), why)
    return project


def _take_limits(project: Project, name: str, text: str) -> None:
    """Add what a ``pyproject.toml`` allows of the packages that it names."""
    data, lines = _toml(text), Lines(name, text)
    about, uv = _table(data.get("project")), _table(_table(data.get("tool")).get("uv"))
    normal = [
        about.get("dependencies"),
        *_table(about.get("optional-dependencies")).values(),
        *_table(data.get("dependency-groups")).values(),
        uv.get("dev-dependencies"),
        uv.get("constraint-dependencies"),
    ]
    for texts in normal:
        project.limits += _limits(texts, lines)
    project.overrides += _limits(uv.get("override-dependencies"), lines)
    build = _limits(_table(data.get("build-system")).get("requires"), lines)
    project.to_build += build
    for package, why in _closed(data, uv, [one.name for one in build + project.limits]):
        project.closed.setdefault(package, why)


def _limits(texts: Any, lines: Lines) -> list[Limit]:
    limits = []
    # A group can take in another one with a table. That one is read by itself.
    for text in _texts(texts):
        requirement = Requirement.read(text)
        if requirement is not None:
            quoted = re.escape(text).replace('"', r'\\?"')
            limits.append(Limit(requirement, *lines.find(rf"[\"']{quoted}[\"']")))
    return limits


def _closed(
    data: Mapping[str, Any], uv: Mapping[str, Any], names: list[str]
) -> Iterator[tuple[str, str]]:
    """Return the packages of a project that may come from another place."""
    sources = {normal_name(one): of for one, of in _table(uv.get("sources")).items()}
    other = [uv.get("index-url"), *_texts(uv.get("extra-index-url"))]
    other += [
        one.get("url")
        for one in _tables(uv.get("index"))
        # One that is explicit holds only what names it.
        if not one.get("explicit")
    ]
    tool = _table(data.get("tool"))
    for another in ("poetry", "pdm"):
        other += [
            one.get("url") for one in _tables(_table(tool.get(another)).get("source"))
        ]
    private = any(one and _text(one).rstrip("/") != _PUBLIC for one in other)
    for name in names:
        if name in sources:
            yield name, "the project names a source of its own for it"
        elif private:
            yield name, _MAYBE_OTHER


def _list(name: str, text: str) -> Project | None:
    """Return what a list for pip holds, such as ``requirements.txt``.

    A text file is one when it holds requirements, comments and options alone.
    """
    project, lines = Project(name, is_list=True), Lines(name, text)
    private = False
    for number, line in _whole_lines(lines.all):
        option = _OTHER_INDEX_OPTION.match(line)
        private |= option is not None and option[1].rstrip("/") != _PUBLIC
        stated = re.split(r"\s(?:#|--hash)", line, maxsplit=1)[0].strip()
        if not stated or stated.startswith(("#", "-")):
            continue
        requirement = Requirement.read(stated)
        if requirement is None or (requirement.range is None and "@" not in stated):
            return None
        limit = Limit(requirement, lines.place(number), lines.remark(number))
        project.limits.append(limit)
        version = requirement.range and requirement.range.exact
        if version:
            project.pinned[limit.name] = Pinned(limit.name, (version,))
    if private:
        project.close(project.direct, _MAYBE_OTHER)
    return project if project.pinned else None


def _whole_lines(lines: list[str]) -> Iterator[tuple[int, str]]:
    """Return the lines of a list with their numbers. A stroke at the end joins two."""
    begin, whole = 0, ""
    for number, line in enumerate(lines):
        begin = begin if whole else number
        whole += line.removesuffix("\\")
        if not line.endswith("\\"):
            yield begin, whole
            whole = ""
    if whole:
        yield begin, whole


def _moment(
    options: Mapping[str, Any],
    now: datetime,
    moment: str = "exclude-newer",
    until_now: str = "exclude-newer-span",
) -> datetime | None:
    """Return from when on a release is too young, as uv writes it with two names."""
    span = _SPAN.fullmatch(_text(options.get(until_now)))
    if span is None:
        return _day(options.get(moment))
    weeks, days, hours = (int(one or 0) for one in span.groups())
    return now - timedelta(weeks=weeks, days=days, hours=hours)


def _day(given: Any) -> datetime | None:
    if isinstance(given, str):
        try:
            given = datetime.fromisoformat(given)
        except ValueError:
            return None
    if not isinstance(given, datetime):
        return None
    return given if given.tzinfo else given.replace(tzinfo=UTC)


def _toml(text: str) -> dict[str, Any]:
    try:
        return tomllib.loads(text)
    except (tomllib.TOMLDecodeError, RecursionError):
        return {}


def _table(given: Any) -> dict[str, Any]:
    return given if isinstance(given, dict) else {}


def _tables(given: Any) -> list[dict[str, Any]]:
    return (
        [one for one in given if isinstance(one, dict)]
        if isinstance(given, list)
        else []
    )


def _texts(given: Any) -> list[str]:
    return (
        [one for one in given if isinstance(one, str)]
        if isinstance(given, list)
        else []
    )


def _text(given: Any) -> str:
    return given if isinstance(given, str) else ""
