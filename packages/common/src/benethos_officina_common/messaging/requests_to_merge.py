"""A request to merge at the Git server of a project, which a push opens."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal, Self

from pydantic import Field, model_validator

from benethos_officina_common.messages import Message
from benethos_officina_common.texts import (
    MAX_NUMBER,
    MAX_REMOTE_ADDRESS,
    BranchName,
    Commit,
    Name,
)

# The address of a remote with the page and the number behind it.
MAX_PAGE_ADDRESS = MAX_REMOTE_ADDRESS + 40


class GitServer(StrEnum):
    """Which product the remote of a project is. A person names it.

    Each takes another push. A push for the wrong product can succeed and open nothing.
    """

    FORGEJO = "forgejo"
    GITEA = "gitea"
    GITLAB = "gitlab"
    # A push opens nothing here. The branch is pushed, and a person does the rest.
    GITHUB = "github"


# Where the pages of the requests lie, below the address of the repository.
_PAGES = {
    GitServer.FORGEJO: "pulls",
    GitServer.GITEA: "pulls",
    GitServer.GITLAB: "-/merge_requests",
}


class RequestToMerge(Message):
    """What an agent is to ask for at the remote of its project."""

    git_server: GitServer
    # What a person confirmed. Nothing else is pushed.
    commit: Commit
    # The branch that it is to be merged into. Missing when nobody knows it. The remote
    # then says which one it names itself. It becomes a part of what is pushed to, so
    # not every name that Git takes will do.
    target: BranchName | None
    # The branch that is pushed, or the topic where a request needs no branch.
    branch: BranchName
    title: Name


Missing = Literal[
    "no_request", "not_pushed", "remote_silent", "made_before", "target_refused"
]


class Requested(Message):
    """What a worker found at the remote after the push. No agent says any of it."""

    kind: Literal["request_to_merge"] = "request_to_merge"
    # Where the request or the branch stands. Missing when neither was found.
    commit: Commit | None
    # Both are missing for a branch without a request.
    number: Annotated[int, Field(ge=1, le=MAX_NUMBER)] | None
    address: Annotated[str, Field(max_length=MAX_PAGE_ADDRESS)] | None
    # Why this run made nothing: the remote shows no request or no branch at the
    # confirmed commit, it does not answer, or the name of the branch to merge into
    # does not fit. With ``made_before`` it has a request at this commit that the run
    # did not make. Its number and its address stand above then.
    missing: Missing | None

    @model_validator(mode="after")
    def _names_a_request_or_none(self) -> Self:
        if (self.number is None) != (self.address is None):
            raise ValueError("a request has a number and an address")
        if self.missing == "made_before":
            if self.number is None:
                raise ValueError("a request that was made before has a number")
        elif self.missing is not None and self.number is not None:
            raise ValueError("a request that is missing has no number")
        if (self.commit is None) != (self.missing not in (None, "made_before")):
            raise ValueError("what was found stands at a commit")
        return self


def address_of_request(git_server: GitServer, remote: str, number: int) -> str:
    """Return the address of the page of a request.

    ``remote`` is the address of the repository. Raise ``ValueError`` for a product
    where a push opens none.
    """
    if (pages := _PAGES.get(git_server)) is None:
        raise ValueError(f"a push opens no request at {git_server}")
    return f"{remote.removesuffix('.git')}/{pages}/{number}"
