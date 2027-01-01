"""A history begins with its newest mark, and a wish of a person comes along."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.beginnings import (
    AnsweredQuestion,
    BeginAnew,
    NewBeginning,
)
from benethos_officina_common.messaging.events import (
    CompactionFailed,
    CompactionFailedData,
    CompactionNotDone,
)
from benethos_officina_common.messaging.turns import (
    AddStep,
    BeginTurn,
    Briefing,
    CompactionWish,
    PersonMessage,
    Step,
    StepSort,
    StepStored,
    Task,
)
from benethos_officina_common.texts import MAX_NAMES, cut_text
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.runs.states import agent_after
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.turns import beginning as module
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.shared.records import Agent, StoredCall
from given_messages import given

Start = Callable[..., Awaitable[Task]]


async def _begin(turns: Turns, task: Task) -> Briefing:
    briefing = await turns.begin(BeginTurn(id=uuid4(), task=task))
    assert isinstance(briefing, Briefing)
    return briefing


async def _add(
    turns: Turns, agent_id: UUID, number: int, sort: StepSort = "message", **more: Any
) -> StepStored:
    fields = {"turn": 1, "takes": ()} | more
    step = Step(number=number, sort=sort, message=b"text")
    answer = await turns.add_step(
        given(AddStep, agent_id=agent_id, step=step, **fields)
    )
    assert isinstance(answer, StepStored)
    return answer


async def _wish(database: Database, agent_id: UUID, keep: str) -> CompactionWish:
    wish = CompactionWish(id=uuid4(), keep=keep, time=datetime.now(UTC))
    async with database.transaction() as data:
        agent = await data.agents.lock(agent_id)
        assert agent is not None
        await data.agents.change(replace(agent, wish=wish, wish_begun=False))
    return wish


async def _agent(database: Database, agent_id: UUID) -> Agent:
    async with database.transaction() as data:
        agent = await data.agents.one(agent_id)
    assert agent is not None
    return agent


async def test_a_briefing_names_the_newest_mark(start: Start, turns: Turns) -> None:
    task = await start()
    assert (await _begin(turns, task)).newest_mark == 0
    sorts: list[StepSort] = ["message", "compaction", "mark", "message", "mark"]
    for number, sort in enumerate([*sorts, "compaction"], 1):
        await _add(turns, task.agent_id, number, sort)
    briefing = await _begin(turns, task)
    assert (briefing.newest_mark, briefing.last_step) == (5, 6)


async def test_a_wish_comes_until_a_compaction_begins_with_it(
    start: Start, turns: Turns, database: Database
) -> None:
    task = await start()
    await _begin(turns, task)
    assert (await _add(turns, task.agent_id, 1)).wish is None
    first = await _wish(database, task.agent_id, "The prices.")
    assert (await _add(turns, task.agent_id, 2)).wish == first
    # The step was sent twice, since its answer was lost.
    assert (await _add(turns, task.agent_id, 2)).wish == first
    second = await _wish(database, task.agent_id, "The names.")
    # The worker begins with the first one, and the second one took its place.
    assert (await _add(turns, task.agent_id, 3, meets=first.id)).wish == second
    assert not (await _agent(database, task.agent_id)).wish_begun
    answer = await _add(turns, task.agent_id, 4, "compaction", meets=second.id)
    assert answer.wish is None
    assert (await _agent(database, task.agent_id)).wish_begun
    # The worker is lost before the mark. The next one begins with it again.
    assert (await _begin(turns, task)).wish == second


async def test_a_mark_ends_the_wish_that_it_met(
    start: Start, turns: Turns, database: Database
) -> None:
    task = await start()
    await _begin(turns, task)
    met = await _wish(database, task.agent_id, "The prices.")
    await _add(turns, task.agent_id, 1, "compaction", meets=met.id)
    await _add(turns, task.agent_id, 2, "mark")
    agent = await _agent(database, task.agent_id)
    assert (agent.wish, agent.wish_begun) == (None, False)
    # One that came while the summary was written is still to be met.
    met = await _wish(database, task.agent_id, "The prices.")
    await _add(turns, task.agent_id, 3, "compaction", meets=met.id)
    later = await _wish(database, task.agent_id, "The names.")
    assert (await _add(turns, task.agent_id, 4, "mark")).wish == later


async def test_a_failed_compaction_ends_the_wish_that_it_met(
    start: Start, turns: Turns, database: Database
) -> None:
    task = await start()
    await _begin(turns, task)
    wish = await _wish(database, task.agent_id, "The prices.")
    event = CompactionFailed(
        id=uuid4(),
        run_id=task.run_id,
        agent_id=task.agent_id,
        turn=1,
        seq=1,
        time=datetime.now(UTC),
        data=CompactionFailedData(
            reason=cut_text("No summary."), asked_by="person", next_at=9
        ),
    )
    agent = await _agent(database, task.agent_id)
    # A wish that has not begun came after the compaction did.
    assert agent_after(agent, event).wish == wish
    begun = replace(agent, wish_begun=True)
    after = agent_after(begun, event)
    assert after == replace(agent, wish=None, wish_begun=False)


async def test_an_agent_begins_anew_with_what_stays_word_for_word(
    start: Start,
    turns: Turns,
    messages: Messages,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(module, "day_in_words", lambda _: "Monday, 2026-12-28 (UTC)")
    task = await start()
    asked = BeginAnew(agent_id=task.agent_id, turn=1)
    assert await turns.begin_anew(asked) == TurnOver()
    await _begin(turns, task)
    await messages.write(task.agent_id, "Look at b.txt.")
    (taken,) = (await _add(turns, task.agent_id, 1)).messages
    await _add(turns, task.agent_id, 2, takes=(taken.id,))
    # This one comes with the next request. It is not a part of the history yet.
    await messages.write(task.agent_id, "And at c.txt.")
    await _question(database, task.agent_id, 2, "one", "Which file?", "The first.")
    # Nothing is known of the words of an old one, and the last has no answer yet.
    await _question(database, task.agent_id, 3, "two", None, "Yes.")
    await _question(database, task.agent_id, 4, "three", "Which price?", None)
    assert await turns.begin_anew(asked) == given(
        NewBeginning,
        today="Monday, 2026-12-28 (UTC)",
        from_memory=None,
        console=None,
        messages=(taken,),
        answers=(
            AnsweredQuestion(
                call_id="one", question="Which file?", answer="The first."
            ),
        ),
        left_out=0,
    )
    for wrong in ({"turn": 2}, {"agent_id": uuid4()}):
        other = asked.model_copy(update=wrong)
        assert await turns.begin_anew(other) == TurnOver()


async def _question(
    database: Database,
    agent_id: UUID,
    step: int,
    call_id: str,
    question: str | None,
    answer: str | None,
) -> None:
    async with database.transaction() as data:
        await data.calls.add(
            StoredCall(
                agent_id=agent_id,
                step=step,
                call_id=call_id,
                child_id=None,
                outcome=None if answer is None else "answered",
                result=answer,
                question=question,
            )
        )


async def test_the_newest_words_of_persons_stay_when_not_all_fit(
    start: Start, turns: Turns, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    task = await start()
    await _begin(turns, task)
    wrote = [
        PersonMessage(id=uuid4(), text=f"{number:04}", time=datetime.now(UTC))
        for number in range(MAX_NAMES + 5)
    ]
    async with database.transaction() as data:
        for one in wrote:
            await data.person_messages.add(task.agent_id, one)
        ids = [one.id for one in wrote]
        await data.person_messages.end(task.agent_id, ids, "taken")
    asked = BeginAnew(agent_id=task.agent_id, turn=1)
    beginning = await turns.begin_anew(asked)
    assert isinstance(beginning, NewBeginning)
    assert (beginning.messages, beginning.left_out) == (tuple(wrote[5:]), 5)
    monkeypatch.setattr(module, "_MOST", 11)
    beginning = await turns.begin_anew(asked)
    assert isinstance(beginning, NewBeginning)
    assert beginning.messages == tuple(wrote[-2:])
    assert beginning.left_out == MAX_NAMES + 3


async def test_a_person_asks_an_agent_to_compact_its_history(
    api: AsyncClient, start: Start, turns: Turns
) -> None:
    task = await start()
    path = f"/api/agents/{task.agent_id}/compaction"
    await _begin(turns, task)
    assert (await api.post(path, json={})).status_code == 409
    await _add(turns, task.agent_id, 1)
    # Its first request alone is nothing to compact.
    answer = await api.post(path, json={})
    assert answer.status_code == 409
    assert "did nothing yet" in answer.json()["detail"]
    await _add(turns, task.agent_id, 2)
    assert (await api.post(path, json={"keep": "The prices."})).status_code == 204
    assert (await api.post(path, json={"keep": "The names."})).status_code == 204
    wish = (await _add(turns, task.agent_id, 3)).wish
    assert wish is not None
    assert wish.keep == "The names."
    (agent,) = (await api.get(f"/api/runs/{task.run_id}/agents")).json()
    shown = agent["compaction_wish"]
    assert (shown["keep"], shown["begun"]) == ("The names.", False)
    assert (await api.delete(path)).status_code == 204
    assert (await api.delete(path)).status_code == 409
    assert (await api.post(path, json={})).status_code == 204
    wish = (await _add(turns, task.agent_id, 4)).wish
    assert wish is not None
    await _add(turns, task.agent_id, 5, "compaction", meets=wish.id)
    refused = await api.delete(path)
    assert refused.status_code == 409
    assert "has begun" in refused.json()["detail"]
    await _add(turns, task.agent_id, 6, "mark")
    # Behind a mark one step is enough, since the mark is the first message.
    assert (await api.post(path, json={})).status_code == 409
    await _add(turns, task.agent_id, 7)
    assert (await api.post(path, json={})).status_code == 204


async def test_a_wish_is_refused_when_nobody_can_meet_it(
    api: AsyncClient, start: Start, runs: Runs
) -> None:
    unknown = f"/api/agents/{uuid4()}/compaction"
    assert (await api.post(unknown, json={})).status_code == 404
    assert (await api.delete(unknown)).status_code == 404
    task = await start()
    path = f"/api/agents/{task.agent_id}/compaction"
    for keep in ("", " ", "a" * 1_001):
        assert (await api.post(path, json={"keep": keep})).status_code == 422
    await runs.stop(task.run_id)
    assert "at its end" in (await api.post(path, json={})).json()["detail"]


async def test_the_end_of_an_agent_says_that_a_wish_was_not_met(
    api: AsyncClient,
    start: Start,
    turns: Turns,
    runs: Runs,
    stored_runs: StoredRuns,
) -> None:
    task = await start()
    await _begin(turns, task)
    for number in (1, 2):
        await _add(turns, task.agent_id, number)
    path = f"/api/agents/{task.agent_id}/compaction"
    assert (await api.post(path, json={"keep": "The prices."})).status_code == 204
    # Nothing is said twice.
    for _ in range(2):
        await runs.stop(task.run_id)
    events = [one.event for one in await stored_runs.events(task.run_id, 0, 100)]
    told = [one.data for one in events if isinstance(one, CompactionNotDone)]
    assert [one.keep for one in told] == ["The prices."]
    (agent,) = (await api.get(f"/api/runs/{task.run_id}/agents")).json()
    assert agent["compaction_wish"] is None
