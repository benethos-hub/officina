"""Say in short lines what was found out about a repository."""

from __future__ import annotations

from collections.abc import Callable, Iterable, Iterator
from dataclasses import dataclass, field
from typing import Final

from pinned.fitting import Fit
from pinned.measuring import OF_VULNERABILITIES, Loose, Measured, MeasuredProject
from pinned.pins import Newer, Pin, is_young
from pinned.python_index import Release
from pinned.python_projects import Limit
from pinned.python_versions import Version
from pinned.repository import cut
from pinned.steps import Numbered, step
from pinned.vulnerabilities import NODE, PYTHON, Package, Vulnerability

# An agent gets a limited part of what a command prints. So a part of the report gets
# as many lines as fit into that.
_MOST_BYTES: Final = 12_000
_LINES_OF_A_PART: Final = (30, 20, 14, 10, 6, 3)
_MOST_NAMES: Final = 8
_STEPS: Final = ("major", "by date", "minor", "patch")
_LEVELS: Final = ("critical", "high", "moderate", "low", "")
_WHOLE: Final = "The whole list names them."


@dataclass
class _Part:
    """One part of the report."""

    title: str
    # What is said when there is nothing.
    nothing: str
    lines: list[str] = field(default_factory=list)
    # What the whole list alone names, with the words that sum it up.
    others: list[str] = field(default_factory=list)
    summary: str = ""

    def text(self, most: int | None) -> str:
        shown = self.lines[:most]
        text = [f"## {self.title}", "", *shown]
        if left := len(self.lines) - len(shown):
            text.append(f"- and {left} more. {_WHOLE}")
        if not (self.lines or self.others):
            text.append(self.nothing)
        if self.lines and self.others:
            text.append("")
        if self.others and most is None:
            text += [f"{self.summary}:", "", *self.others]
        elif self.others:
            text.append(f"{self.summary}. {_WHOLE}")
        return "\n".join(text)


class Report:
    """The report on one repository, in a short form and as a whole."""

    def __init__(self, found: Measured) -> None:
        self._found = found
        # What a person has to decide has a number, through all parts.
        self._number = 0
        self._numbers: dict[tuple[str, str], int] = {}
        self._parts = [
            self._inside(),
            self._past(),
            self._vulnerable(),
            self._listed(),
            self._unknown(),
        ]

    @property
    def whole(self) -> str:
        return f"# Versions\n\n{self._text(None)}"

    @property
    def short(self) -> str:
        """Return as much of the report as an agent gets to see."""
        texts = (self._text(most) for most in _LINES_OF_A_PART)
        fitting = (one for one in texts if len(one.encode()) <= _MOST_BYTES)
        return next(fitting, self._text(_LINES_OF_A_PART[-1]))

    def _text(self, most: int | None) -> str:
        return "\n\n".join([self._head(), *(one.text(most) for one in self._parts)])

    def _head(self) -> str:
        pythons = {
            one.project.file: ".".join(map(str, one.python.release[:2]))
            for one in self._found.projects
            if one.project.pinned
        }
        head = f"Measured on {self._found.now:%Y-%m-%d}."
        if not pythons:
            return head
        those = [f"Python {one}" for one in dict.fromkeys(pythons.values())]
        if len(those) > 1:
            those = [f"Python {one} in {file}" for file, one in pythons.items()]
        return (
            f"{head} What fits was worked out for {_listed_names(those)}. That is an"
            " estimate. The tool that writes the lock file has the last word."
        )

    def _nothing(self, text: str) -> str:
        """Return words that hold also when something was not asked."""
        if not self._found.unknown:
            return text
        return f"{text} The last part says what was not asked."

    def _numbered(self, text: str, key: tuple[str, str] | None = None) -> str:
        self._number += 1
        if key is not None:
            self._numbers[key] = self._number
        return f"{self._number}. {text}"

    def _inside(self) -> _Part:
        part = _Part("Inside the limits", self._nothing("Nothing newer is known."))
        for one, fit, to, limits in self._moves(lambda fit: fit.fits):
            place, remarks = one.project.file, _remarks(limits)
            if limits:
                place = limits[0].where
            text = f"{self._moving(fit, to)} ({place}){remarks}"
            # A remark can say that the version stays. That is a decision too.
            line = self._numbered(text) if remarks else f"- {text}"
            (part.lines if limits else part.others).append(line)
        count = _count(len(part.others), "package that only others need")
        part.summary = f"{count} can move too"
        return part

    def _past(self) -> _Part:
        part = _Part("Past a limit", self._nothing("Nothing newer is known."))
        for one, fit, to, limits in self._moves(lambda fit: fit.newest):
            text = f"{self._held(fit, to)}{_remarks(limits)}"
            text += f". {_page(fit.pinned.name, to.version)}"
            if limits:
                key = (one.project.file, fit.pinned.name)
                part.lines.append(self._numbered(text, key))
            else:
                part.others.append(f"- {text}")
        for loose in self._found.loose:
            part.lines.append(self._numbered(self._loose(loose)))
        count = _count(len(part.others), "package that only others need")
        part.summary = f"{count} cannot move further"
        return part

    def _moves(
        self, release: Callable[[Fit], Release | None]
    ) -> Iterator[tuple[MeasuredProject, Fit, Release, list[Limit]]]:
        """Return the packages that can move, the largest steps first.

        With each one come the release that is meant and the limits of the project.
        """
        for one in self._found.projects:
            limits: dict[str, list[Limit]] = {}
            for limit in (*one.project.limits, *one.project.overrides):
                limits.setdefault(limit.name, []).append(limit)
            moving = [(fit, to) for fit in one.fits.values() if (to := release(fit))]
            moving.sort(key=lambda move: _order(*move))
            for fit, to in moving:
                yield one, fit, to, limits.get(fit.pinned.name, [])

    def _moving(self, one: Fit, to: Release) -> str:
        today = one.pinned.version
        text = f"{one.pinned.name}: {today} -> {to.version}, {_step(today, to.version)}"
        return text + self._released(to)

    def _released(self, release: Release) -> str:
        if release.day is None:
            return ""
        young = ", younger than three days" * is_young(release.day, self._found.now)
        return f", released {release.day:%Y-%m-%d}{young}"

    def _held(self, one: Fit, newest: Release) -> str:
        fits = f"Up to {one.fits.version} fits" if one.fits else "It does not fit"
        return f"{self._moving(one, newest)}. {fits}: {_why(one)}"

    def _loose(self, loose: Loose) -> str:
        limit, newest = loose.limit, loose.newest
        more = f" and in {_count(loose.more, 'other place')}" if loose.more else ""
        return (
            f"{limit.name}: {newest.version} is the newest{self._released(newest)}."
            f" The project allows `{limit.allowed}`, {limit.where}{more}"
            f"{_remarks([limit])}. {_page(limit.name, newest.version)}"
        )

    def _vulnerable(self) -> _Part:
        part = _Part(
            "Known vulnerabilities", "None is known for the versions of today."
        )
        for package, known in sorted(self._found.vulnerable.items(), key=_by_level):
            part.lines.append(self._known(package, known))
        noted = [one for those in self._found.unknown.values() for one in those]
        if any(OF_VULNERABILITIES in one for one in noted):
            part.nothing = "None was found, but not everything could be asked."
        return part

    def _known(self, package: Package, known: list[Vulnerability]) -> str:
        level = f", {known[0].level}" if known[0].level else ""
        worst = f", the worst one{level[1:]}" if level and len(known) > 1 else level
        kind = " (Node)" if package.of == NODE else ""
        mending, needs_decision = self._mending(package, known)
        text = (
            f"{cut(package.name, 100)} {package.version}{kind}: {len(known)} known"
            f"{worst}. {mending} https://osv.dev/vulnerability/{known[0].name}"
        )
        if len(known) > 1:
            text += f", also {_listed_names([one.name for one in known[1:]], most=3)}"
        return self._numbered(text) if needs_decision else f"- {text}"

    def _mending(
        self, package: Package, known: list[Vulnerability]
    ) -> tuple[str, bool]:
        """Say which version mends all of them, and whether that needs a decision."""
        ends = [one.mended_in for one in known if one.mended_in is not None]
        if not ends:
            return "No version is known that mends it.", False
        last = max(ends)
        those = "all of them" if len(ends) == len(known) else f"{len(ends)} of them"
        text = f"{last} mends {those if len(known) > 1 else 'it'}"
        for one in self._found.projects:
            fit = one.fits.get(package.name)
            if (
                package.of != PYTHON
                or fit is None
                or str(fit.pinned.version) != package.version
            ):
                continue
            if fit.fits is not None and fit.fits.version >= last:
                return f"{text} and lies inside the limits.", False
            if number := self._numbers.get((one.project.file, package.name)):
                return f"{text} and lies past a limit, see number {number}.", False
            return f"{text} and lies past a limit: {_why(fit)}.", True
        return f"{text}.", False

    def _listed(self) -> _Part:
        part = _Part("Only listed", self._nothing("Nothing newer is known."))
        same: dict[tuple[str, str, str], list[Pin]] = {}
        for pin in self._found.pins:
            same.setdefault((pin.title, pin.version, pin.checksum), []).append(pin)
        for pins in same.values():
            newer = self._found.pins[pins[0]]
            if newer.near or newer.newest or newer.notes:
                part.lines.append(self._numbered(_only_listed(pins, newer)))
            else:
                part.others.append(f"- {pins[0].title} ({_places(pins, most=None)})")
        count = _count(len(part.others), "other")
        part.summary = f"{count} can stay as they are" if len(part.others) > 1 else ""
        part.summary = part.summary or "1 other can stay as it is"
        return part

    def _unknown(self) -> _Part:
        part = _Part("Not asked, or without an answer", "Everything was asked.")
        for why, those in self._found.unknown.items():
            names = [cut(one, 160) for one in those]
            part.lines.append(f"- {why}: {_listed_names(names, _MOST_NAMES)}")
        return part


def _only_listed(pins: list[Pin], newer: Newer) -> str:
    pin = pins[0]
    text = f"{pin.title} ({_places(pins, most=2)})"
    last = newer.newest or newer.near
    if last:
        text += f": {last} is the newest{_step_of(pin, last)}"
    if newer.near and newer.near != last:
        text += f", and {newer.near} is newer too{_step_of(pin, newer.near)}"
    notes = [f"The project allows `{one}`" for one in _different(pins, "limit")]
    notes += [_upper(one) for one in newer.notes]
    notes += [f'The project remarks: "{one}"' for one in _different(pins, "remark")]
    return ". ".join([text, *notes, newer.page]).removesuffix(". ")


def _step_of(pin: Pin, tag: str) -> str:
    now, then = Numbered.read(pin.version), Numbered.read(tag)
    return f", {step(now.numbers, then.numbers)}" if now and then else ""


def _different(those: Iterable[Pin | Limit], field_name: str) -> list[str]:
    """Return the different texts of a field, without a full stop at their ends."""
    texts = (getattr(one, field_name).rstrip(".") for one in those)
    return [one for one in dict.fromkeys(texts) if one]


def _places(pins: list[Pin], most: int | None) -> str:
    return _listed_names([one.where for one in pins], most)


def _why(one: Fit) -> str:
    return "; ".join(one.held_by) or "the program does not see what holds it back"


def _remarks(limits: Iterable[Limit]) -> str:
    remarks = _different(limits, "remark")
    return "".join(f'. The project remarks: "{one}"' for one in remarks)


def _order(one: Fit, to: Release) -> tuple[int, str]:
    kind = _step(one.pinned.version, to.version)
    return _STEPS.index(kind), one.pinned.name


def _by_level(one: tuple[Package, list[Vulnerability]]) -> tuple[int, str]:
    package, known = one
    return _LEVELS.index(known[0].level), package.name


def _step(old: Version, new: Version) -> str:
    return "major" if new.epoch > old.epoch else step(old.release, new.release)


def _page(name: str, version: Version) -> str:
    return f"https://pypi.org/project/{name}/{version}/"


def _listed_names(names: list[str], most: int | None = 5) -> str:
    more = "" if most is None else f" and {len(names) - most} more"
    return ", ".join(names[:most]) + more * (most is not None and len(names) > most)


def _count(number: int, what: str) -> str:
    """Return a number with a word, such as "2 packages that only others need"."""
    first, blank, rest = what.partition(" that ")
    return f"{number} {first}{'' if number == 1 else 's'}{blank}{rest}"


def _upper(text: str) -> str:
    return text[:1].upper() + text[1:]
