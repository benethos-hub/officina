"""A command that a fixed rule allowed gets no network and no credential."""

from __future__ import annotations

from types import SimpleNamespace
from typing import Any
from uuid import uuid4

import pytest
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.commands.check import Verdict
from benethos_officina_worker.shared.containers import ContainerError, Ended
from benethos_officina_worker.turns.commands import CommandsOfAgent
from benethos_officina_worker.turns.remote import RemoteOfAgent
from given_messages import given

ADDRESS = "https://git.example.org/one/parking.git"
SIGN_IN = SimpleNamespace(strike=str)


class Copies:
    """Notes how each command ran, and whether the credential was in the copy then."""

    def __init__(self) -> None:
        self.ran: list[tuple[str, bool, bool]] = []
        self.entered: list[str] = []
        self.held = False
        self.stuck = False

    async def command(
        self, _: Any, command: str, *, network: bool, within: float
    ) -> Ended:
        self.ran.append((command, network, self.held))
        return Ended(0, "")

    def parts_of(self, _: Any) -> Any:
        return None

    def origin_in(self, _: Any, address: str, sign_in: Any) -> Any:
        def put_in() -> None:
            self.entered.append(address)
            self.held = self.held or sign_in is not None

        def take_out() -> None:
            if self.stuck:
                raise ContainerError("Docker did not answer.")
            self.held = False

        return SimpleNamespace(put_in=put_in, take_out=take_out, pushes=lambda: [])


class Check:
    """A rule allows the tests, and the judge everything else."""

    async def verdict_on(self, command: str, *_: Any) -> Verdict:
        stage: Any = "rules" if command.startswith("pytest") else "judge"
        return Verdict(stage, "allow", "So.")


class Reporter:
    async def add(self, *_: Any) -> None:
        return None


class SignIns:
    async def ask(self, *_: Any) -> Any:
        return SIGN_IN


@pytest.fixture
def copies() -> Copies:
    return Copies()


@pytest.fixture
async def remote(copies: Copies) -> RemoteOfAgent:
    place = given(Workplace, owner=uuid4(), origin=None)
    parts: Any = (copies, place, ADDRESS, SignIns(), Reporter())
    remote = RemoteOfAgent(*parts)
    await remote.begin()
    return remote


def _commands(copies: Copies, remote: RemoteOfAgent | None) -> CommandsOfAgent:
    place = given(Workplace, owner=uuid4(), origin=None)
    parts: Any = (copies, place, True, Check(), Reporter())
    return CommandsOfAgent(*parts, asks_person=True, remote=remote)


async def _run(commands: CommandsOfAgent, *each: str) -> None:
    for number, command in enumerate(each):
        await commands.check(str(number), command)
        await commands.run(str(number), command)


async def test_only_a_command_that_was_seen_gets_network_and_credential(
    copies: Copies, remote: RemoteOfAgent
) -> None:
    commands = _commands(copies, remote)
    await _run(commands, "pytest a.py", "make", "pytest b.py", "pytest c.py", "make")
    assert copies.ran == [
        ("pytest a.py", False, False),
        ("make", True, True),
        ("pytest b.py", False, False),
        ("pytest c.py", False, False),
        ("make", True, True),
    ]
    await remote.end()
    assert not copies.held


async def test_the_copy_knows_the_remote_before_the_first_command_by_a_rule(
    copies: Copies, remote: RemoteOfAgent
) -> None:
    await _run(_commands(copies, remote), "pytest a.py")
    assert copies.entered == [ADDRESS]


async def test_a_command_that_a_person_allowed_gets_both(
    copies: Copies, remote: RemoteOfAgent
) -> None:
    # It comes again in a later turn and is not checked there.
    await _commands(copies, remote).run("one", "pytest a.py")
    assert copies.ran == [("pytest a.py", True, True)]


async def test_a_command_by_a_rule_does_not_run_beside_the_credential(
    copies: Copies, remote: RemoteOfAgent
) -> None:
    commands = _commands(copies, remote)
    await _run(commands, "make")
    copies.stuck = True
    with pytest.raises(ToolFailed, match="could not be taken out"):
        await _run(commands, "pytest a.py")
    assert len(copies.ran) == 1
    # The end of the turn tries again.
    copies.stuck = False
    await remote.end()
    assert not copies.held


async def test_a_type_without_a_remote_has_the_network_alone(copies: Copies) -> None:
    await _run(_commands(copies, None), "pytest a.py", "make")
    assert copies.ran == [("pytest a.py", False, False), ("make", True, False)]
