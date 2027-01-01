"""The role of a user, and whose a place is, say what the user may do."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from benethos_officina_common.users import Role
from benethos_officina_server.domain.rights import Act, Right, has_right, may
from benethos_officina_server.shared.places import Place
from benethos_officina_server.shared.users import User

OF_A_PLACE = (Right.READ, Right.OPERATE, Right.OWN)


@pytest.mark.parametrize("act", Act)
@pytest.mark.parametrize("role", Role)
def test_the_acts_of_an_administrator_are_closed_to_every_other_role(
    role: Role, act: Act
) -> None:
    assert may(_user(role), act) is (role == Role.ADMINISTRATOR)


@pytest.mark.parametrize("role", Role)
def test_an_administrator_alone_has_the_right_of_one(role: Role) -> None:
    assert has_right(_user(role), Right.ADMINISTER) is (role == Role.ADMINISTRATOR)


@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize("right", OF_A_PLACE)
def test_in_a_project_every_user_has_every_right(role: Role, right: Right) -> None:
    assert has_right(_user(role), right, Place(project_id=uuid4()))


@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize("right", OF_A_PLACE)
def test_what_is_private_is_for_its_user_alone(role: Role, right: Right) -> None:
    user = _user(role)
    assert has_right(user, right, Place(private_to=user.id))
    assert not has_right(user, right, Place(private_to=uuid4()))


@pytest.mark.parametrize("right", OF_A_PLACE)
def test_without_a_place_nobody_has_a_right_there(right: Right) -> None:
    user = _user(Role.ADMINISTRATOR)
    assert not has_right(user, right)
    # One that belongs to nobody is a mistake, and no place that is open to all.
    assert not has_right(user, right, Place())


@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize("right", [Right.SIGN_IN, Right.NOTHING])
def test_every_user_has_the_rest(role: Role, right: Right) -> None:
    assert has_right(_user(role), right)


def _user(role: Role) -> User:
    now = datetime.now(UTC)
    return User(
        uuid4(),
        "Ada",
        role=role,
        active=True,
        one_time_until=None,
        password_set_at=now,
        created_at=now,
        last_sign_in_at=None,
    )
