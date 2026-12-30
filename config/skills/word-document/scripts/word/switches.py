"""What the field of a table of contents says about the headings that it takes."""

from __future__ import annotations

import re
from dataclasses import dataclass
from typing import Final

# The levels, links in the entries, no pages on a screen without pages, levels that a
# person gave to a paragraph, styles with a level, and entries that stand in the text.
_KNOWN: Final = frozenset("ohzutf")
# With these it lists captions, which have nothing to do with headings.
_CAPTIONS: Final = frozenset("ac")
_SWITCH: Final = re.compile(r'\\(\S)\s*(?:"([^"]*)"|([^\s\\"]+))?')
# This one says how the field looks, and nothing about what it takes.
_LOOK: Final = re.compile(r"\\\*\s*MERGEFORMAT", re.IGNORECASE)
_LEVELS: Final = re.compile(r"\s*(\d+)\s*-\s*(\d+)\s*")
_ALL_LEVELS: Final = range(1, 10)
_NO_LEVELS: Final = range(0)


@dataclass(frozen=True)
class Switches:
    """Which headings a table of contents takes, and where the program is not sure."""

    # The levels that it takes, as the style of a heading has them.
    levels: range = _NO_LEVELS
    # The names of more styles, each with the level that its paragraphs have there.
    styles: tuple[tuple[str, int], ...] = ()
    # It takes a level that a person gave to a paragraph too.
    by_hand: bool = False
    # It takes entries that stand in the text as fields of their own.
    from_fields: bool = False
    # What the program does not understand, as it stands in the field.
    unknown: str = ""

    @property
    def takes_headings(self) -> bool:
        return bool(self.levels or self.styles or self.unknown)


def switches_of(instruction: str) -> Switches:
    """Read the switches behind the name of the field."""
    _, _, rest = _LOOK.sub("", instruction).strip().partition(" ")
    given = {one[1].lower(): one[2] or one[3] or "" for one in _SWITCH.finditer(rest)}
    if not _CAPTIONS.isdisjoint(given):
        return Switches()
    others = [f"\\{one}" for one in given if one not in _KNOWN]
    if _SWITCH.sub("", rest).strip():
        others.append(rest.strip())
    levels, styles = _levels_in(given), _styles_in(given.get("t", ""))
    if levels is None or styles is None:
        others.append("\\o" if levels is None else "\\t")
    return Switches(
        levels or _NO_LEVELS,
        styles or (),
        by_hand="u" in given and bool(levels),
        from_fields="f" in given,
        unknown=" ".join(others),
    )


def _levels_in(given: dict[str, str]) -> range | None:
    """Return the levels that are taken, or ``None`` when the range is no range."""
    if "o" not in given:
        # Without a word on what it takes these are all headings.
        takes_others = "t" in given or ("f" in given and "u" not in given)
        return _NO_LEVELS if takes_others else _ALL_LEVELS
    if not given["o"]:
        return _ALL_LEVELS
    found = _LEVELS.fullmatch(given["o"])
    return None if found is None else range(int(found[1]), int(found[2]) + 1)


def _styles_in(text: str) -> tuple[tuple[str, int], ...] | None:
    """Return styles with their levels, or ``None`` when the list is no such list.

    The language of the person who made the document says what stands between them.
    """
    words = [one.strip() for one in text.split(";" if ";" in text else ",")]
    words = words if words[-1] else words[:-1]
    names, levels = words[::2], words[1::2]
    if len(names) != len(levels) or not all(one.isdigit() for one in levels):
        return None
    return tuple(zip(names, map(int, levels), strict=True))
