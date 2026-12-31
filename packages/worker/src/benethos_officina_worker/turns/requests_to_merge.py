"""Ask the remote of a project for what an agent pushed there.

Neither the words of the agent nor what the push printed counts. Git shows a request to
merge as a reference with its number. It does not show whether the request is open.
"""

from __future__ import annotations

import asyncio
import logging
import re
from typing import Final

from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Requested,
    RequestToMerge,
    address_of_request,
)
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import GitError
from benethos_officina_worker.turns.remote import RemoteOfAgent

# How each product names the reference of a request.
_REFERENCES: Final = {
    GitServer.FORGEJO: "refs/pull/*/head",
    GitServer.GITEA: "refs/pull/*/head",
    GitServer.GITLAB: "refs/merge-requests/*/head",
}
# A remote can show a request a moment after the push.
_LOOKS: Final = 3
_BETWEEN: Final = 1.0

_log = logging.getLogger(__name__)


class RequestAtRemote:
    """The request to merge that an agent is to open."""

    def __init__(self, request: RequestToMerge, remote: RemoteOfAgent) -> None:
        self._request = request
        self._remote = remote

    async def find(self) -> Requested:
        """Return what the remote has at the confirmed commit."""
        looks = 0
        while True:
            found = await self._look()
            looks += 1
            if found.missing in (None, "remote_silent") or looks == _LOOKS:
                return found
            await asyncio.sleep(_BETWEEN)

    async def _look(self) -> Requested:
        request = self._request
        branch = f"refs/heads/{request.branch}"
        pattern = _REFERENCES.get(request.git_server)
        try:
            there = await self._remote.references(pattern or branch)
        except (CopyError, GitError):
            _log.warning("The remote did not say whether it has a request to merge.")
            return _nothing("remote_silent")
        if pattern is None:
            if there.get(branch) != request.commit:
                return _nothing("not_pushed")
            return Requested(
                commit=request.commit, number=None, address=None, missing=None
            )
        form = re.compile(re.escape(pattern).replace(r"\*", "([1-9][0-9]*)"))
        numbers = [
            int(name[1])
            for one, commit in there.items()
            if commit == request.commit and (name := form.fullmatch(one))
        ]
        if not numbers:
            return _nothing("no_request")
        # The newest one, since an earlier one can be closed.
        number = max(numbers)
        address = address_of_request(request.git_server, self._remote.address, number)
        return Requested(
            commit=request.commit, number=number, address=address, missing=None
        )


def _nothing(missing: str) -> Requested:
    return Requested.model_validate(
        {"commit": None, "number": None, "address": None, "missing": missing}
    )


def request_for(
    briefing: Briefing, remote: RemoteOfAgent | None
) -> RequestAtRemote | None:
    """Return the request that an agent is to open, or ``None`` without one."""
    if briefing.request_to_merge is None or remote is None:
        return None
    return RequestAtRemote(briefing.request_to_merge, remote)


async def with_target(briefing: Briefing, remote: RemoteOfAgent | None) -> Briefing:
    """Return the briefing with the branch to merge into, once somebody knows it.

    When the server knows none, that is the one that the remote names itself.
    """
    request = briefing.request_to_merge
    if request is None or request.target is not None or remote is None:
        return briefing
    try:
        target = await remote.own_branch()
    except CopyError:
        _log.warning("The remote did not say which branch it names itself.")
        return briefing
    known = request.model_copy(update={"target": target})
    return briefing.model_copy(update={"request_to_merge": known})
