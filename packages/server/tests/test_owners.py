"""A project belongs to one user, who can give it to another one."""

from __future__ import annotations

from uuid import uuid4

from benethos_officina_server.domain.rights import may_hand_over


def test_the_owner_alone_may_hand_a_project_over() -> None:
    owner = uuid4()
    assert may_hand_over(owner, owner)
    assert not may_hand_over(uuid4(), owner)
