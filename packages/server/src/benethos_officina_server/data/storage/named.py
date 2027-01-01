"""Read a user together with what the user did."""

from __future__ import annotations

from collections.abc import Mapping
from typing import Any
from uuid import UUID

from sqlalchemy import ColumnElement, Label, Uuid, and_, case, cast, func, select
from sqlalchemy.dialects.postgresql import JSONB

from benethos_officina_server.data.storage.tables.threads import (
    calls,
    events,
    person_messages,
)
from benethos_officina_server.data.storage.tables.users import users
from benethos_officina_server.shared.users import Named


def named(column: ColumnElement[Any], label: str) -> Label[Any]:
    """Select the user whose id a column holds, with the name of today.

    The name is missing once the user is removed. Without an id nothing comes back.
    """
    name = (
        select(users.c.name)
        .where(users.c.id == column)
        .correlate_except(users)
        .scalar_subquery()
    )
    user = func.jsonb_build_object("id", column, "name", name, type_=JSONB)
    return case((column.is_not(None), user)).label(label)


def user_of_event() -> Label[Any]:
    """Select the user whose message, answer or verdict an event tells of.

    An agent can give two of its calls the same id. The newest one counts.
    """
    kind, data = events.c.kind, events.c.data
    message = (
        select(person_messages.c.by_user_id)
        .where(person_messages.c.id == cast(data["id"].astext, Uuid))
        .correlate(events)
        .scalar_subquery()
    )
    call = (
        select(calls.c.answered_by_user_id)
        .where(calls.c.agent_id == events.c.agent_id)
        .where(calls.c.call_id == data["call_id"].astext)
        .order_by(calls.c.step.desc())
        .limit(1)
        .correlate(events)
    )
    answer = call.where(calls.c.question.is_not(None)).scalar_subquery()
    verdict = call.where(calls.c.command.is_not(None)).scalar_subquery()
    by_id = case(
        (kind.in_(("message_taken", "message_not_taken")), message),
        (kind == "tool_returned", answer),
        (and_(kind == "command_checked", data["stage"].astext == "person"), verdict),
    )
    return named(by_id, "by_user")


def user_in(stored: Mapping[str, Any] | None) -> Named | None:
    """Make a user of what ``named`` selected."""
    return None if stored is None else Named(UUID(stored["id"]), stored["name"])
