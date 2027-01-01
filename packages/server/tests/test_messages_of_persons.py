"""A person writes to an agent, and the agent gets the message once."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.events import MessageNotTaken
from benethos_officina_common.messaging.turns import (
    AddStep,
    BeginTurn,
    Briefing,
    PersonMessage,
    Step,
    StepStored,
    Task,
)
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import Agent, StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import (
    MessageRefusedError,
    Messages,
    UnknownReceiverError,
)
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given

Start = Callable[..., Awaitable[Task]]


def _texts(messages: tuple[PersonMessage, ...]) -> list[str]:
    return [one.text for one in messages]


@pytest.fixture
def add(turns: Turns) -> Callable[..., Awaitable[tuple[PersonMessage, ...]]]:
    """Store a step and return the messages that come back."""

    async def add(
        agent_id: UUID, number: int, *takes: PersonMessage, turn: int = 1
    ) -> tuple[PersonMessage, ...]:
        answer = await turns.add_step(
            given(
                AddStep,
                agent_id=agent_id,
                turn=turn,
                step=given(Step, number=number, message=b"text"),
                takes=tuple(one.id for one in takes),
            )
        )
        assert isinstance(answer, StepStored)
        return answer.messages

    return add


Add = Callable[..., Awaitable[tuple[PersonMessage, ...]]]


async def _returned(stored_runs: StoredRuns, run_id: UUID) -> list[tuple[UUID, str]]:
    events = [one.event for one in await stored_runs.events(run_id, 0, 100)]
    return [
        (one.agent_id, one.data.text.text)
        for one in events
        if isinstance(one, MessageNotTaken)
    ]


async def test_a_message_comes_with_the_answer_to_a_step_until_one_holds_it(
    family: Any, messages: Messages, add: Add
) -> None:
    assert await add(family.root, 1) == ()
    await messages.write(family.root, "first")
    await messages.write(family.root, "second")
    waiting = await add(family.root, 2)
    assert _texts(waiting) == ["first", "second"]
    # The step was sent twice, since its answer was lost.
    assert await add(family.root, 2) == waiting
    await messages.write(family.root, "third")
    (third,) = await add(family.root, 3, *waiting)
    assert third.text == "third"
    # A step names what does not wait any more. That changes nothing.
    assert await add(family.root, 4, third, waiting[0]) == ()


async def test_a_lost_worker_loses_no_message(
    start: Start, turns: Turns, messages: Messages, add: Add
) -> None:
    task = await start()
    # The first turn has not begun yet.
    await messages.write(task.agent_id, "first")

    async def begin() -> Briefing:
        briefing = await turns.begin(BeginTurn(id=uuid4(), task=task))
        assert isinstance(briefing, Briefing)
        return briefing

    (first,) = (await begin()).messages
    assert first.text == "first"
    # The worker is lost before a step holds the message, and the next one after.
    assert (await begin()).messages == (first,)
    assert await add(task.agent_id, 1, first, turn=2) == ()
    assert (await begin()).messages == ()


async def test_the_step_of_an_old_turn_takes_no_message(
    start: Start, turns: Turns, messages: Messages
) -> None:
    task = await start()
    await messages.write(task.agent_id, "first")
    for _ in range(2):
        briefing = await turns.begin(BeginTurn(id=uuid4(), task=task))
    assert isinstance(briefing, Briefing)
    late = given(
        AddStep,
        agent_id=task.agent_id,
        turn=1,
        step=given(Step, number=1, message=b"text"),
        takes=(briefing.messages[0].id,),
    )
    assert await turns.add_step(late) == TurnOver()
    briefing = await turns.begin(BeginTurn(id=uuid4(), task=task))
    assert isinstance(briefing, Briefing)
    assert _texts(briefing.messages) == ["first"]


async def test_a_message_to_an_agent_that_waits_goes_in_with_the_results(
    family: Any, messages: Messages
) -> None:
    await family.spawn("one")
    await family.wait("one")
    await family.new_tasks()
    await messages.write(family.root, "first")
    # The agent goes on when the result is there, not before.
    assert await family.new_tasks() == set()
    (child,) = await family.children()
    await family.begin(child)
    await family.finish(child)
    briefing = await family.begin(family.root)
    assert briefing.results is not None
    assert _texts(briefing.messages) == ["first"]


async def test_long_messages_come_one_after_another(
    family: Any, messages: Messages, add: Add
) -> None:
    for letter in "abc":
        await messages.write(family.root, letter * 4_000)
    await messages.write(family.root, "d" * 8_000)
    got = await add(family.root, 1)
    assert [one.text[0] for one in got] == ["a", "b"]
    got = await add(family.root, 2, *got)
    assert [one.text[0] for one in got] == ["c"]
    got = await add(family.root, 3, *got)
    assert [one.text[0] for one in got] == ["d"]


@pytest.mark.parametrize("end", ["finish", "fail", "stop"])
async def test_a_message_that_comes_too_late_is_returned(
    end: str,
    family: Any,
    runs: Runs,
    messages: Messages,
    add: Add,
    stored_runs: StoredRuns,
) -> None:
    await family.spawn("one")
    (child,) = await family.children()
    await messages.write(family.root, "first")
    await add(family.root, 1, *await add(family.root, 1))
    (first,) = await add(family.root, 1)
    await add(family.root, 2, first)
    await messages.write(family.root, "second")
    await messages.write(family.root, "third")
    # The child was never begun. It is stopped with the agent above it.
    await messages.write(child, "to the child")
    if end == "stop":
        await runs.stop(family.run_id)
    else:
        await getattr(family, end)(family.root)
    returned = await _returned(stored_runs, family.run_id)
    of_root = [text for agent_id, text in returned if agent_id == family.root]
    assert of_root == ["second", "third"]
    assert (child, "to the child") in returned
    assert len(returned) == 3
    with pytest.raises(MessageRefusedError):
        await messages.write(family.root, "fourth")
    # To stop it again says nothing twice.
    await runs.stop(family.run_id)
    assert await _returned(stored_runs, family.run_id) == returned


async def test_an_agent_carries_the_messages_that_wait_for_it(
    api: AsyncClient, family: Any, messages: Messages, add: Add, live: Live
) -> None:
    async def waiting() -> dict[str, list[str]]:
        agents = (await api.get(f"/api/runs/{family.run_id}/agents")).json()
        return {one["id"]: [m["text"] for m in one["messages"]] for one in agents}

    root = str(family.root)
    await family.spawn("one")
    (child,) = await family.children()
    news = live.follow(family.run_id, 0)
    async with asyncio.timeout(10):
        while not (isinstance(one := await anext(news), Agent) and one.id == child):
            pass
        await messages.write(family.root, "first")
        # Whoever follows the run is told.
        changed = await anext(news)
    assert isinstance(changed, Agent)
    assert [one.message.text for one in changed.messages] == ["first"]
    await messages.write(family.root, "second")
    await messages.write(child, "to the child")
    assert await waiting() == {root: ["first", "second"], str(child): ["to the child"]}
    first, _ = await add(family.root, 1)
    await add(family.root, 2, first)
    assert (await waiting())[root] == ["second"]
    await family.finish(family.root)
    assert await waiting() == {root: [], str(child): []}
    await news.aclose()


async def test_a_message_is_sent_through_the_api(
    api: AsyncClient, family: Any, messages: Messages, add: Add
) -> None:
    url = f"/api/agents/{family.root}/messages"
    body = {"text": "Look at b.txt."}
    sent = await api.post(url, json=body)
    assert (sent.status_code, sent.content) == (204, b"")
    assert _texts(await add(family.root, 1)) == ["Look at b.txt."]
    for wrong in ({"text": " "}, {"text": "a" * 8_001}, {}, body | {"more": 1}):
        assert (await api.post(url, json=wrong)).status_code == 422
    other = {"Origin": "https://other.example"}
    assert (await api.post(url, json=body, headers=other)).status_code == 403
    await family.finish(family.root)
    refused = await api.post(url, json=body)
    assert refused.status_code == 409
    assert refused.json()["detail"] == "The agent is at its end and takes no message."
    unknown = await api.post(f"/api/agents/{uuid4()}/messages", json=body)
    assert unknown.status_code == 404
    with pytest.raises(UnknownReceiverError):
        await messages.write(uuid4(), "first")
