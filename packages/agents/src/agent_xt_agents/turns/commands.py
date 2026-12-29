"""Check and run the shell commands of one agent in one turn."""

from __future__ import annotations

from collections.abc import Callable

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.models import Model

from agent_xt_agents.commands.check import CommandCheck, Verdict
from agent_xt_agents.copies.copies import Copies
from agent_xt_agents.copies.errors import CopyError
from agent_xt_agents.shared.containers import ContainerError, Ended
from agent_xt_agents.turns.remote import RemoteOfAgent
from agent_xt_agents.turns.reporting import Reporter, checked
from agent_xt_common.messaging.events import CommandChecked
from agent_xt_common.messaging.turns import Briefing, WorkingCopy

# How long one command may take, in seconds.
_WITHIN = 300.0


class CommandsOfAgent:
    """Runs the commands of an agent in the container of its working copy."""

    within = _WITHIN

    def __init__(
        self,
        copies: Copies,
        copy: WorkingCopy,
        network: bool,
        check: CommandCheck,
        reporter: Reporter,
        *,
        asks_person: bool,
        remote: RemoteOfAgent | None = None,
    ) -> None:
        self.asks_person = asks_person
        self._copies = copies
        self._copy = copy
        self._network = network
        self._check = check
        self._reporter = reporter
        self._remote = remote

    async def check(self, call_id: str, command: str) -> Verdict:
        """Return the verdict on a command and report it."""
        verdict = await self._check.verdict_on(command)
        await self._reporter.add(CommandChecked, checked(call_id, verdict))
        return verdict

    async def run(self, call_id: str, command: str) -> Ended:
        try:
            if self._remote is not None:
                await self._remote.put_in()
            ended = await self._copies.command(
                self._copy, command, network=self._network, within=self.within
            )
        except (ContainerError, CopyError) as error:
            raise ToolFailed(f"The command did not run. {error}") from None
        if self._remote is not None:
            await self._remote.report_pushes(call_id)
        return ended


def commands_for(
    briefing: Briefing,
    copies: Copies,
    copy: WorkingCopy | None,
    model_for: Callable[[str], Model],
    reporter: Reporter,
    remote: RemoteOfAgent | None = None,
) -> CommandsOfAgent | None:
    """Return what runs the commands of an agent, or ``None`` when nothing can."""
    if briefing.check is None or copy is None or not copies.take_commands:
        return None
    check = CommandCheck(briefing.check, briefing.type, briefing.task, model_for)
    return CommandsOfAgent(
        copies,
        copy,
        briefing.type.network,
        check,
        reporter,
        asks_person=briefing.check.person,
        remote=remote,
    )
