"""The time as a test sets it."""

from __future__ import annotations


class Clock:
    """Says a number of seconds. It stands still until a test moves it."""

    now = 1000.0

    def __call__(self) -> float:
        return self.now
