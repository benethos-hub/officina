"""Check and run the shell commands of one agent in one turn."""

from __future__ import annotations

from collections.abc import Callable
from typing import Final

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
# Another word or a path can stand in front of Git, on the same line.
_BEFORE = (
    r"(.*[;&|(\n`{][ \t]*)?"
    r"((command|env|exec|nohup|time(out\s+\S+)?|xargs|[A-Za-z_]+=\S*+)[ \t]+)*"
    r"([^\s;&|(`{]*/|\\)?"
)
# How a rule begins that looks for a verb of Git. The rules in config/checks begin in
# the same way. The options that are named here take the next word as their value. One
# that Git gets later has to be added in both places. Until then the judge decides.
# An option in ``(?>`` is read in one way alone. A plus behind the star does not do the
# same in every version of Python 3.11 and 3.12.
_WITH_VALUE = "-git-dir|-work-tree|-namespace"
GIT: Final = rf"{_BEFORE}git(?>\s+-(?:(?:[Cc]|{_WITH_VALUE})\s+)?\S+)*\s+"
# The same, but it ends in front of an option that sets something.
_GIT_THAT_SETS = (
    rf"{_BEFORE}git(?>\s+-(?!c\b|-config-env\b)(?:(?:C|{_WITH_VALUE})\s+)?\S+)*\s+"
)
# What Git is refused in a run that opens a request to merge.
_NO_PUSH = (rf"{GIT}(push|config)\b.*", rf"{_GIT_THAT_SETS}(-c|--config-env)\b.*")


class CommandsOfAgent:
    """Runs the commands of an agent in the sandbox of its workplace."""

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
        # The calls whose command no judge and no person saw.
        self._by_rule: set[str] = set()

    async def check(
        self, call_id: str, command: str, skills: tuple[str, ...] = ()
    ) -> Verdict:
        """Return the verdict on a command and report it."""
        strike = None if self._remote is None else self._remote.strike
        scripts = Scripts(self._copies.parts_of(self._workplace), strike)
        verdict = await self._check.verdict_on(command, scripts, skills)
        await self._reporter.add(CommandChecked, checked(call_id, verdict))
        if verdict.stage == "rules":
            self._by_rule.add(call_id)
        else:
            self._by_rule.discard(call_id)
        return verdict

    async def run(self, call_id: str, command: str) -> Ended:
        """Run a command.

        One that a fixed rule allowed gets no network and no credential. The rule knows
        its words alone, and a test run executes what the agent wrote.
        """
        seen = call_id not in self._by_rule
        try:
            if self._remote is not None:
                await (self._remote.put_in() if seen else self._remote.keep_out())
            ended = await self._copies.command(
                self._workplace,
                command,
                network=self._network and seen,
                within=self.within,
            )
        except (ContainerError, CopyError) as error:
            raise ToolFailed(f"The command did not run. {error}") from None
        if self._remote is not None and seen:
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
    if briefing.check is None or workplace is None or not copies.runs_commands:
        return None
    rules, kind = briefing.check, briefing.type
    if briefing.ends == "request_to_merge":
        # The worker makes the push. A command gets no credential and no network then,
        # whatever the type says, so the refusal only spares the agent a try.
        rules = rules.model_copy(update={"refuse": (*rules.refuse, *_NO_PUSH)})
        kind = kind.model_copy(update={"network": False, "remote": False})
        remote = None
    check = CommandCheck(
        rules,
        kind,
        briefing.task,
        model_for,
        instructions=briefing.instructions,
        thread_branch=briefing.thread_branch,
    )
    return CommandsOfAgent(
        copies,
        workplace,
        kind.network,
        check,
        reporter,
        asks_person=briefing.check.person,
        remote=remote,
    )
