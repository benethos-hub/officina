"""The kinds of columns that many tables have."""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime

from sqlalchemy import CheckConstraint, Column, DateTime, Text, func


def one_of(name: str, words: Iterable[str], *, nullable: bool = True) -> Column[str]:
    """Hold one word of a fixed list. The database refuses any other.

    A new word in the list needs a revision.
    """
    listed = Column(name).in_([str(word) for word in words])
    return Column(name, Text, CheckConstraint(listed, name=name), nullable=nullable)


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
