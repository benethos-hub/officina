"""The remote of a project during a turn of an agent."""

from __future__ import annotations

import asyncio
import logging
from collections.abc import Sequence
from contextlib import suppress
from typing import Literal, Protocol
from uuid import UUID

from benethos_officina_common.messaging.credentials import (
    AskCredential,
    CredentialGiven,
)
from benethos_officina_common.messaging.event_data import BranchPushedData
from benethos_officina_common.messaging.events import BranchPushed
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing, Source, Workplace
from benethos_officina_common.texts import MAX_BRANCH, cut_name
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.copies.git import GitError
from benethos_officina_worker.copies.origin import Origin
from benethos_officina_worker.copies.remotes import (
    branches_at,
    own_branch_of,
    push,
    references_at,
)
from benethos_officina_worker.shared.containers import ContainerError
from benethos_officina_worker.shared.signing_in import SignIn
from benethos_officina_worker.tools.calls import given_id
from benethos_officina_worker.turns.reporting import Reporter

_log = logging.getLogger(__name__)


class CredentialServer(Protocol):
    """Where a credential comes from. The connection to the server is one."""

    async def ask_credential(
        self, request: AskCredential
    ) -> CredentialGiven | NotAllowed: ...


class SignIns:
    """Asks for the credential of a remote in one turn of an agent.

    It is kept in memory alone.
    """

    def __init__(self, server: CredentialServer, agent_id: UUID, turn: int) -> None:
        self._server = server
        self._agent_id = agent_id
        self._turn = turn

    async def ask(self, address: str, use: Literal["fetch", "agent"]) -> SignIn | None:
        """Return what signs in at a remote, or ``None`` when the project has nothing.

        Raise ``CopyError`` with the reason of the server when it gives none.
        """
        answer = await self._server.ask_credential(
            AskCredential(
                agent_id=self._agent_id, turn=self._turn, address=address, use=use
            )
        )
        if isinstance(answer, NotAllowed):
            raise CopyError(answer.reason)
        if answer.credential is None:
            return None
        return SignIn(address, answer.credential)


class RemoteOfAgent:
    """The remote of the project, for the commands of an agent in one turn.

    The credential goes into the copy with the first command that gets it. It comes out
    before one that does not, and at the end of the turn. A turn without a command
    leaves the copy as it is.
    """

    def __init__(
        self,
        copies: Copies,
        workplace: Workplace,
        address: str,
        sign_ins: SignIns,
        reporter: Reporter,
    ) -> None:
        self._copies = copies
        self._workplace = workplace
        self._address = address
        self._sign_ins = sign_ins
        self._reporter = reporter
        self._sign_in: SignIn | None = None
        self._putting: asyncio.Task[Origin] | None = None
        self._origin: Origin | None = None
        # Whether this turn made sure that no credential lies in the copy.
        self._kept_out = False
        # The pushes that were there before the turn or are looked up already.
        self._known: set[str] | None = None

    async def begin(self) -> None:
        """Ask for the credential, or raise ``CopyError`` when it is refused."""
        self._sign_in = await self._sign_ins.ask(self._address, "agent")

    @property
    def address(self) -> str:
        """The address of the remote. It holds no credential."""
        return self._address

    async def references(self, pattern: str) -> dict[str, str]:
        """Ask the remote for references by a pattern, or raise ``GitError``."""
        return await asyncio.to_thread(
            references_at,
            self._copies.outside,
            self._address,
            self._sign_in,
            pattern,
        )

    async def own_branch(self) -> str | None:
        """Ask the remote for the branch that it names itself.

        Raise ``CopyError``.
        """
        if self._sign_in is None:
            await self.begin()
        return await asyncio.to_thread(
            own_branch_of, self._copies.outside, self._address, self._sign_in
        )

    async def push(self, what: str, options: Sequence[str]) -> str:
        """Push from the folder of the project and return the answer of the remote.

        The credential is in the environment of this one call. The place of the agent
        asks for it when it opens, with ``begin``, before any tool runs. Raise
        ``CopyError`` or ``GitError``.
        """
        return await asyncio.to_thread(self._push, what, options)

    def _push(self, what: str, options: Sequence[str]) -> str:
        folder = self._copies.repository
        if folder is None:
            raise CopyError("The run has no repository.")
        return push(folder, self._address, self._sign_in, what, options)

    def strike(self, text: str) -> str:
        return text if self._sign_in is None else self._sign_in.strike(text)

    def holds(self, content: bytes) -> bool:
        return self._sign_in is not None and self._sign_in.holds(content)

    async def put_in(self) -> None:
        """Let the next command work with the remote, or raise ``CopyError``."""
        if self._origin is not None:
            return
        self._kept_out = False
        self._putting = asyncio.create_task(asyncio.to_thread(self._put_in))
        try:
            # What is begun in a thread goes on when the turn is cancelled.
            self._origin = await asyncio.shield(self._putting)
        except (ContainerError, GitError):
            raise CopyError("The remote could not be entered in the copy.") from None

    def _put_in(self) -> Origin:
        origin = self._copies.origin_in(self._workplace, self._address, self._sign_in)
        origin.put_in()
        if self._known is None:
            self._known = {push.line for push in origin.pushes()}
        return origin

    async def keep_out(self) -> None:
        """Let the next command run without the credential, or raise ``CopyError``.

        The copy knows the address of the remote all the same.
        """
        if self._kept_out:
            return
        await self._settled()
        try:
            await asyncio.to_thread(self._keep_out)
        except (ContainerError, GitError):
            raise CopyError(
                "The credential for the remote could not be taken out of the copy."
            ) from None
        self._putting = self._origin = None
        self._kept_out = True

    def _keep_out(self) -> None:
        # A worker that was lost in an earlier turn can have left it there.
        self._take_out()
        self._copies.origin_in(self._workplace, self._address, None).put_in()

    async def report_pushes(self, call_id: str) -> None:
        """Report the branches that the last command pushed.

        A command can write anything into the record of the copy. So a branch counts
        only when the remote has it at that commit.
        """
        if self._origin is None or self._known is None:
            return
        try:
            pushes = await asyncio.to_thread(self._origin.pushes)
            new = {
                one.branch: one.commit for one in pushes if one.line not in self._known
            }
            self._known |= {one.line for one in pushes}
            if not new:
                return
            there = await asyncio.to_thread(
                branches_at, self._copies.outside, self._address, self._sign_in
            )
        except (ContainerError, CopyError, GitError):
            _log.warning(
                "Whether agent %s pushed a branch is not known.", self._workplace.owner
            )
            return
        for branch, commit in new.items():
            if there.get(branch) == commit:
                pushed = BranchPushedData(
                    call_id=given_id(call_id),
                    branch=cut_name(branch, MAX_BRANCH),
                    commit=commit,
                )
                await self._reporter.add(BranchPushed, pushed)

    async def end(self) -> None:
        """Take the credential out of the copy, if it was put in."""
        if self._putting is None:
            return
        await self._settled()
        try:
            await asyncio.to_thread(self._take_out)
        except (ContainerError, CopyError):
            _log.warning(
                "The credential for the remote stays in the copy of agent %s until the"
                " next turn or until the copy is closed.",
                self._workplace.owner,
            )

    async def _settled(self) -> None:
        """Wait until what was begun is in the copy. It can have failed."""
        if self._putting is not None:
            with suppress(ContainerError, CopyError, GitError):
                await self._putting

    def _take_out(self) -> None:
        self._copies.origin_in(self._workplace, self._address, None).take_out()


def remote_for(
    briefing: Briefing,
    source: Source | None,
    copies: Copies,
    workplace: Workplace | None,
    sign_ins: SignIns,
    reporter: Reporter,
) -> RemoteOfAgent | None:
    """Return the remote for the commands of an agent, or ``None`` without one."""
    remote = None if source is None else source.remote
    if not briefing.type.remote or remote is None or workplace is None:
        return None
    if not copies.runs_commands:
        return None
    return RemoteOfAgent(copies, workplace, remote.address, sign_ins, reporter)
