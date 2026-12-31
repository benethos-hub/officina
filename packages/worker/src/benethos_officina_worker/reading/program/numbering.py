"""Count the paragraphs of a Word document that have a number.

The file holds the rule for a number and not the number itself. Word counts when it
shows the document. Without this an agent would not find the clause 7.2 of a contract.
"""

from __future__ import annotations

import re
from collections.abc import Callable
from dataclasses import dataclass, replace
from typing import Final

from docx.oxml.ns import qn
from docx.oxml.xmlchemy import BaseOxmlElement

# What stands before a paragraph of a list without numbers.
BULLET: Final = "-"

_ROMAN: Final = (
    *((1000, "m"), (900, "cm"), (500, "d"), (400, "cd"), (100, "c"), (90, "xc")),
    *((50, "l"), (40, "xl"), (10, "x"), (9, "ix"), (5, "v"), (4, "iv"), (1, "i")),
)


def _roman(number: int) -> str:
    text = ""
    for value, sign in _ROMAN:
        count, number = divmod(number, value)
        text += sign * count
    return text


def _letter(number: int) -> str:
    """Return a, b and so on. After z Word goes on with aa and bb."""
    times, place = divmod(number - 1, 26)
    return chr(ord("a") + place) * (times + 1)


# Any other form is counted with plain digits.
_FORMS: Final[dict[str, Callable[[int], str]]] = {
    "decimalZero": lambda number: f"{number:02}",
    "lowerLetter": _letter,
    "upperLetter": lambda number: _letter(number).upper(),
    "lowerRoman": _roman,
    "upperRoman": lambda number: _roman(number).upper(),
    "none": lambda number: "",
}


@dataclass(frozen=True)
class _Level:
    """How the paragraphs of one level of a list are counted."""

    start: int
    form: str
    # Such as ``%1.%2``, with the numbers of the levels in it.
    text: str


class Numbers:
    """The numbers of one document, given out in the order of its paragraphs."""

    def __init__(self, rules: BaseOxmlElement | None) -> None:
        self._levels: dict[str, dict[int, _Level]] = {}
        # Several lists can count on where another one stopped.
        self._shared: dict[str, str] = {}
        # The levels of a list that do not count on, but begin anew.
        self._anew: set[tuple[str, int]] = set()
        self._counts: dict[str, dict[int, int]] = {}
        if rules is not None:
            self._read(rules)

    def next(self, number: str, level: int) -> str:
        """Return what stands before the next paragraph of a list."""
        levels = self._levels.get(number, {})
        if level not in levels or levels[level].form == "bullet":
            return BULLET
        counts = self._counts.setdefault(self._shared[number], {})
        if level not in counts or (number, level) in self._anew:
            self._anew.discard((number, level))
            counts[level] = levels[level].start
        else:
            counts[level] += 1
        for deeper in [one for one in counts if one > level]:
            del counts[deeper]

        def shown(found: re.Match[str]) -> str:
            above = int(found[1]) - 1
            if above not in levels:
                return ""
            rule = levels[above]
            return _FORMS.get(rule.form, str)(counts.get(above, rule.start))

        return re.sub(r"%([1-9])", shown, levels[level].text).strip() or BULLET

    def _read(self, rules: BaseOxmlElement) -> None:
        shared = _definitions(rules)
        for one in rules.iterchildren(qn("w:num")):
            number = str(one.get(qn("w:numId")))
            self._shared[number] = _of(one, "w:abstractNumId", "")
            self._levels[number] = levels = dict(shared.get(self._shared[number], {}))
            for other in one.iterchildren(qn("w:lvlOverride")):
                level = int(other.get(qn("w:ilvl"), "0"))
                start = _of(other, "w:startOverride", "")
                if start and level in levels:
                    levels[level] = replace(levels[level], start=int(start))
                    self._anew.add((number, level))


def _definitions(rules: BaseOxmlElement) -> dict[str, dict[int, _Level]]:
    """Return the levels of each definition of a list, by its number.

    A list that uses a list style has no levels of its own. They stand in the
    definition of that style. Word counts the two lists apart.
    """
    found: dict[str, dict[int, _Level]] = {}
    styles: dict[str, str] = {}
    uses: dict[str, str] = {}
    for one in rules.iterchildren(qn("w:abstractNum")):
        number = str(one.get(qn("w:abstractNumId")))
        found[number] = {
            int(level.get(qn("w:ilvl"), "0")): _Level(
                start=int(_of(level, "w:start", "1")),
                form=_of(level, "w:numFmt", "decimal"),
                text=_of(level, "w:lvlText", ""),
            )
            for level in one.iterchildren(qn("w:lvl"))
        }
        if style := _of(one, "w:styleLink", ""):
            styles[style] = number
        if style := _of(one, "w:numStyleLink", ""):
            uses[number] = style
    for number, style in uses.items():
        if not found[number] and style in styles:
            found[number] = found[styles[style]]
    return found


def _of(element: BaseOxmlElement, name: str, without: str) -> str:
    """Return the value of a setting, or what holds without it."""
    found = element.find(qn(name))
    return without if found is None else str(found.get(qn("w:val"), without))
