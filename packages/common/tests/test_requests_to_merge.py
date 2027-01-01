"""What a request to merge is, and where its page lies."""

from __future__ import annotations

import pytest
from pydantic import ValidationError

from benethos_officina_common.messaging.event_data import AgentFinishedData
from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Requested,
    RequestToMerge,
    address_of_request,
)
from benethos_officina_common.texts import MAX_NUMBER, MAX_REMOTE_ADDRESS, cut_text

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


def test_the_longest_address_of_a_request_fits() -> None:
    remote = "https://git.example.org/".ljust(MAX_REMOTE_ADDRESS, "a")
    address = address_of_request(GitServer.GITLAB, remote, MAX_NUMBER)
    found = Requested(commit=COMMIT, number=MAX_NUMBER, address=address, missing=None)
    assert found.address == address


@pytest.mark.parametrize(
    ("commit", "number", "address", "missing"),
    [
        (COMMIT, 12, None, None),
        (COMMIT, None, CARS, None),
        (None, 12, CARS, "no_request"),
        (COMMIT, None, None, "made_before"),
        (None, 12, CARS, "made_before"),
        (None, None, None, None),
        (COMMIT, None, None, "remote_silent"),
        (COMMIT, MAX_NUMBER + 1, CARS, None),
        (COMMIT, 12, CARS * 20, None),
    ],
)
def test_what_does_not_fit_together_is_refused(
    commit: str | None, number: int | None, address: str | None, missing: str | None
) -> None:
    given = {"commit": commit, "number": number, "address": address, "missing": missing}
    with pytest.raises(ValidationError):
        Requested.model_validate(given)


@pytest.mark.parametrize(
    "fields",
    [
        {"branch": "--mirror"},
        {"target": "--mirror"},
        {"target": "x;env>../temp/e;git${IFS}push"},
        {"target": "main other"},
    ],
)
def test_a_name_that_could_be_more_than_a_branch_is_refused(
    fields: dict[str, str],
) -> None:
    known = {"commit": COMMIT, "target": "main", "branch": "cars", "title": "Cars"}
    RequestToMerge.model_validate(known | {"git_server": GitServer.FORGEJO})
    with pytest.raises(ValidationError):
        RequestToMerge.model_validate(known | fields | {"git_server": "forgejo"})
