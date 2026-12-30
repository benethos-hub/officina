"""Compare versions by their numbers alone.

Tags of images and of repositories follow no common rule. Two of them can be compared
when they have the same shape, such as ``3.12-slim`` and ``3.13-slim``.
"""

from __future__ import annotations

import re
from collections.abc import Iterable, Sequence
from dataclasses import dataclass
from typing import Final

_NUMBERED: Final = re.compile(r"(v?)(\d{1,18}(?:\.\d{1,18}){0,9})(.*)", re.DOTALL)
_PLACES: Final = ("major", "minor", "patch")
# A first number from here on is a year, or a whole day such as 20260131.
_FIRST_YEAR: Final = 1990


@dataclass(frozen=True)
class Numbered:
    """A tag that begins with numbers, such as ``v4.1`` or ``3.13-slim``."""

    text: str
    before: str
    numbers: tuple[int, ...]
    after: str

    @classmethod
    def read(cls, text: str) -> Numbered | None:
        found = _NUMBERED.fullmatch(text)
        if found is None:
            return None
        numbers = tuple(int(one) for one in found[2].split("."))
        return cls(text, found[1], numbers, found[3])

    @property
    def shape(self) -> tuple[str, int, str]:
        """Return what two tags have in common when they can be compared."""
        return self.before, len(self.numbers), re.sub(r"\d+", "0", self.after)

    @property
    def order(self) -> tuple[tuple[int, ...], tuple[int, ...]]:
        ends = re.findall(r"\d{1,18}", self.after)
        return self.numbers, tuple(int(one) for one in ends)


def newer_alike(today: str, tags: Iterable[str]) -> tuple[str | None, str | None]:
    """Return the newest tag with the same first number, and the newest of all.

    Both have the shape of the tag of today. What is not newer than that is left out.
    """
    now = Numbered.read(today)
    if now is None:
        return None, None
    alike = [one for one in map(Numbered.read, tags) if one and one.shape == now.shape]
    newer = sorted(
        (one for one in alike if one.order > now.order), key=lambda one: one.order
    )
    near = [one for one in newer if one.numbers[0] == now.numbers[0]]
    return near[-1].text if near else None, newer[-1].text if newer else None


def step(old: Sequence[int], new: Sequence[int]) -> str:
    """Say which of the numbers changed first. The new version is not an older one."""
    length = max(len(old), len(new), len(_PLACES))
    before = (*old, *([0] * length))[:length]
    after = (*new, *([0] * length))[:length]
    if before[0] >= _FIRST_YEAR:
        return "by date"
    changed = (
        name for name, a, b in zip(_PLACES, before, after, strict=False) if a != b
    )
    return next(changed, "patch")
