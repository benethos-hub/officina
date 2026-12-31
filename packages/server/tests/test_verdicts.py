"""A person decides on the commands of which the judge was unsure."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.tree import Accepted, AskVerdict, NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_server.domain.runs.reading import AgentState
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import UnknownReceiverError
from benethos_officina_server.domain.tree.verdicts import NoSuchCommandError, Verdicts

# The check of an engineer asks a person.
an_engineer = pytest.mark.parametrize("family", ["engineer"], indirect=True)


def _asks(family: Any, call_id: str = "a", command: str = "make", **other: Any) -> Any:
    fields = {
        "agent_id": family.root,
        "turn": 1,
        "step": 2,
        "call_id": call_id,
        "command": command,
        "reason": "Who knows?",
    }
    return AskVerdict(**fields | other)


async def _waiting(family: Any) -> list[tuple[str, str]]:
    (agent, *_) = await family.agents()
    return [(one.call_id, one.command) for one in agent.commands]


@an_engineer
@pytest.mark.parametrize(
    ("allowed", "outcome"), [(True, "allowed"), (False, "refused")]
)
async def test_an_agent_goes_on_with_the_verdict(
    allowed: bool, outcome: str, family: Any, verdicts: Verdicts
) -> None:
    for _ in range(2):  # The same question again changes nothing.
        assert await verdicts.ask(_asks(family)) == Accepted()
    await family.wait("a")
    assert await _waiting(family) == [("a", "make")]
    assert await family.new_tasks() == set()
    await verdicts.decide(family.root, 2, "a", allowed=allowed)
    assert await _waiting(family) == []
    assert await family.new_tasks() == {family.root}
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    assert briefing.results is not None
    assert briefing.results.step == 2
    assert [one.outcome for one in briefing.results.results] == [outcome]
    # The agent does not wait any more, so a second verdict comes too late.
    with pytest.raises(NoSuchCommandError):
        await verdicts.decide(family.root, 2, "a", allowed=not allowed)


@an_engineer
async def test_an_agent_waits_for_every_verdict_and_answer(
    family: Any, verdicts: Verdicts
) -> None:
    await verdicts.ask(_asks(family, "a", "make one"))
    await verdicts.ask(_asks(family, "b", "make two"))
    await family.spawn("child", "reader")
    await family.wait("a", "b", "child")
    assert await _waiting(family) == [("a", "make one"), ("b", "make two")]
    await verdicts.decide(family.root, 2, "b", allowed=True)
    assert await _waiting(family) == [("a", "make one")]
    await verdicts.decide(family.root, 2, "a", allowed=False)
    (child,) = await family.children()
    assert await family.new_tasks() == {child}
    await family.begin(child)
    await family.finish(child)
    assert await family.new_tasks() == {family.root}


@an_engineer
async def test_a_verdict_counts_for_one_command_only(
    family: Any, verdicts: Verdicts
) -> None:
    await verdicts.ask(_asks(family, command="make"))
    other = await verdicts.ask(_asks(family, command="make harm"))
    assert isinstance(other, NotAllowed)
    await family.wait("a")
    # The same id in another answer of the model is another call.
    for step, call_id in ((3, "a"), (2, "b")):
        with pytest.raises(NoSuchCommandError):
            await verdicts.decide(family.root, step, call_id, allowed=True)
    assert await _waiting(family) == [("a", "make")]


@an_engineer
async def test_a_command_waits_only_while_its_agent_does(
    family: Any, runs: Runs, verdicts: Verdicts
) -> None:
    await verdicts.ask(_asks(family))
    # Its turn goes on. When its worker is lost, the judge is asked again.
    assert await _waiting(family) == []
    with pytest.raises(NoSuchCommandError):
        await verdicts.decide(family.root, 2, "a", allowed=True)
    await family.wait("a")
    await runs.stop(family.run_id)
    assert await _waiting(family) == []
    with pytest.raises(NoSuchCommandError):
        await verdicts.decide(family.root, 2, "a", allowed=True)
    assert await family.state() == AgentState.STOPPED
    assert isinstance(await verdicts.ask(_asks(family, "b")), TurnOver)


@an_engineer
async def test_a_decided_command_takes_no_second_verdict(
    family: Any, verdicts: Verdicts
) -> None:
    await verdicts.ask(_asks(family, "a", "make one"))
    await verdicts.ask(_asks(family, "b", "make two"))
    await family.wait("a", "b")
    await verdicts.decide(family.root, 2, "a", allowed=False)
    # The agent still waits, for the other command.
    with pytest.raises(NoSuchCommandError):
        await verdicts.decide(family.root, 2, "a", allowed=True)
    assert await _waiting(family) == [("b", "make two")]


@an_engineer
async def test_a_question_takes_no_verdict(family: Any, verdicts: Verdicts) -> None:
    await family.ask(family.root)
    await family.wait("ask")
    with pytest.raises(NoSuchCommandError):
        await verdicts.decide(family.root, 2, "ask", allowed=True)


@an_engineer
async def test_a_question_and_a_command_wait_side_by_side(
    family: Any, verdicts: Verdicts, api: AsyncClient
) -> None:
    await verdicts.ask(_asks(family))
    await family.ask(family.root)
    await family.wait("a", "ask")
    url = f"/api/agents/{family.root}/answer"
    assert (await api.post(url, json={"answer": "So."})).status_code == 204
    assert await _waiting(family) == [("a", "make")]
    # The console of the project was told that the agent waits.
    assert family.root not in await family.new_tasks()
    await verdicts.decide(family.root, 2, "a", allowed=True)
    assert await family.new_tasks() == {family.root}


async def test_an_agent_whose_check_asks_nobody_gets_no_verdict(
    family: Any, verdicts: Verdicts
) -> None:
    assert isinstance(await verdicts.ask(_asks(family)), NotAllowed)


async def test_an_unknown_agent_has_no_command(verdicts: Verdicts) -> None:
    with pytest.raises(UnknownReceiverError):
        await verdicts.decide(uuid4(), 2, "a", allowed=True)


@an_engineer
async def test_a_person_decides_through_the_api(
    family: Any, verdicts: Verdicts, api: AsyncClient
) -> None:
    await verdicts.ask(_asks(family))
    await family.wait("a")

    def url(agent_id: UUID) -> str:
        return f"/api/agents/{agent_id}/verdict"

    (agent,) = (await api.get(f"/api/runs/{family.run_id}/agents")).json()
    assert agent["commands"] == [
        {"step": 2, "call_id": "a", "command": "make", "reason": "Who knows?"}
    ]
    assert (agent["working_copy"], agent["branch"]) == ("own", None)
    body = {"step": 2, "call_id": "a", "verdict": "allow"}
    assert (await api.post(url(uuid4()), json=body)).status_code == 404
    other = {"Origin": "https://other.example"}
    refused = await api.post(url(family.root), json=body, headers=other)
    assert refused.status_code == 403
    wrong = body | {"verdict": "unsure"}
    assert (await api.post(url(family.root), json=wrong)).status_code == 422
    decided = await api.post(url(family.root), json=body)
    assert (decided.status_code, decided.content) == (204, b"")
    assert (await api.post(url(family.root), json=body)).status_code == 409
    (agent,) = (await api.get(f"/api/runs/{family.run_id}/agents")).json()
    assert (agent["commands"], agent["state"]) == ([], "ready")
