"""The kinds of columns that many tables have, and how a query reads them.

The key of a column is the name that the code has for it. In the database a column can
have another name.
"""

from __future__ import annotations

from collections.abc import Iterable
from datetime import datetime
from typing import Any

from sqlalchemy import (
    CheckConstraint,
    Column,
    ColumnElement,
    DateTime,
    Label,
    Text,
    func,
)


def one_of(
    name: str, words: Iterable[str], *, nullable: bool = True, key: str | None = None
) -> Column[str]:
    """Hold one word of a fixed list. The database refuses any other.

    A new word in the list needs a revision.
    """
    check = CheckConstraint(is_among(name, words), name=name)
    return Column(name, Text, check, nullable=nullable, key=key)


def is_among(name: str, words: Iterable[str]) -> ColumnElement[bool]:
    """Say of a column that it holds one of these words, in a rule or for an index."""
    return Column(name).in_([str(word) for word in words])


def set_by_clock(name: str, *, key: str | None = None) -> Column[datetime]:
    """Hold the time at which a row was stored. The database sets it.

    It is no time of the transaction. So rows that are stored in one get different ones.
    """
    return Column(
        name,
        DateTime(timezone=True),
        nullable=False,
        server_default=func.clock_timestamp(),
        key=key,
    )


def by_key(*columns: ColumnElement[Any]) -> list[Label[Any]]:
    """Select columns under their keys.

    Without it a row has the names of the database.
    """
    return [one.label(one.key) for one in columns]
