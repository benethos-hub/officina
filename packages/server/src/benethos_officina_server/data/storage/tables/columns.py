"""The kinds of columns that many tables have."""

from __future__ import annotations

from datetime import datetime

from sqlalchemy import Column, DateTime, func


def set_by_clock(name: str) -> Column[datetime]:
    """Hold the time at which a row was stored. The database sets it.

    It is no time of the transaction. So rows that are stored in one get different ones.
    """
    return Column(
        name,
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
    )
