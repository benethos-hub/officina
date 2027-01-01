"""What a turn that was broken off left running does not run beside its second try."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from uuid import uuid4

import pytest

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.copies.places import container_of
from benethos_officina_worker.shared.containers import ContainerError, Containers
from benethos_officina_worker.turns.workplace import PlaceOfAgent, WorkplaceOfAgent
from given_copies import copies_of
from given_messages import given

RUN = uuid4()


class Noting(Containers):
    """Stands for the sandboxes and notes which of them are removed."""

    def __init__(self, *, away: bool = False) -> None:
        super().__init__("an-image")
        self.removed: list[str] = []
        self._away = away

    def remove(self, name: str) -> None:
        self.removed.append(name)
        if self._away:
            raise ContainerError("Docker did not answer.")


async def _begin(
    repository: Path, folder: Path, containers: Containers, **how: bool
) -> Workplace:
    """Let a later turn of an agent begin in a workplace that is there."""
    folder.mkdir()
    copies = copies_of(repository, folder, containers)
    workplace = given(Workplace, owner=uuid4(), origin=None)
    copies.open(RUN, workplace, new=True)
    no_tree: Any = None
    one = WorkplaceOfAgent(workplace, new=False, **how)
    around = await PlaceOfAgent(copies, RUN, no_tree, workplace=one).open()
    assert around.works_in is not None
    return workplace


@pytest.mark.parametrize(
    ("own", "broken_off"), [(True, True), (True, False), (False, True)]
)
async def test_the_sandbox_goes_when_the_last_turn_was_broken_off(
    own: bool, broken_off: bool, trial_repository: Path, tmp_path: Path
) -> None:
    containers = Noting()
    workplace = await _begin(
        trial_repository,
        tmp_path / "copies",
        containers,
        own=own,
        broken_off=broken_off,
    )
    ends = [container_of(workplace.owner)] if own and broken_off else []
    assert containers.removed == ends


async def test_an_agent_goes_on_when_the_sandbox_cannot_be_removed(
    trial_repository: Path, tmp_path: Path
) -> None:
    containers = Noting(away=True)
    folder = tmp_path / "copies"
    await _begin(trial_repository, folder, containers, own=True, broken_off=True)
    assert len(containers.removed) == 1


async def test_a_command_of_a_lost_worker_does_not_come_to_its_end(
    trial_repository: Path, tmp_path: Path, sandbox_image: str
) -> None:
    folder = tmp_path / "copies"
    folder.mkdir()
    containers = Containers(sandbox_image)
    copies = copies_of(trial_repository, folder, containers)
    workplace = given(Workplace, owner=uuid4(), origin=None)
    copy = copies.open(RUN, workplace, new=True).working_copy
    try:
        # Nobody is left to end it, as after the loss of a worker.
        await copies.command(
            workplace,
            "setsid sh -c 'while echo >> beats; do sleep 0.1; done' >/dev/null 2>&1 &",
            network=False,
            within=30,
        )
        async with asyncio.timeout(10):
            while not (copy / "beats").exists():
                await asyncio.sleep(0.05)
        no_tree: Any = None
        one = WorkplaceOfAgent(workplace, own=True, new=False, broken_off=True)
        await PlaceOfAgent(copies, RUN, no_tree, workplace=one).open()
        beats = (copy / "beats").stat().st_size
        await asyncio.sleep(1)
        assert (copy / "beats").stat().st_size == beats
        # The next command starts the sandbox anew.
        ended = await copies.command(workplace, "ls", network=False, within=30)
        assert ended.code == 0
    finally:
        copies.end_commands(workplace)
