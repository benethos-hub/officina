"""A request to merge at the Git server of a project, which a push opens."""

from __future__ import annotations

from enum import StrEnum
from typing import Annotated, Literal

from pydantic import Field

from benethos_officina_common.messages import Message
from benethos_officina_common.texts import AnyBranch, BranchName, Commit, Name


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
    # then says which one it names itself.
    target: AnyBranch | None
    # The branch that is pushed, or the topic where a request needs no branch.
    branch: BranchName
    title: Name


class Requested(Message):
    """What a worker found at the remote after the push. No agent says any of it."""

    kind: Literal["request_to_merge"] = "request_to_merge"
    # Where the request or the branch stands. Missing when neither was found.
    commit: Commit | None
    # Both are missing for a branch without a request.
    number: Annotated[int, Field(ge=1)] | None
    address: str | None
    # Why there is nothing: no request or no branch at the confirmed commit, or a
    # remote that does not answer.
    missing: Literal["no_request", "not_pushed", "remote_silent"] | None


def address_of_request(git_server: GitServer, remote: str, number: int) -> str:
    """Return the address of the page of a request.

    ``remote`` is the address of the repository. Raise ``ValueError`` for a product
    where a push opens none.
    """
    if (pages := _PAGES.get(git_server)) is None:
        raise ValueError(f"a push opens no request at {git_server}")
    return f"{remote.removesuffix('.git')}/{pages}/{number}"
