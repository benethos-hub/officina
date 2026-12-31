"""An agent is told once which day it is, at its start."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta, timezone
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.turns import (
    AddStep,
    BeginTurn,
    Briefing,
    Step,
    Task,
)
from benethos_officina_server.domain.turns.day import day_in_words
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given

Start = Callable[..., Awaitable[Task]]


@pytest.mark.parametrize(
    ("minutes", "words"),
    [
        (0, "Thursday, 2026-12-31 (UTC)"),
        (60, "Friday, 2027-01-01 (UTC+01:00)"),
        (-210, "Thursday, 2026-12-31 (UTC-03:30)"),
    ],
)
def test_a_day_is_that_of_the_named_zone(minutes: int, words: str) -> None:
    now = datetime(2026, 12, 31, 23, 30, tzinfo=UTC)
    zone = timezone(timedelta(minutes=minutes))
    assert day_in_words(now.astimezone(zone)) == words


def test_each_day_of_the_week_has_its_name() -> None:
    monday = datetime(2026, 12, 28, tzinfo=UTC)
    week = [day_in_words(monday + timedelta(days=more)) for more in range(7)]
    assert [one[:3] for one in week] == "Mon Tue Wed Thu Fri Sat Sun".split()


async def test_the_day_comes_with_the_first_step_alone(
    start: Start, turns: Turns
) -> None:
    task = await start("Read a file.")
    before = datetime.now(UTC).astimezone()
    first = await turns.begin(BeginTurn(id=uuid4(), task=task))
    after = datetime.now(UTC).astimezone()
    assert isinstance(first, Briefing)
    # Midnight can lie between the two.
    assert first.today in {day_in_words(before), day_in_words(after)}
    step = given(Step, number=1, message=b"text")
    add = given(AddStep, agent_id=task.agent_id, turn=first.turn, step=step, takes=())
    await turns.add_step(add)
    second = await turns.begin(BeginTurn(id=uuid4(), task=task))
    assert isinstance(second, Briefing)
    assert second.today is None
