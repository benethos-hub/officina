"""The coordinator is told what kind of repository its project has."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from agent_xt_server.domain.console.repository import about_repository
from agent_xt_server.shared.records import Project

NO_REMOTE = "It has no remote. So there is no origin"
MOVES = "a worker moves that branch forward"
STAYS = "does not move that branch"
REMOTE = "https://git.example/team/parking"


def _about(**fields: Any) -> str:
    project = Project(
        id=uuid4(),
        name="parking",
        has_credential=False,
        created_at=datetime.now(UTC),
        archived_at=None,
        **fields,
    )
    return about_repository(project)


@pytest.mark.parametrize(
    ("fields", "said"),
    [
        (
            {"makes_repository": True, "moves_start": True},
            ["The system made it.", NO_REMOTE, "is checked out there. When", MOVES],
        ),
        (
            {"start_branch": "team/next"},
            [
                "A person named it.",
                NO_REMOTE,
                "starts at the branch team/next. ",
                STAYS,
            ],
        ),
        ({"moves_start": True}, ["A person named it.", NO_REMOTE, MOVES]),
        (
            {"remote": REMOTE, "start_branch": "main", "moves_start": True},
            [f"Its remote is {REMOTE}.", "the branch main of the remote", STAYS],
        ),
        ({"remote": REMOTE}, ["the branch that the remote names as its own", STAYS]),
    ],
)
def test_it_says_what_there_is_and_what_moves(
    fields: dict[str, Any], said: list[str]
) -> None:
    text = _about(repository="yard", **fields)
    for one in said:
        assert one in text
    assert (NO_REMOTE in text) == ("remote" not in fields)
    assert (MOVES in text) != (STAYS in text)
    assert "You have no Git" in text


def test_a_project_without_a_repository_says_so() -> None:
    text = _about()
    assert text.startswith("The project has no repository.")
    assert "origin" not in text
