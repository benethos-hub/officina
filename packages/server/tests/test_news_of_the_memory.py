"""A run of the console is told of the memory once, when it begins."""

from __future__ import annotations

from typing import Any

import pytest

from benethos_officina_common.messaging.memory import AskAboutPoint
from benethos_officina_common.messaging.tree import Answer
from benethos_officina_common.messaging.turns import AddStep, Briefing, Step
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.memory.by_person import MemoryByPerson, Verdict
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


async def _ask_about(coordinator: Any, *points: int) -> None:
    for one in points:
        asked = AskAboutPoint(
            point=one, text="Is that so?", against=None, against_instructions=False
        )
        await coordinator.told(asked)


async def _go_through_a_step(turns: Turns, coordinator: Any) -> None:
    turn = coordinator.family.turn_of(coordinator.root)
    step = given(Step, number=1, message=b"[]")
    add = given(AddStep, agent_id=coordinator.root, turn=turn, step=step, takes=())
    await turns.add_step(add)


async def test_what_comes_up_while_a_run_waits_goes_to_the_next_one(
    project: Any, turns: Turns, messages: Messages, by_person: MemoryByPerson
) -> None:
    (gates,) = await project.leave(await project.thread(), "Two gates.")
    coordinator, _ = await project.coordinate()
    await _go_through_a_step(turns, coordinator)
    await _ask_about(coordinator, gates)
    await coordinator.family.ask(coordinator.root)
    await coordinator.family.wait("ask")
    # The person decides, and a thread comes to rest.
    left = Verdict(answer="leave", reason="There are three.")
    await by_person.decide(gates, left)
    await project.leave(await project.thread("Cars"), "Nine cars.")
    await messages.send_as_person(Answer(to=coordinator.root, text="Go on."))
    goes_on = await coordinator.family.begin(coordinator.root)
    assert isinstance(goes_on, Briefing)
    assert goes_on.console is not None
    assert goes_on.console.points is None
    await coordinator.family.finish(coordinator.root)

    _, told = await project.coordinate()
    assert "Two gates." in told
    assert "There are three." in told
    assert "Nine cars." in told


async def test_what_a_person_decided_and_does_not_fit_comes_with_the_next_run(
    project: Any, by_person: MemoryByPerson
) -> None:
    thread_id = await project.thread()
    numbers = await project.leave(thread_id, *(f"Gate {one}." for one in range(3)))
    numbers += await project.leave(thread_id, *(f"Gate {one}." for one in range(3, 6)))
    first, _ = await project.coordinate()
    await _ask_about(first, *numbers)
    await first.family.finish(first.root)
    for one in numbers:
        await by_person.decide(one, Verdict(answer="leave", reason="a" * 400))
    second, told = await project.coordinate()
    shown = [one for one in range(6) if f"Gate {one}." in told]
    assert 3 <= len(shown) < 6
    assert told.endswith(
        f"{6 - len(shown)} more are left out here. They come with your next run."
    )
    await second.family.finish(second.root)
    _, told = await project.coordinate()
    assert [one for one in range(6) if f"Gate {one}." in told] == list(
        range(len(shown), 6)
    )


@pytest.mark.parametrize("stopped", [True, False])
async def test_a_run_that_ended_before_its_first_step_was_told_of_nothing(
    project: Any, runs: Runs, turns: Turns, stopped: bool
) -> None:
    async def end(coordinator: Any) -> None:
        if stopped:
            await runs.stop(coordinator.family.run_id)
        else:
            await coordinator.family.fail(coordinator.root)

    await project.leave(await project.thread(), "Two gates.")
    first, _ = await project.coordinate()
    await end(first)
    second, told = await project.coordinate()
    assert "Two gates." in told
    # This one read it.
    await _go_through_a_step(turns, second)
    await end(second)
    _, told = await project.coordinate()
    assert "Two gates." not in told


async def test_of_a_blocked_point_the_coordinator_gets_the_number_alone(
    project: Any, by_person: MemoryByPerson
) -> None:
    (gates,) = await project.leave(await project.thread(), "The key of Ann.")
    first, _ = await project.coordinate()
    await _ask_about(first, gates)
    await first.family.finish(first.root)
    await by_person.block(gates, "Ann is a person.")
    _, told = await project.coordinate()
    assert f"- {gates} stays out of the memory." in told
    assert "Ann" not in told


@pytest.mark.parametrize("reads", ["parent", "own", "none"])
async def test_a_coordinator_that_does_not_read_the_project_is_told_of_no_point(
    project: Any, catalog: Catalog, reads: str
) -> None:
    kind, whole = catalog.type("coordinator"), catalog.type
    assert kind is not None
    tools = () if reads == "none" else kind.tools
    other = kind.model_copy(update={"memory": reads, "tools": tools})
    with pytest.MonkeyPatch.context() as patch:
        patch.setattr(
            catalog, "type", lambda name: other if name == kind.name else whole(name)
        )
        await project.leave(await project.thread(), "Two gates.")
        narrow, told = await project.coordinate()
        assert told == ""
        await narrow.family.finish(narrow.root)
    _, told = await project.coordinate()
    assert "Two gates." in told
