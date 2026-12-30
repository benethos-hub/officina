"""The numbers in front of paragraphs, counted as Word does it.

A file holds the rules of a list and no number. This is a plain count. Word knows more
ways than it does, so a caller compares the result with numbers that Word wrote.
"""

from __future__ import annotations

import re
from collections.abc import Iterable
from typing import Final

from docx.oxml.ns import qn

from word.opened import Numbering
from word.reader import value
from word.texts import Element

_LEVELS: Final = 9
_ROMAN: Final = tuple(
    zip(
        (1000, 900, 500, 400, 100, 90, 50, 40, 10, 9, 5, 4, 1),
        "m cm d cd c xc l xl x ix v iv i".split(),
        strict=True,
    )
)
# What stands between a number and the words.
_BEHIND: Final = {"tab": "\t", "space": " ", "nothing": ""}
_SIGN: Final = re.compile("%([1-9])")


class _UnknownFormError(Exception):
    """The program does not count numbers of this form."""


class Count:
    """Counts the numbered paragraphs of a document from its beginning on."""

    def __init__(self, numbering: Numbering) -> None:
        self._numbering = numbering
        # The last number of each level, by the kind of the list.
        self._last: dict[str, list[int | None]] = {}
        # The lists that had a paragraph already.
        self._begun: set[str] = set()

    def numbers(self, paragraphs: Iterable[Element]) -> dict[Element, str | None]:
        """Return what Word puts in front of each numbered paragraph.

        It ends with the sign in front of the words. Without a value the program does
        not know the number.
        """
        found: dict[Element, str | None] = {}
        for one in paragraphs:
            counted = self._numbering.of(one)
            rule = None if counted is None else self._numbering.rule(*counted)
            if counted is None or rule is None or not value([rule], "w:lvlText"):
                continue
            try:
                self._go_on(*counted)
                found[one] = self._number(*counted, rule)
            except (_UnknownFormError, ValueError):
                found[one] = None
        return found

    def _go_on(self, number: str, level: int) -> None:
        kind = self._numbering.kind(number) or number
        last = self._last.setdefault(kind, [None] * _LEVELS)
        if number not in self._begun:
            self._begun.add(number)
            for at in range(_LEVELS):
                # Such a list begins anew, also when it is of a kind that has begun.
                if self._numbering.begins_anew(number, at) is not None:
                    last[at] = None
        # A level that is passed over counts as used. One that never begins anew does
        # not, and then ``_number`` finds nothing there.
        for at in range(level):
            if last[at] is None and self._restart(number, at) != "0":
                last[at] = self._start(number, at)
        before = last[level]
        last[level] = self._start(number, level) if before is None else before + 1
        for at in range(level + 1, _LEVELS):
            if level < int(self._restart(number, at) or at):
                last[at] = None

    def _restart(self, number: str, level: int) -> str | None:
        """Return how many levels, from the first on, let this one begin anew.

        Without a word on it these are all above it.
        """
        rule = self._numbering.rule(number, level)
        return None if rule is None else value([rule], "w:lvlRestart")

    def _start(self, number: str, level: int) -> int:
        anew = self._numbering.begins_anew(number, level)
        rule = self._numbering.rule(number, level)
        start = None if rule is None else value([rule], "w:start")
        return int(anew or start or "0")

    def _number(self, number: str, level: int, rule: Element) -> str:
        last = self._last[self._numbering.kind(number) or number]
        plain = rule.find(qn("w:isLgl")) is not None

        def shown(sign: re.Match[str]) -> str:
            at = int(sign[1]) - 1
            count, form = last[at], self._numbering.form(number, at)
            if count is None:
                raise _UnknownFormError
            return _written(count, "decimal" if plain else form)

        behind = _BEHIND.get(value([rule], "w:suff") or "tab")
        if behind is None or self._numbering.form(number, level) == "bullet":
            raise _UnknownFormError
        return _SIGN.sub(shown, value([rule], "w:lvlText") or "") + behind


def _written(count: int, form: str | None) -> str:
    """Write a number in a form of Word, or raise ``_UnknownFormError``."""
    if form == "none":
        return ""
    if form in ("decimal", "decimalZero") and count >= 0:
        return f"{count:02}" if form == "decimalZero" else str(count)
    if form in ("lowerLetter", "upperLetter") and count > 0:
        # Behind Z comes AA, and then BB.
        text = chr(ord("a") + (count - 1) % 26) * ((count - 1) // 26 + 1)
    elif form in ("lowerRoman", "upperRoman") and count > 0:
        text = ""
        for size, sign in _ROMAN:
            text += sign * (count // size)
            count %= size
    else:
        raise _UnknownFormError
    return text.upper() if form.startswith("upper") else text
