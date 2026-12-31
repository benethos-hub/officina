"""Open a request to merge at the remote of a project.

A push opens it, and each product takes another one. Git shows a request as a reference
with its number. It does not show who made it or whether it is open. So the worker looks
at the remote before its push and after it, and counts what this push made.
"""

from __future__ import annotations

import asyncio
import logging
import re
from base64 import b64encode
from typing import Final
from urllib.parse import urlsplit

from pydantic import TypeAdapter, ValidationError
from pydantic_ai import ModelRetry

from benethos_officina_common.forms_of_secrets import secret_in
from benethos_officina_common.messaging.requests_to_merge import (
    GitServer,
    Missing,
    Requested,
    RequestToMerge,
    address_of_request,
)
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.texts import MAX_NUMBER, BranchName
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import GitError
from benethos_officina_worker.tools.texts import seen_of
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
# The most that is passed on of what a remote answered, in characters.
_MOST_SAID: Final = 1_000
_PAGE = re.compile(r"https?://[!-~]+")
# The beginning of a line in the form of GitLab, with a slash behind it.
_COMMAND = re.compile(r"((?:^|\\n)[ \t]*)/")
# It says that base64 follows. A title is sent as it is.
_MARK = re.compile(r"^(?:\{base64\}\s*)+")
_BRANCH: Final[TypeAdapter[str]] = TypeAdapter(BranchName)
_WHY: Final[dict[Missing, str]] = {
    "no_request": "The Git server shows no request to merge at the confirmed commit.",
    "not_pushed": "The Git server does not have the branch at the confirmed commit.",
    "remote_silent": "The Git server did not answer.",
    "made_before": "The Git server has a request to merge at the confirmed commit.",
    "target_refused": "The name of the branch to merge into holds a sign that is not"
    " taken. So nothing was pushed.",
}

_MOVED: Final = (
    " It was there before and moved to this commit. Its page can still show its earlier"
    " title and text, and not what was sent now."
)
_NO_TITLE: Final = (
    " The title of the thread was not sent, because it is empty or seems to hold a"
    " secret. The name of the branch was sent in its place."
)

_log = logging.getLogger(__name__)


class RequestAtRemote:
    """The request to merge that a run is for."""

    def __init__(self, request: RequestToMerge, remote: RemoteOfAgent) -> None:
        self._request = request
        self._remote = remote
        # Why nothing can be pushed, once that is known.
        self._hindered: Missing | None = None

    async def begin(self, briefing: Briefing) -> Briefing:
        """Return the briefing with the branch to merge into.

        When the server knows none, that is the one that the remote names itself. A push
        to GitHub needs none.
        """
        if self._request.target is None and self._opens_one:
            try:
                target = await self._remote.own_branch()
            except CopyError:
                self._hindered = "remote_silent"
                return briefing
            if target is None:
                self._hindered = "no_request"
                return briefing
            try:
                _BRANCH.validate_python(target)
            except ValidationError:
                self._hindered = "target_refused"
                return briefing
            self._request = self._request.model_copy(update={"target": target})
        return briefing.model_copy(update={"request_to_merge": self._request})

    async def open(self, text: str) -> tuple[Requested, str]:
        """Push once and return what came of it, for the server and in words.

        The text goes out as it is. Who calls this has checked it.
        """
        if self._hindered is not None:
            return _nothing(self._hindered)
        if self._opens_one and not text:
            raise ModelRetry("The text of the request is empty.")
        try:
            if self._opens_one:
                return await self._push_request(text)
            return await self._push_branch()
        except (CopyError, GitError):
            _log.warning("The remote did not say whether it has a request to merge.")
            return _nothing("remote_silent")

    @property
    def _opens_one(self) -> bool:
        """Whether a push opens a request at this product."""
        return self._request.git_server in _REFERENCES

    async def _push_branch(self) -> tuple[Requested, str]:
        request, name = self._request, f"refs/heads/{self._request.branch}"
        try:
            await self._remote.push(f"{request.commit}:{name}", ())
        except GitError as error:
            return _nothing("not_pushed", error.said)
        if (await self._remote.references(name)).get(name) != request.commit:
            return _nothing("not_pushed")
        found = Requested(
            commit=request.commit, number=None, address=None, missing=None
        )
        return found, (
            f"The branch {request.branch} is at the Git server. A person opens the"
            " request to merge there."
        )

    async def _push_request(self, text: str) -> tuple[Requested, str]:
        known = await self._commits()
        before = self._here(known)
        title = self._title()
        try:
            said = await self._remote.push(
                *_push_for(self._request, title or self._request.branch, text)
            )
        except GitError as error:
            # A push can arrive although its answer is lost. Nobody knows then whose
            # request it is.
            if there := before | self._here(await self._commits()):
                return self._made_before(max(there), error.said)
            return _nothing("no_request", error.said)
        named = self._named_in(said)
        there = before
        for look in range(_LOOKS):
            if look:
                await asyncio.sleep(_BETWEEN)
            there = self._here(await self._commits())
            if mine := (there & named) or (there - before):
                number = max(mine)
                moved = _MOVED if number in known.keys() - before else ""
                return self._found(number), (
                    f"The request to merge {number} stands at the confirmed commit."
                    f"{moved}{'' if title else _NO_TITLE} This text was sent:"
                    f"\n\n{text}"
                )
        if there:
            return self._made_before(max(there), said)
        return _nothing("no_request", said)

    def _title(self) -> str | None:
        """Return the title of the thread, or ``None`` when it is not to be sent."""
        title = _MARK.sub("", seen_of(" ".join(self._request.title.split())))
        if self._remote.strike(title) != title or secret_in(title) is not None:
            return None
        return title or None

    def _here(self, commits: dict[int, str]) -> set[int]:
        """Return the requests that stand at the confirmed commit."""
        return {one for one, at in commits.items() if at == self._request.commit}

    async def _commits(self) -> dict[int, str]:
        """Return the commit of each request there, or raise ``GitError``."""
        pattern = _REFERENCES[self._request.git_server]
        form = re.compile(re.escape(pattern).replace(r"\*", "([1-9][0-9]{0,15})"))
        return {
            number: commit
            for one, commit in (await self._remote.references(pattern)).items()
            if (name := form.fullmatch(one)) and (number := int(name[1])) <= MAX_NUMBER
        }

    def _named_in(self, said: str) -> set[int]:
        """Return the numbers of the requests whose pages an answer names.

        The host can be another one, since a server can know itself by another name.
        """
        pages = {urlsplit(one).path for one in _PAGE.findall(said)}
        numbers = {
            int(end) for page in pages if (end := page.rpartition("/")[2]).isdecimal()
        }
        return {
            one
            for one in numbers
            if 0 < one <= MAX_NUMBER and urlsplit(self._page(one)).path in pages
        }

    def _page(self, number: int) -> str:
        return address_of_request(
            self._request.git_server, self._remote.address, number
        )

    def _found(self, number: int, missing: Missing | None = None) -> Requested:
        return Requested(
            commit=self._request.commit,
            number=number,
            address=self._page(number),
            missing=missing,
        )

    def _made_before(self, number: int, said: str) -> tuple[Requested, str]:
        return self._found(number, "made_before"), _with(
            f"The Git server has the request to merge {number} at the confirmed commit."
            " This run did not make it.",
            said,
        )


def _push_for(request: RequestToMerge, title: str, text: str) -> tuple[str, list[str]]:
    """Return what is pushed to where, and the options for the product.

    The title and the text are checked, so no sign is taken out of them here.
    """
    # An option holds no new line. Each product has a form for it.
    if request.git_server == GitServer.GITLAB:
        # A line that begins with a slash is a command there, such as one to merge.
        lines = _COMMAND.sub(r"\1\\/", text.replace("\n", "\\n"))
        return f"{request.commit}:refs/heads/{request.branch}", [
            "merge_request.create",
            f"merge_request.target={request.target}",
            f"merge_request.title={title}",
            f"merge_request.description={lines}",
        ]
    encoded = b64encode(text.encode()).decode()
    return f"{request.commit}:refs/for/{request.target}/{request.branch}", [
        f"title={title}",
        f"description={{base64}}{encoded}",
    ]


def _nothing(missing: Missing, said: str = "") -> tuple[Requested, str]:
    found = Requested(commit=None, number=None, address=None, missing=missing)
    return found, _with(_WHY[missing], said)


def _with(why: str, said: str) -> str:
    """Add what the remote answered, without signs that nobody sees."""
    if not (seen := seen_of(said)):
        return why
    return f"{why} It answered:\n\n{seen[-_MOST_SAID:]}"


def request_for(
    briefing: Briefing, remote: RemoteOfAgent | None
) -> RequestAtRemote | None:
    """Return the request that a run is to open, or ``None`` without one."""
    if briefing.request_to_merge is None or remote is None:
        return None
    return RequestAtRemote(briefing.request_to_merge, remote)
