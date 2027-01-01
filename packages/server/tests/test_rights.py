"""The role of a user says what the user may do."""

from __future__ import annotations

from datetime import UTC, datetime
from uuid import uuid4

import pytest

from benethos_officina_common.users import Role
from benethos_officina_server.domain.rights import Act, may
from benethos_officina_server.shared.users import User


@pytest.mark.parametrize("act", Act)
@pytest.mark.parametrize("role", Role)
def test_the_acts_of_an_administrator_are_closed_to_every_other_role(
    role: Role, act: Act
) -> None:
    now = datetime.now(UTC)
    user = User(
        uuid4(),
        "Ada",
        role=role,
        active=True,
        one_time_until=None,
        password_set_at=now,
        created_at=now,
        last_sign_in_at=None,
    )
    assert may(user, act) is (role == Role.ADMINISTRATOR)
