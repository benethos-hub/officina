"""Check and run the shell commands of one agent in one turn."""

from __future__ import annotations

from collections.abc import Callable

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.models import Model

from benethos_officina_common.messaging.events import CommandChecked
from benethos_officina_common.messaging.turns import Briefing, Workplace
from benethos_officina_worker.commands.check import CommandCheck, Verdict
from benethos_officina_worker.commands.scripts import Scripts
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.errors import CopyError
from benethos_officina_worker.shared.containers import ContainerError, Ended
from benethos_officina_worker.turns.remote import RemoteOfAgent
from benethos_officina_worker.turns.reporting import Reporter, checked

# How long one command may take, in seconds.
_WITHIN = 300.0


class CommandsOfAgent:
    """Runs the commands of an agent in the container of its workplace."""

    within = _WITHIN

    def __init__(
        self,
        copies: Copies,
        workplace: Workplace,
        network: bool,
        check: CommandCheck,
        reporter: Reporter,
        *,
        asks_person: bool,
        remote: RemoteOfAgent | None = None,
    ) -> None:
        self.asks_person = asks_person
        self._copies = copies
        self._workplace = workplace
        self._network = network
        self._check = check
        self._reporter = reporter
        self._remote = remote

    async def check(self, call_id: str, command: str) -> Verdict:
        """Return the verdict on a command and report it."""
        strike = None if self._remote is None else self._remote.strike
        scripts = Scripts(self._copies.parts_of(self._workplace), strike)
        verdict = await self._check.verdict_on(command, scripts)
        await self._reporter.add(CommandChecked, checked(call_id, verdict))
        return verdict

    async def run(self, call_id: str, command: str) -> Ended:
        try:
            if self._remote is not None:
                await self._remote.put_in()
            ended = await self._copies.command(
                self._workplace, command, network=self._network, within=self.within
            )
        except (ContainerError, CopyError) as error:
            raise ToolFailed(f"The command did not run. {error}") from None
        if self._remote is not None:
            await self._remote.report_pushes(call_id)
        return ended


def commands_for(
    briefing: Briefing,
    copies: Copies,
    workplace: Workplace | None,
    model_for: Callable[[str], Model],
    reporter: Reporter,
    remote: RemoteOfAgent | None = None,
) -> CommandsOfAgent | None:
    """Return what runs the commands of an agent, or ``None`` when nothing can."""
    if briefing.check is None or workplace is None or not copies.take_commands:
        return None
    check = CommandCheck(briefing.check, briefing.type, briefing.task, model_for)
    return CommandsOfAgent(
        copies,
        workplace,
        briefing.type.network,
        check,
        reporter,
        asks_person=briefing.check.person,
        remote=remote,
    )
