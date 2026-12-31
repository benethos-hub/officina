"""What a request to merge is, and where its page lies."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from benethos_officina_common.messaging.events import AgentFinishedData
from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Requested,
    RequestToMerge,
    address_of_request,
)
from benethos_officina_common.texts import cut_text

COMMIT = "a" * 40
CARS = "https://git.example.org/trial/cars"


@pytest.mark.parametrize("remote", [CARS, f"{CARS}.git"])
@pytest.mark.parametrize(
    ("git_server", "page"),
    [
        (GitServer.FORGEJO, "pulls/12"),
        (GitServer.GITEA, "pulls/12"),
        (GitServer.GITLAB, "-/merge_requests/12"),
    ],
)
def test_the_page_lies_below_the_repository(
    git_server: GitServer, page: str, remote: str
) -> None:
    assert address_of_request(git_server, remote, 12) == f"{CARS}/{page}"


def test_a_push_opens_no_request_at_github() -> None:
    with pytest.raises(ValueError, match="opens no request"):
        address_of_request(GitServer.GITHUB, CARS, 12)


def test_the_end_of_an_agent_says_what_was_found() -> None:
    address = address_of_request(GitServer.FORGEJO, CARS, 12)
    found = Requested(commit=COMMIT, number=12, address=address, missing=None)
    data = AgentFinishedData(
        result=cut_text("Done."),
        requests=1,
        input_tokens=1,
        output_tokens=1,
        outcome=found,
    )
    assert AgentFinishedData.model_validate_json(data.model_dump_json()) == data


def test_a_branch_that_could_be_an_option_is_refused() -> None:
    with pytest.raises(ValidationError):
        RequestToMerge(
            git_server=GitServer.FORGEJO,
            commit=COMMIT,
            target="main",
            branch="--mirror",
            title="Cars",
        )
