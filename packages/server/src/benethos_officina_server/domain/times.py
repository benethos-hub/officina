"""The zone of the days and times that a person takes along in a download."""

from __future__ import annotations

from datetime import datetime


def of_this_machine(time: datetime) -> datetime:
    """Return a time in the zone of the machine of the server.

    The database gives every time in UTC, and an archive holds times without a zone.
    """
    return time.astimezone()
