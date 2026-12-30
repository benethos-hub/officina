"""Find the versions of languages that a repository names, and ask how old they are."""

from __future__ import annotations

import re
from collections.abc import Iterable, Iterator
from dataclasses import dataclass
from datetime import date
from typing import Any, Final

from pinned.asking import Asking, NoAnswerError
from pinned.pins import Newer, Pin
from pinned.repository import Files, Lines
from pinned.steps import Numbered

# The names of the tools in a file such as .tool-versions, and at endoflife.date.
_PRODUCTS: Final = {
    "python": "python",
    "nodejs": "nodejs",
    "node": "nodejs",
    "golang": "go",
    "go": "go",
    "ruby": "ruby",
    "rust": "rust",
    "php": "php",
    "erlang": "erlang",
    "elixir": "elixir",
    "deno": "deno",
    "bun": "bun",
    "terraform": "terraform",
}
_LONE: Final = {
    ".python-version": "python",
    ".nvmrc": "nodejs",
    ".node-version": "nodejs",
}
LANGUAGE: Final = "language"
LOWEST: Final = "lowest version of"
_REQUIRES: Final = re.compile(r"\s*requires-python\s*=\s*[\"'].*?>=?\s*(\d+(?:\.\d+)*)")


@dataclass(frozen=True)
class _Line:
    """A line of versions, such as 3.12, that gets repairs for some years."""

    numbers: tuple[int, ...]
    latest: str
    # Until when it gets repairs. ``None`` when nobody says it.
    ends: date | None
    for_long: bool


def find(files: Files) -> list[Pin]:
    """Return the versions of languages. The limits of Python count once each."""
    found: list[Pin] = []
    for name in files.like("|".join(map(re.escape, (*_LONE, ".tool-versions")))):
        found += _in_file(Lines(name, files.text(name)))
    lowest: dict[str, Pin] = {}
    for name in files.like(r"pyproject\.toml"):
        lines = Lines(name, files.text(name))
        for number, line in enumerate(lines.all):
            if (stated := _REQUIRES.match(line)) is not None:
                where, remark = lines.place(number), lines.remark(number)
                pin = Pin(LOWEST, "python", stated[1], where, remark)
                lowest.setdefault(pin.version, pin)
    return found + list(lowest.values())


def _in_file(lines: Lines) -> Iterator[Pin]:
    language = _LONE.get(lines.file.rpartition("/")[2])
    for number, line in enumerate(lines.all):
        words = line.partition("#")[0].split()
        if not words:
            continue
        name, *versions = words if language is None else (language, *words)
        for one in versions:
            version = one.removeprefix("v").removeprefix("cpython-")
            known = _PRODUCTS.get(name)
            closed = "" if known else "this program does not ask for it"
            if known and Numbered.read(version) is None:
                closed = "it is no version with numbers"
            where, remark = lines.place(number), lines.remark(number)
            yield Pin(LANGUAGE, known or name, version, where, remark, closed=closed)


def ask(
    asking: Asking, pins: Iterable[Pin], today: date
) -> dict[Pin, Newer | NoAnswerError]:
    """Return what there is for each language, or why nothing is known."""
    those = [one for one in pins if not one.closed]
    lines, missing = asking.many(
        lambda product: _lines(asking, product), [one.name for one in those]
    )
    return {
        pin: missing[pin.name]
        if pin.name in missing
        else _newer(pin, lines[pin.name], today)
        for pin in those
    }


def _lines(asking: Asking, product: str) -> list[_Line]:
    answer = asking.ask(f"https://endoflife.date/api/v1/products/{product}/").data()
    result = answer.get("result") if isinstance(answer, dict) else None
    releases = result.get("releases") if isinstance(result, dict) else None
    lines = [one for one in map(_line, releases or ()) if one is not None]
    if not lines:
        raise NoAnswerError("endoflife.date answered something unreadable")
    return sorted(lines, key=lambda one: one.numbers)


def _line(given: Any) -> _Line | None:
    if not isinstance(given, dict):
        return None
    name, latest = Numbered.read(str(given.get("name"))), given.get("latest")
    version = str(latest.get("name")) if isinstance(latest, dict) else ""
    read = Numbered.read(version)
    if name is None or name.after or read is None or read.after:
        return None
    ends = _day(given.get("eolFrom"))
    if ends is None and given.get("isEol") is True:
        ends = date.min
    return _Line(name.numbers, version, ends, given.get("isLts") is True)


def _newer(pin: Pin, lines: list[_Line], today: date) -> Newer:
    page = f"https://endoflife.date/{pin.name}"
    now = Numbered.read(pin.version)
    if now is None:
        return Newer(page=page)
    own = [one for one in lines if one.numbers == now.numbers[: len(one.numbers)]]
    ended = any(one.ends is not None and one.ends <= today for one in own)
    if pin.kind == LOWEST and not ended:
        # A project can go on with an old one on purpose, as long as it gets repairs.
        return Newer(page=page)
    near, newest = _latest(now, own), _newest(now, lines)
    known = own if near or newest or ended else ()
    return Newer(near, newest, tuple(_until(one, today) for one in known), page)


def _latest(now: Numbered, own: list[_Line]) -> str:
    """Return the last version of the same line, when a whole version is named."""
    latest = Numbered.read(own[0].latest) if own and len(now.numbers) > 2 else None
    return latest.text if latest and latest.numbers > now.numbers else ""


def _newest(now: Numbered, lines: list[_Line]) -> str:
    # Some languages have lines for a long time. The others are no goal then.
    newest = ([one for one in lines if one.for_long] or lines)[-1]
    if newest.numbers[: len(now.numbers)] <= now.numbers:
        return ""
    return newest.latest if len(now.numbers) > 2 else ".".join(map(str, newest.numbers))


def _until(line: _Line, today: date) -> str:
    name = ".".join(map(str, line.numbers))
    if line.ends is None:
        return f"nobody says how long {name} gets repairs"
    if line.ends > today:
        return f"{name} gets repairs until {line.ends}"
    since = "" if line.ends == date.min else f" since {line.ends}"
    return f"{name} gets no more repairs{since}"


def _day(given: Any) -> date | None:
    try:
        return date.fromisoformat(given)
    except (TypeError, ValueError):
        return None
