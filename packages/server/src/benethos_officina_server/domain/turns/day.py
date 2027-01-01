"""Say which day it is, for the text that an agent begins with."""

from __future__ import annotations

from typing import TYPE_CHECKING, Final

if TYPE_CHECKING:
    from datetime import datetime

__all__ = ["day_in_words"]

# The names from the library follow the language of the machine.
_DAYS: Final = (
    "Monday",
    "Tuesday",
    "Wednesday",
    "Thursday",
    "Friday",
    "Saturday",
    "Sunday",
)


def day_in_words(now: datetime) -> str:
    """Return the day of a time and its zone, as ``Monday, 2026-12-28 (UTC+01:00)``.

    The server does not know the zone of a person, so it always names its own.
    """
    # The end of this form is the offset, such as "+01:00".
    zone = f"UTC{now.isoformat()[-6:]}" if now.utcoffset() else "UTC"
    return f"{_DAYS[now.weekday()]}, {now.date().isoformat()} ({zone})"
