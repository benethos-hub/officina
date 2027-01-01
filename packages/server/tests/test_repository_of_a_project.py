"""The coordinator is told what kind of repository its project has."""

from __future__ import annotations

from datetime import UTC, datetime
from typing import Any
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_server.domain.console.repository import (
    about_places,
    about_repository,
)
from benethos_officina_server.shared.records import Project

NO_REMOTE = "It has no remote. So there is no origin"
MOVES = "a worker moves that branch forward"
STAYS = "does not move that branch"
REMOTE = "https://git.example/team/parking"


def _about(**fields: Any) -> str:
    return about_repository(_project(**fields))


def _project(**fields: Any) -> Project:
    return Project(
        id=uuid4(),
        name="parking",
        has_credential=False,
        created_at=datetime.now(UTC),
        archived_at=None,
        **fields,
    )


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


@pytest.mark.parametrize(
    ("product", "said"),
    [
        (GitServer.GITEA, "with a request to merge it into that branch"),
        (GitServer.GITHUB, "A person makes the request to merge it into that branch"),
    ],
)
def test_it_says_what_becomes_of_a_result_at_a_git_server(
    product: GitServer, said: str
) -> None:
    text = _about(repository="yard", remote=REMOTE, git_server=product)
    assert said in text
    assert MOVES not in text
    assert STAYS not in text


def test_folders_and_links_are_named() -> None:
    link = {"name": "notice", "address": "https://example.org/", "inside": False}
    long = {"name": "wiki", "address": f"https://{'a' * 80}.example/", "inside": True}
    assert about_places(_project()) is None
    text = about_places(_project(folders=("handbook", "plans"), links=(link, long)))
    assert text is not None
    assert (
        "these folders: handbook, plans and these links to sources from outside: notice"
        f" (https://example.org/), wiki (https://{'a' * 72}..., inside the network of"
        " the workers)."
    ) in text
    assert "You cannot." in text
    text = about_places(_project(folders=("handbook",)))
    assert text is not None
    assert "links to sources from outside" not in text


def test_a_project_without_a_repository_says_so() -> None:
    text = _about()
    assert "what it saves to the files of the project" in text
    assert text.startswith("The project has no repository.")
    assert "origin" not in text
