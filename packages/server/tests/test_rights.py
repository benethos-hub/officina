"""The role of a user, and how the user stands to a place, say what the user may do."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.users import Access, OwnAccess, Role
from benethos_officina_server.domain.rights import Right, Ruling, access_at, has_right
from benethos_officina_server.shared.places import Place
from benethos_officina_server.shared.users import User

OF_A_PLACE = (Right.READ, Right.OPERATE, Right.OWN)
ALLOWED, REFUSED, UNKNOWN = Ruling.ALLOWED, Ruling.REFUSED, Ruling.UNKNOWN
OPEN, PRIVATE = pytest.mark.projects("open"), pytest.mark.projects("private")


@pytest.mark.parametrize("role", Role)
def test_an_administrator_alone_has_the_right_of_one(role: Role) -> None:
    ruling = ALLOWED if role == Role.ADMINISTRATOR else REFUSED
    assert has_right(_user(role), Right.ADMINISTER) is ruling


@OPEN
@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize("access", [None, *Access])
def test_while_projects_are_open_every_user_has_every_right_in_each(
    role: Role, access: Access | None
) -> None:
    place = Place(project_id=uuid4(), owner_id=uuid4(), access=access)
    assert [has_right(_user(role), one, place) for one in OF_A_PLACE] == [ALLOWED] * 3


@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize(
    "project_id",
    [
        pytest.param(uuid4(), id="project", marks=PRIVATE),
        pytest.param(None, id="chat", marks=PRIVATE),
        # No chat is ever open to everybody.
        pytest.param(None, id="chat beside open projects", marks=OPEN),
    ],
)
@pytest.mark.parametrize(
    ("access", "rulings"),
    [
        (None, (UNKNOWN, UNKNOWN, UNKNOWN)),
        (Access.READ, (ALLOWED, REFUSED, REFUSED)),
        (Access.WRITE, (ALLOWED, ALLOWED, REFUSED)),
    ],
)
def test_who_owns_a_place_has_every_right_and_others_have_what_they_were_given(
    role: Role,
    project_id: UUID | None,
    access: Access | None,
    rulings: tuple[Ruling, ...],
) -> None:
    user = _user(role)
    own = Place(project_id=project_id, owner_id=user.id)
    other = Place(project_id=project_id, owner_id=uuid4(), access=access)
    assert [has_right(user, one, own) for one in OF_A_PLACE] == [ALLOWED] * 3
    assert tuple(has_right(user, one, other) for one in OF_A_PLACE) == rulings
    # The same in one word, as a page is told it.
    assert access_at(user.id, own) == OwnAccess.OWNER
    assert access_at(user.id, other) == access


@PRIVATE
def test_an_access_takes_nothing_from_the_owner() -> None:
    user = _user(Role.USER)
    place = Place(project_id=uuid4(), owner_id=user.id, access=Access.READ)
    assert access_at(user.id, place) == OwnAccess.OWNER


@pytest.mark.parametrize("right", OF_A_PLACE)
def test_without_a_place_nobody_has_a_right_there(right: Right) -> None:
    user = _user(Role.ADMINISTRATOR)
    assert has_right(user, right) is UNKNOWN
    # One that is no project and belongs to nobody is a mistake.
    assert has_right(user, right, Place()) is UNKNOWN


@pytest.mark.parametrize("role", Role)
@pytest.mark.parametrize("right", [Right.SIGN_IN, Right.NOTHING])
def test_every_user_has_the_rest(role: Role, right: Right) -> None:
    assert has_right(_user(role), right) is ALLOWED


def test_only_what_is_allowed_counts_as_true() -> None:
    assert [one for one in Ruling if one] == [ALLOWED]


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
