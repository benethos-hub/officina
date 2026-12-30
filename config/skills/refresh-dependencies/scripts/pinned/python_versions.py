"""Versions of Python packages, and which of them a requirement allows.

The rules are those of the specifications for Python packages: on versions, on the
requirements of a package and on the conditions of a requirement.
"""

from __future__ import annotations

import re
from collections.abc import Collection
from dataclasses import dataclass, replace
from functools import cached_property, total_ordering
from math import inf
from typing import Any, Final

_MOST_CHARACTERS: Final = 100
_VERSION: Final = re.compile(
    r"v?(?:(?P<epoch>\d+)!)?(?P<release>\d+(?:\.\d+)*)"
    r"(?:[-_.]?(?P<pre>alpha|a|beta|b|preview|pre|c|rc)[-_.]?(?P<pre_number>\d*))?"
    r"(?:-(?P<after>\d+)|[-_.]?(?P<post>post|rev|r)[-_.]?(?P<post_number>\d*))?"
    r"(?:[-_.]?(?P<dev>dev)[-_.]?(?P<dev_number>\d*))?"
    r"(?:\+(?P<local>[a-z0-9]+(?:[-_.][a-z0-9]+)*))?",
    re.ASCII | re.IGNORECASE,
)
# Every word for a version before the release is one of three.
_PRE: Final = {"alpha": "a", "beta": "b", "c": "rc", "pre": "rc", "preview": "rc"}
_CLAUSE: Final = re.compile(r"(===|~=|==|!=|<=|>=|<|>)\s*([^\s,]+)")
_REQUIREMENT: Final = re.compile(
    r"\s*(?P<name>[a-z0-9](?:[a-z0-9._-]*[a-z0-9])?)\s*(?:\[(?P<extras>[^\]]*)\])?"
    r"\s*(?P<rest>[^;]*?)\s*(?:;(?P<condition>.*))?",
    re.ASCII | re.IGNORECASE | re.DOTALL,
)
_WORD: Final = re.compile(r"\s*([()]|'[^']*'|\"[^\"]*\"|[<>=!~]+|[A-Za-z_][\w.]*)")
# What stands on the left side when the version stands on the right one.
_TURNED: Final = {"<": ">", "<=": ">=", ">": "<", ">=": "<="}
_MOST_BRACKETS: Final = 50


def normal_name(name: str) -> str:
    """Return the one form of a name that the index of the packages knows."""
    return re.sub(r"[-_.]+", "-", name).lower()


@total_ordering
@dataclass(frozen=True, eq=False)
class Version:
    """A version of a Python package. Two that differ in zeros at the end are equal."""

    release: tuple[int, ...]
    epoch: int = 0
    pre: tuple[str, int] | None = None
    post: int | None = None
    dev: int | None = None
    local: tuple[str, ...] = ()

    @classmethod
    def read(cls, text: str) -> Version | None:
        """Return the version that a text names, or nothing when it names none."""
        found = _VERSION.fullmatch(text.strip()[: _MOST_CHARACTERS + 1])
        if found is None or len(text) > _MOST_CHARACTERS:
            return None
        pre, after = found["pre"], found["after"]
        name = _PRE.get(pre.lower(), pre.lower()) if pre else ""
        return cls(
            tuple(int(one) for one in found["release"].split(".")),
            int(found["epoch"] or 0),
            (name, int(found["pre_number"] or 0)) if pre else None,
            int(after or found["post_number"] or 0) if after or found["post"] else None,
            int(found["dev_number"] or 0) if found["dev"] else None,
            tuple(re.split(r"[-_.]", (found["local"] or "").lower()))
            * bool(found["local"]),
        )

    def __str__(self) -> str:
        text = f"{self.epoch}!" if self.epoch else ""
        text += ".".join(str(one) for one in self.release)
        text += "" if self.pre is None else f"{self.pre[0]}{self.pre[1]}"
        text += "" if self.post is None else f".post{self.post}"
        text += "" if self.dev is None else f".dev{self.dev}"
        return text + (f"+{'.'.join(self.local)}" if self.local else "")

    @cached_property
    def _key(self) -> tuple[Any, ...]:
        release = self.release
        while len(release) > 1 and not release[-1]:
            release = release[:-1]
        # One for developers alone comes before the first alpha, and a release last.
        alone = self.post is None and self.dev is not None
        return (
            self.epoch,
            release,
            self.pre or (("", 0) if alone else ("z", 0)),
            -1 if self.post is None else self.post,
            inf if self.dev is None else self.dev,
            tuple((1, int(p), "") if p.isdigit() else (0, 0, p) for p in self.local),
        )

    def __eq__(self, other: object) -> bool:
        return isinstance(other, Version) and self._key == other._key

    def __lt__(self, other: Version) -> bool:
        return bool(self._key < other._key)

    def __hash__(self) -> int:
        return hash(self._key)

    @property
    def is_early(self) -> bool:
        """Say whether it came out before a release."""
        return self.pre is not None or self.dev is not None

    @property
    def public(self) -> Version:
        return replace(self, local=()) if self.local else self

    @property
    def base(self) -> Version:
        return Version(self.release, self.epoch)

    def begins_with(self, other: Version) -> bool:
        """Say whether the numbers of another version are the first ones of this."""
        count = len(other.release)
        filled = (*self.release, *([0] * count))[:count]
        return self.epoch == other.epoch and filled == other.release


@dataclass(frozen=True)
class _Clause:
    sign: str
    version: Version
    text: str
    # Stands for ``.*`` at the end.
    open: bool = False

    def allows(self, version: Version) -> bool:
        wanted, public = self.version, version.public
        match self.sign:
            case "===":
                return str(version) == self.text.lower()
            case "==" | "!=":
                alike = (
                    version.begins_with(wanted)
                    if self.open
                    else wanted == (version if wanted.local else public)
                )
                return alike == (self.sign == "==")
            case "~=":
                begin = Version(wanted.release[:-1], wanted.epoch)
                return public >= wanted and version.begins_with(begin)
            case ">=":
                return public >= wanted
            case "<=":
                return public <= wanted
            case "<":
                # What came out before the release of 2 is not below 2.
                return version < (wanted if wanted.is_early else replace(wanted, dev=0))
        return self._is_below(version)

    def _is_below(self, version: Version) -> bool:
        wanted = self.version
        if wanted.dev is not None:
            return version >= replace(wanted, dev=wanted.dev + 1)
        if wanted.post is not None:
            return version >= replace(wanted, post=wanted.post + 1, dev=0)
        # What was mended after the release of 2 is not above 2.
        mended = version.base == wanted.base and version.pre == wanted.pre
        return version > wanted and not mended


@dataclass(frozen=True)
class Range:
    """The versions that a text such as ``>=2,<3`` allows. An empty one allows all."""

    clauses: tuple[_Clause, ...] = ()

    @classmethod
    def read(cls, text: str) -> Range | None:
        """Return the range that a text names, or nothing when it cannot be read."""
        clauses = []
        for part in filter(None, (one.strip() for one in text.split(","))):
            found = _CLAUSE.fullmatch(part)
            if found is None:
                return None
            sign, wanted = found.groups()
            version = Version.read(wanted.removesuffix(".*"))
            if version is None or (sign == "~=" and len(version.release) < 2):
                return None
            clauses.append(_Clause(sign, version, wanted, wanted.endswith(".*")))
        return cls(tuple(clauses))

    def __str__(self) -> str:
        return ",".join(f"{one.sign}{one.text}" for one in self.clauses)

    def allows(self, version: Version) -> bool:
        return all(one.allows(version) for one in self.clauses)

    @property
    def names_early(self) -> bool:
        """Say whether it names a version that came out before a release."""
        return any(one.version.is_early for one in self.clauses)

    @property
    def exact(self) -> Version | None:
        """Return the one version that it allows, if it names one."""
        if len(self.clauses) != 1 or self.clauses[0].open:
            return None
        return self.clauses[0].version if self.clauses[0].sign[:2] == "==" else None


@dataclass(frozen=True)
class Requirement:
    """A package that is needed, with the versions that will do.

    The range is ``None`` when the package comes from an address, or when the versions
    cannot be read.
    """

    name: str
    range: Range | None
    condition: str = ""
    extras: frozenset[str] = frozenset()

    @classmethod
    def read(cls, text: str) -> Requirement | None:
        """Return the requirement that a text states, or nothing when it states none."""
        found = _REQUIREMENT.fullmatch(text)
        if found is None:
            return None
        rest = found["rest"]
        if rest.startswith("(") and rest.endswith(")"):
            rest = rest[1:-1]
        return cls(
            normal_name(found["name"]),
            Range.read(rest),
            (found["condition"] or "").strip(),
            frozenset(map(normal_name, re.findall(r"[\w.-]+", found["extras"] or ""))),
        )


def may_hold(condition: str, python: Version, extras: Collection[str] = ()) -> bool:
    """Say whether the condition of a requirement can hold for a version of Python.

    One on a platform always can. So can one that cannot be read.
    """
    if not condition or condition.count("(") > _MOST_BRACKETS:
        return True
    try:
        return _Condition(condition, python, extras).holds()
    except _UnreadableError:
        return True


class _UnreadableError(ValueError):
    """A condition does not have the form that it should have."""


class _Condition:
    """Reads a condition word by word."""

    def __init__(self, text: str, python: Version, extras: Collection[str]) -> None:
        self._words = _WORD.findall(text)
        self._values = {
            "python_version": Version(python.release[:2]),
            "python_full_version": python,
        }
        self._extras = extras

    def holds(self) -> bool:
        value = self._any()
        if self._words:
            raise _UnreadableError
        return value

    def _any(self) -> bool:
        value = self._all()
        while self._follows("or"):
            value = self._all() or value
        return value

    def _all(self) -> bool:
        value = self._one()
        while self._follows("and"):
            value = self._one() and value
        return value

    def _one(self) -> bool:
        if self._follows("("):
            value = self._any()
            if not self._follows(")"):
                raise _UnreadableError
            return value
        left, sign = self._take(), self._take()
        if sign == "not":
            sign = f"not {self._take()}"
        right = self._take()
        if left[0] in "'\"":
            left, right, sign = right, left, _TURNED.get(sign, sign)
        return self._compared(left, sign, right[1:-1])

    def _compared(self, name: str, sign: str, value: str) -> bool:
        if name == "extra" and sign in ("==", "!="):
            return (normal_name(value) in self._extras) == (sign == "==")
        version = self._values.get(name)
        if version is None:
            return True
        if sign in ("in", "not in"):
            return (str(version) in re.split(r"[\s,|]+", value)) == (sign == "in")
        wanted = Range.read(f"{sign}{value}")
        return wanted is None or wanted.allows(version)

    def _follows(self, word: str) -> bool:
        if self._words and self._words[0] == word:
            del self._words[0]
            return True
        return False

    def _take(self) -> str:
        if not self._words:
            raise _UnreadableError
        return str(self._words.pop(0))
