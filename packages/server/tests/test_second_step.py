"""A sign-in waits for its second factor, for a while and for a few tries."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from benethos_officina_common.users import Role
from benethos_officina_server.domain.users.second_step import (
    SecondSteps,
    StepOverError,
)
from benethos_officina_server.shared.users import User


@pytest.fixture
def user() -> User:
    now = datetime.now(UTC)
    return User(
        uuid4(),
        "Ada",
        role=Role.USER,
        active=True,
        one_time_until=None,
        password_set_at=now,
        created_at=now,
        last_sign_in_at=None,
    )


@pytest.fixture
def steps() -> SecondSteps:
    return SecondSteps()


def test_ten_sign_ins_of_a_user_wait_and_the_oldest_makes_room(
    steps: SecondSteps, user: User
) -> None:
    secrets = [steps.begin(user, "a hash") for _ in range(10)]
    assert all(steps.find(one) for one in secrets)
    secrets.append(steps.begin(user, "a hash"))
    assert [steps.find(one) is not None for one in secrets] == [False] + [True] * 10


def test_a_try_that_is_given_back_leaves_the_last_one(
    steps: SecondSteps, user: User
) -> None:
    secret = steps.begin(user, "a hash")
    waiting = [steps.try_once(secret) for _ in range(5)][-1]
    with pytest.raises(StepOverError):
        steps.try_once(secret)
    steps.give_back(waiting)
    steps.try_once(secret)
    assert steps.find(secret) is None


def test_a_sign_in_that_ended_is_not_put_back(steps: SecondSteps, user: User) -> None:
    secret = steps.begin(user, "a hash")
    # Of two requests at once the first is right, and the second has to wait.
    steps.try_once(secret)
    second = steps.try_once(secret)
    steps.end(secret)
    steps.give_back(second)
    assert steps.find(secret) is None


def test_a_sign_in_waits_for_five_minutes(user: User) -> None:
    times = [1000.0]
    steps = SecondSteps(lambda: times[-1])
    secret = steps.begin(user, "a hash")
    times.append(1299.0)
    assert steps.find(secret) is not None
    times.append(1300.0)
    assert steps.find(secret) is None
    with pytest.raises(StepOverError):
        steps.try_once(secret)
    # The next one takes the old one out of the memory.
    steps.begin(user, "a hash")
    assert len(steps._waiting) == 1
