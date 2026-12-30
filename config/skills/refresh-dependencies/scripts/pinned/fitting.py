"""Work out which versions of its packages fit a project.

This is an estimate and no solver. Each package takes the newest version that the
project and the other packages allow. Where two contradict each other, the one that asks
for more goes back. The tool that writes the lock file has the last word.
"""

from __future__ import annotations

from collections.abc import Iterable, Mapping
from dataclasses import dataclass
from datetime import datetime
from typing import Final

from pinned.python_index import PythonIndex, Release
from pinned.python_projects import Limit, Pinned, Project
from pinned.python_versions import Range, Version, may_hold

_ROUNDS: Final = 12
# A first number from here on is a year and no major version.
_FIRST_YEAR: Final = 1990


@dataclass(frozen=True)
class Fit:
    """What can become of a package that the project pins."""

    pinned: Pinned
    # The newest release that fits, when it is newer than the version of today.
    fits: Release | None = None
    # The newest release of all, when it does not fit, and what holds it back.
    newest: Release | None = None
    held_by: tuple[str, ...] = ()


@dataclass(frozen=True)
class _Bound:
    """What somebody allows of a package, and who that is."""

    range: Range
    who: str
    # The package that needs it. The project itself has no name here.
    holder: str = ""


class Fitting:
    """Lets the packages of one project go forward together."""

    def __init__(self, project: Project, index: PythonIndex, running: Version) -> None:
        self._project, self._index = project, index
        self.python = _newest_python(project.python, running)
        self._overridden = {one.name for one in project.overrides}
        own = [one for one in project.limits if one.name not in self._overridden]
        self._own: dict[str, list[_Bound]] = {}
        # The extras of a package that somebody needs. More can come with each round.
        self._extras: dict[str, set[str]] = {}
        for limit in (*own, *project.overrides):
            self._own.setdefault(limit.name, []).extend(self._bounds(limit))
            self._extras.setdefault(limit.name, set()).update(limit.requirement.extras)
        self._usable: dict[str, list[Release]] = {}
        # Up to where a package can go, since what comes later needs too much.
        self._ends: dict[str, tuple[Version, str]] = {}

    def fits(self) -> dict[str, Fit]:
        """Return what can become of the packages that the project pins.

        A package that the Python in question does not need then has none.
        """
        chosen: dict[str, Version] = {}
        needed: dict[str, list[_Bound]] = {}
        for _ in range(_ROUNDS):
            before = (chosen, dict(self._ends), sum(map(len, self._extras.values())))
            chosen, needed = self._walk(needed)
            for name, bounds in needed.items():
                if not self._best(name, bounds):
                    self._send_back(name, bounds, chosen)
            if before == (chosen, self._ends, sum(map(len, self._extras.values()))):
                break
        pinned = self._project.pinned
        return {
            name: self._fit(pinned[name], version, needed.get(name, []))
            for name, version in chosen.items()
            if name in pinned and self._index.releases(name)
        }

    def _walk(
        self, needed: Mapping[str, list[_Bound]]
    ) -> tuple[dict[str, Version], dict[str, list[_Bound]]]:
        """Choose a version of each package, from what the project names to the rest.

        What the versions need of each other counts in the next round.
        """
        chosen: dict[str, Version] = {}
        found: dict[str, list[_Bound]] = {}
        level = sorted(self._own)
        while level:
            self._index.load(name for name in level if not self._is_closed(name))
            for name in level:
                # Where the others contradict each other, they do not count this time.
                version = self._best(name, needed.get(name, [])) or self._best(name, ())
                if version := version or self._today(name):
                    chosen[name] = version
            there = [(name, chosen[name]) for name in level if name in chosen]
            self._index.load_needs(one for one in there if self._index.releases(one[0]))
            following: dict[str, None] = {}
            for holder, version in there:
                for name, bound in self._needs(holder, version):
                    found.setdefault(name, []).append(bound)
                    if name not in chosen:
                        following[name] = None
            level = list(following)
        return chosen, found

    def _is_closed(self, name: str) -> bool:
        pinned = self._project.pinned.get(name)
        if pinned is not None:
            return bool(pinned.closed)
        # What only the project names is one of its own parts.
        return name in self._own or name in self._project.closed

    def _today(self, name: str) -> Version | None:
        pinned = self._project.pinned.get(name)
        return None if pinned is None else pinned.version

    def _bounds(self, limit: Limit) -> list[_Bound]:
        """Return what the project itself allows of a package."""
        allowed = limit.requirement.range
        if allowed is None or not allowed.clauses:
            return []
        if self._project.is_list and allowed.exact is not None:
            return [_near(allowed.exact, limit.where)]
        if not may_hold(limit.requirement.condition, self.python):
            return []
        return [_Bound(allowed, f"the project allows `{allowed}`, {limit.where}")]

    def _needs(self, holder: str, version: Version) -> list[tuple[str, _Bound]]:
        """Return what a version of a package needs of others."""
        pinned = self._project.pinned
        if not self._index.releases(holder):
            # Nobody is asked for it. Its names stand in the lock file.
            names = pinned[holder].needs if holder in pinned else ()
            return [(name, _Bound(Range(), "", holder)) for name in names]
        extras = self._extras.setdefault(holder, set())
        needs = []
        for one in self._index.needs(holder, version):
            if self._project.is_list and one.name not in pinned:
                continue
            if may_hold(one.condition, self.python, extras):
                self._extras.setdefault(one.name, set()).update(one.extras)
                allowed = Range() if one.name in self._overridden else one.range
                who = f"{holder} {version} needs `{allowed}`"
                needs.append((one.name, _Bound(allowed or Range(), who, holder)))
        return needs

    def _there(self, name: str) -> list[Version]:
        """Return the versions that the project can take, from the one of today on."""
        if name not in self._usable:
            self._usable[name] = self._usable_of(name)
        now, end = self._today(name), self._ends.get(name)
        newer = [one.version for one in self._usable[name]]
        within = [one for one in newer if end is None or one <= end[0]]
        return within if now is None else [now, *within]

    def _all(self, name: str) -> list[Version]:
        return [one.version for one in self._index.releases(name)]

    def _usable_of(self, name: str) -> list[Release]:
        before, now = self._before(name), self._today(name)
        published = _published(self._index.releases(name), self._own.get(name, []))
        return [
            one
            for one in published
            if (now is None or one.version > now)
            and one.python.allows(self.python)
            and (before is None or one.day is None or one.day < before)
        ]

    def _before(self, name: str) -> datetime | None:
        return self._project.before_of.get(name, self._project.before)

    def _best(self, name: str, needed: Iterable[_Bound]) -> Version | None:
        """Return the newest version that all allow, if there is one."""
        bounds, there = [*self._own.get(name, []), *needed], self._there(name)
        return next((one for one in reversed(there) if _all_allow(bounds, one)), None)

    def _send_back(
        self, name: str, bounds: list[_Bound], chosen: Mapping[str, Version]
    ) -> None:
        """Let those go back that need more of a package than the others allow."""
        now, there = self._today(name), self._there(name)
        fine = [one for one in bounds if now and one.range.allows(now)]
        others = [*self._own.get(name, []), *fine]
        newer = [one for one in bounds if one not in fine]

        def reach(bound: _Bound) -> int:
            allowed = [at for at, one in enumerate(there) if bound.range.allows(one)]
            return allowed[-1] if allowed else len(there)

        # The one that reaches least cannot go further. The others follow it.
        for bound in sorted(newer, key=reach):
            if any(_all_allow([*others, bound], one) for one in there):
                others.append(bound)
            else:
                self._go_back(bound.holder, name, others, chosen[bound.holder])

    def _go_back(
        self, holder: str, name: str, others: list[_Bound], last: Version
    ) -> None:
        """Find the newest version of a package that needs not too much of another."""
        there = [one for one in self._there(holder) if one <= last]
        # The first one is that of today, and the project works with it.
        good, bad = 0, len(there) - 1
        if bad < 1 or not self._too_much(holder, there[bad], name, others):
            return
        # What comes later needs more. So halving finds the place with few questions.
        while bad - good > 1:
            middle = (good + bad) // 2
            if self._too_much(holder, there[middle], name, others):
                bad = middle
            else:
                good = middle
        why = self._too_much(holder, there[bad], name, others)
        self._ends[holder] = (there[good], why)

    def _too_much(
        self, holder: str, version: Version, name: str, others: list[_Bound]
    ) -> str:
        """Say why a version needs more of a package than there is, or nothing."""
        own = [
            bound for needed, bound in self._needs(holder, version) if needed == name
        ]
        there = self._there(name)
        first = [at for at, one in enumerate(there) if _all_allow(own, one)]
        second = [at for at, one in enumerate(there) if _all_allow(others, one)]
        if not own or set(first) & set(second):
            return ""
        if first and second and first[-1] < second[-1]:
            # It needs an older one. So the version itself is too old.
            return ""
        text = own[0].who.replace("`", f"`{name}", 1)
        if name in self._ends:
            return f"{text}, and {name} goes no further than {self._ends[name][0]}"
        against = [one.who for one in others if not _overlap(one, own, self._all(name))]
        return f"{text}, and {against[0]}" if against else text

    def _fit(self, pinned: Pinned, chosen: Version, needed: list[_Bound]) -> Fit:
        name, releases = pinned.name, self._index.releases(pinned.name)
        own, before = self._own.get(name, []), self._before(name)
        fits = next((one for one in releases if one.version == chosen), None)
        fits = fits if chosen > pinned.version else None
        newest = _published(releases, own)[-1]
        if newest.version <= chosen:
            return Fit(pinned, fits)
        held_by = [
            one.who for one in (*own, *needed) if not one.range.allows(newest.version)
        ]
        if name in self._ends:
            held_by.append(self._ends[name][1])
        if before is not None and newest.day is not None and newest.day >= before:
            held_by.append(f"the project leaves out what came after {before:%Y-%m-%d}")
        if not newest.python.allows(self.python):
            held_by.append(f"it needs Python `{newest.python}`")
        return Fit(pinned, fits, newest, tuple(filter(None, held_by)))


def _all_allow(bounds: Iterable[_Bound], version: Version) -> bool:
    return all(one.range.allows(version) for one in bounds)


def _overlap(one: _Bound, others: list[_Bound], there: list[Version]) -> bool:
    """Say whether a bound leaves something of what others need."""
    return any(_all_allow([one, *others], version) for version in there)


def _published(releases: list[Release], bounds: list[_Bound]) -> list[Release]:
    """Return the releases that are meant for all.

    One that came out before a release counts when the project names one, or when there
    is no other.
    """
    there = [one for one in releases if not one.withdrawn] or releases
    if any(one.range.names_early for one in bounds):
        return there
    return [one for one in there if not one.version.is_early] or there


def _near(exact: Version, where: str) -> _Bound:
    """Return what a list allows that names one exact version.

    Any other version changes the list. A step inside the same major version counts as
    fitting. A year at the beginning is no major version.
    """
    who = f"the list names exactly `{exact}`, {where}"
    if exact.release[0] >= _FIRST_YEAR:
        return _Bound(Range(), who)
    near = Range.read(f">={exact.public},<{exact.epoch}!{exact.release[0] + 1}")
    return _Bound(near or Range(), who)


def _newest_python(allowed: Range, running: Version) -> Version:
    """Return the Python that counts: the one that runs here, if the project has it."""
    if allowed.allows(running):
        return running
    major, minor = running.release[:2]
    for other in range(minor + 5, -1, -1):
        python = Version((major, other, 99))
        if allowed.allows(python):
            return python
    return running
