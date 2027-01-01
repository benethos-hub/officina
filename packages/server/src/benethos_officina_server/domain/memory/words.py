"""Find points by the words of a search."""

from __future__ import annotations

from collections.abc import Sequence

from benethos_officina_server.shared.memory import Point


def words_in(text: str) -> list[str]:
    """Return the words of a search, each once. A mark around one does not count."""
    words = (one.strip(".,;:!?\"'`()[]{}") for one in text.casefold().split())
    return list(dict.fromkeys(one for one in words if one))


def found_in(points: Sequence[Point], words: Sequence[str]) -> list[Point]:
    """Return the points that a search finds. Those with the most words come first.

    A point has to hold at least half of the words.
    """
    hits = [(number, one) for one in points if (number := hits_in(one, words)) > 0]
    fitting = [hit for hit in hits if hit[0] * 2 >= len(words)]
    return [one for _, one in sorted(fitting, key=lambda hit: -hit[0])]


def hits_in(point: Point, words: Sequence[str]) -> int:
    parts = [
        point.text,
        point.line,
        point.reason,
        *(one.text for one in point.evidence),
    ]
    whole = "\n".join(parts).casefold()
    return sum(word in whole for word in words)
