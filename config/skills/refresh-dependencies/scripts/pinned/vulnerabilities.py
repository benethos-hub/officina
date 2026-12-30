"""Ask api.osv.dev for the known vulnerabilities of pinned versions."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from typing import Any, Final

from pinned.asking import Asking, NoAnswerError
from pinned.python_versions import Version, normal_name

PYTHON: Final = "PyPI"
NODE: Final = "npm"
_AT_ONCE: Final = 200
_MOST_PAGES: Final = 10
_ID: Final = re.compile(r"[A-Z][A-Za-z]{1,15}-[A-Za-z0-9-]{1,40}")
_LEVELS: Final = ("low", "moderate", "high", "critical")
# The first ones have the fullest pages.
_ORDER: Final = ("GHSA-", "PYSEC-", "CVE-")


@dataclass(frozen=True)
class Package:
    """A version of a public package, as it is asked for."""

    of: str
    name: str
    version: str


@dataclass(frozen=True)
class Vulnerability:
    """One vulnerability, also when several lists have it under other names."""

    name: str
    level: str
    # The first version after the one of today that has it no more.
    mended_in: Version | None


@dataclass(frozen=True)
class _Entry:
    """What one list says of a vulnerability."""

    name: str
    # The names of the same one in other lists.
    names: frozenset[str]
    level: str
    affected: tuple[Any, ...]


def ask(
    asking: Asking, packages: Iterable[Package]
) -> tuple[dict[Package, list[Vulnerability]], str]:
    """Return the vulnerabilities of some versions, and why not all are known."""
    those = list(dict.fromkeys(packages))
    parts = [tuple(those[at : at + _AT_ONCE]) for at in range(0, len(those), _AT_ONCE)]
    answers, missing = asking.many(lambda part: _names(asking, part), parts)
    found = {package: ids for part in answers.values() for package, ids in part.items()}
    names = [name for ids in found.values() for name in ids]
    entries, unknown = asking.many(lambda name: _entry(asking, name), names)
    known = {
        package: _merged(package, [entries[one] for one in ids if one in entries])
        for package, ids in found.items()
    }
    why = next((str(one) for one in (*missing.values(), *unknown.values())), "")
    return {package: those for package, those in known.items() if those}, why


def _names(asking: Asking, part: tuple[Package, ...]) -> dict[Package, list[str]]:
    """Return the names of what is known for each package."""
    found: dict[Package, list[str]] = {one: [] for one in part}
    left = [(one, "") for one in part]
    for _ in range(_MOST_PAGES):
        queries = [_query(one, page) for one, page in left]
        body = {"queries": queries}
        answer = asking.ask("https://api.osv.dev/v1/querybatch", body=body).data()
        results = answer.get("results") if isinstance(answer, dict) else None
        if not isinstance(results, list) or len(results) != len(left):
            break
        following = []
        for (package, _), result in zip(left, results, strict=True):
            about = result if isinstance(result, dict) else {}
            for one in about.get("vulns") or ():
                name = one.get("id") if isinstance(one, dict) else None
                if isinstance(name, str) and _ID.fullmatch(name):
                    found[package].append(name)
            if isinstance(page := about.get("next_page_token"), str) and page:
                following.append((package, page))
        if not following:
            return found
        left = following
    raise NoAnswerError("api.osv.dev answered something unreadable")


def _query(package: Package, page: str) -> dict[str, Any]:
    query: dict[str, Any] = {
        "package": {"name": package.name, "ecosystem": package.of},
        "version": package.version,
    }
    return query | ({"page_token": page} if page else {})


def _entry(asking: Asking, name: str) -> _Entry | None:
    answer = asking.ask(f"https://api.osv.dev/v1/vulns/{name}").data()
    if not isinstance(answer, dict):
        raise NoAnswerError("api.osv.dev answered something unreadable")
    if answer.get("withdrawn"):
        return None
    about, aliases = answer.get("database_specific"), answer.get("aliases")
    level = str(about.get("severity")).lower() if isinstance(about, dict) else ""
    affected = answer.get("affected")
    return _Entry(
        name,
        frozenset(
            [name, *filter(_is_name, aliases if isinstance(aliases, list) else ())]
        ),
        level if level in _LEVELS else "",
        tuple(affected) if isinstance(affected, list) else (),
    )


def _is_name(given: Any) -> bool:
    return isinstance(given, str) and _ID.fullmatch(given) is not None


def _merged(package: Package, entries: list[_Entry | None]) -> list[Vulnerability]:
    """Put the entries of several lists together that mean the same."""
    groups: list[list[_Entry]] = []
    for entry in entries:
        if entry is None:
            continue
        same = [
            one for one in groups if any(entry.names & other.names for other in one)
        ]
        groups = [one for one in groups if one not in same]
        groups.append([entry, *(one for group in same for one in group)])
    return sorted((_one(package, one) for one in groups), key=_weight, reverse=True)


def _weight(one: Vulnerability) -> tuple[int, str]:
    return _LEVELS.index(one.level) if one.level else -1, one.name


def _one(package: Package, group: list[_Entry]) -> Vulnerability:
    names = sorted(entry.name for entry in group)
    first = min(names, key=lambda one: (not one.startswith(_ORDER), _rank(one)))
    levels = [_LEVELS.index(one.level) for one in group if one.level]
    # When two lists differ, the later version is the safe one.
    mended = [one for entry in group if (one := _mended(package, entry)) is not None]
    level = _LEVELS[max(levels)] if levels else ""
    return Vulnerability(first, level, max(mended, default=None))


def _rank(name: str) -> int:
    return next((at for at, one in enumerate(_ORDER) if name.startswith(one)), 9)


def _mended(package: Package, entry: _Entry) -> Version | None:
    """Return the first later version that has the vulnerability no more."""
    today = Version.read(package.version)
    if today is None:
        return None
    later = [
        end
        for begin, end in _spans(package, entry)
        if end is not None and begin <= today < end
    ]
    return min(later, default=None)


def _spans(package: Package, entry: _Entry) -> Iterator[tuple[Version, Version | None]]:
    """Return from which version to which one a package has the vulnerability."""
    for one in entry.affected:
        about = one.get("package") if isinstance(one, dict) else None
        name = str(about.get("name")) if isinstance(about, dict) else ""
        name = normal_name(name) if package.of == PYTHON else name
        if name != package.name or not isinstance(one.get("ranges"), list):
            continue
        for span in one["ranges"]:
            if isinstance(span, dict) and span.get("type") in ("ECOSYSTEM", "SEMVER"):
                yield from _between(span.get("events"))


def _between(events: Any) -> Iterator[tuple[Version, Version | None]]:
    begin: Version | None = None
    for event in events if isinstance(events, list) else ():
        given = event if isinstance(event, dict) else {}
        if "introduced" in given:
            begin = Version.read(str(given["introduced"]))
        elif "fixed" in given and begin is not None:
            yield begin, Version.read(str(given["fixed"]))
            begin = None
