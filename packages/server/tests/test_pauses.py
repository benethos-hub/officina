"""An agent pauses while the provider of its model is away, and goes on after that."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from dataclasses import replace
from datetime import UTC, datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.event_data import AgentFailedData
from benethos_officina_common.messaging.events import AgentFailed, AgentPaused
from benethos_officina_common.messaging.pauses import AgentPausedData, PauseReason
from benethos_officina_common.messaging.turns import (
    AddStep,
    Briefing,
    CloseCopy,
    NothingToDo,
    Step,
    StepStored,
    Task,
)
from benethos_officina_common.states import AgentState, RunState
from benethos_officina_common.texts import cut_text
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.leaving import ChatsLeftBehind
from benethos_officina_server.domain.projects.projects import (
    ProjectAtWorkError,
    Projects,
)
from benethos_officina_server.domain.projects.results import ThreadAtWorkError
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.pausing import or_failure, paused
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import (
    Messages,
    UnknownReceiverError,
)
from benethos_officina_server.domain.tree.pauses import NotPausedError, Pauses
from benethos_officina_server.domain.tree.wishes import Wishes
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.shared.runs import Agent
from given_messages import given

PAUSED, READY = AgentState.PAUSED, AgentState.READY
MINUTE, HOUR = timedelta(minutes=1), timedelta(hours=1)
Work = Callable[[UUID], Awaitable[Any]]


async def _agent(family: Any, agent_id: UUID | None = None) -> Agent:
    wanted = agent_id or family.root
    found: Agent = next(one for one in await family.agents() if one.id == wanted)
    return found


async def _let_pass(database: Database, agent_id: UUID, time: timedelta) -> None:
    """Move what is known of a pause into the past, as if so much time had passed."""
    async with database.transaction() as data:
        agent = await data.agents.lock(agent_id)
        assert agent is not None
        assert agent.paused_since is not None
        on = agent.goes_on_at and agent.goes_on_at - time
        since = agent.paused_since - time
        await data.agents.change(replace(agent, paused_since=since, goes_on_at=on))


async def test_an_agent_without_its_provider_pauses_and_goes_on_by_itself(
    family: Any,
    database: Database,
    live: Live,
    tasks: Tasks,
    stored_runs: StoredRuns,
) -> None:
    before = datetime.now(UTC)
    await family.pause()
    agent = await _agent(family)
    assert agent.state == PAUSED
    assert agent.paused_since is not None
    assert before <= agent.paused_since <= datetime.now(UTC)
    assert agent.goes_on_at is not None
    assert 10 * MINUTE <= agent.goes_on_at - agent.paused_since <= 11 * MINUTE
    assert (await stored_runs.run(family.run_id)).state == RunState.RUNNING
    # No person is waited for, and the old task gives no turn.
    assert await stored_runs.waiting() == []
    assert await family.begin(family.root) == NothingToDo()

    # The server that lets it go on can be another one than before.
    pauses = Pauses(database, live, tasks)
    await _let_pass(database, family.root, 9 * MINUTE)
    await pauses.end_due()
    assert await family.new_tasks() == set()
    await _let_pass(database, family.root, 2 * MINUTE)
    await pauses.end_due()
    await pauses.end_due()
    assert (await _agent(family)).state == READY
    assert await family.new_tasks() == {family.root}

    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    assert (briefing.turn, briefing.went_on) == (2, "pause_over")
    # The worker is held for a minute and not for its own ten.
    assert briefing.repeat_within == 60
    assert (await _agent(family)).goes_on_at is None


async def test_an_answer_of_the_model_ends_the_time_without_a_provider(
    family: Any, pauses: Pauses
) -> None:
    await family.pause()
    first = (await _agent(family)).paused_since
    await pauses.go_on(family.root)
    await family.begin(family.root)
    await family.pause()
    assert (await _agent(family)).paused_since == first
    await pauses.go_on(family.root)
    await family.begin(family.root)
    await family.answered()
    assert (await _agent(family)).paused_since is None
    await family.ask(family.root)
    await family.wait("ask")
    assert (await _agent(family)).state == AgentState.WAITING


@pytest.mark.parametrize(
    ("away", "pause"),
    [(0, 10), (2, 10), (11, 20), (34, 40), (77, 60), (900, 60)],
)
async def test_the_pauses_become_longer(family: Any, away: int, pause: int) -> None:
    now = datetime.now(UTC)
    agent = replace(
        await _agent(family),
        pause_reason="provider_away",
        paused_since=now - away * MINUTE,
    )
    goes_on = paused(agent, "provider_away", now).goes_on_at
    assert goes_on is not None
    assert pause * MINUTE <= goes_on - now <= (pause + 1) * MINUTE


async def test_a_pause_that_a_person_and_the_server_end_at_once_ends_once(
    family: Any, pauses: Pauses, database: Database
) -> None:
    await family.pause()
    await _let_pass(database, family.root, HOUR)
    ended = await asyncio.gather(
        pauses.go_on(family.root),
        pauses.end_due(),
        pauses.go_on(family.root),
        return_exceptions=True,
    )
    assert sum(isinstance(one, NotPausedError) for one in ended) in {1, 2}
    async with database.transaction() as data:
        stored = await data.tasks.unpublished(10)
    assert [one.agent_id for one in stored] == [family.root]


async def test_only_an_agent_that_is_paused_goes_on(
    family: Any, pauses: Pauses
) -> None:
    with pytest.raises(NotPausedError):
        await pauses.go_on(family.root)
    with pytest.raises(UnknownReceiverError):
        await pauses.go_on(uuid4())
    await family.finish(family.root)
    with pytest.raises(NotPausedError):
        await pauses.go_on(family.root)
    # The console of the project hears of the end, and nobody else goes on.
    assert family.root not in await family.new_tasks()


async def test_a_provider_that_is_away_for_too_long_ends_the_agent(
    family: Any, pauses: Pauses, database: Database, stored_runs: StoredRuns
) -> None:
    await family.spawn("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.wait("a")
    await family.pause(child)
    await _let_pass(database, child, 23 * HOUR)
    await pauses.go_on(child)
    await family.begin(child)
    await family.pause(child)
    # The agent above still waits, and the next hour has begun.
    assert await family.new_tasks() == set()
    assert (await _agent(family, child)).state == PAUSED
    await _let_pass(database, child, HOUR)
    await pauses.go_on(child)
    await family.begin(child)
    await family.pause(child)
    agent = await _agent(family, child)
    assert (agent.state, agent.paused_since) == (AgentState.FAILED, None)
    assert await family.new_tasks() == {family.root}
    briefing = await family.begin(family.root)
    (result,) = briefing.results.results
    assert (result.outcome, result.text) == ("failed", "ModelServerError: away")
    kinds = [one.event.kind for one in await stored_runs.events(family.run_id, 0, 99)]
    assert kinds.count("agent_failed") == 1


async def test_a_pause_that_lasts_no_time_is_a_failure(family: Any) -> None:
    now = datetime.now(UTC)
    last = {"error": "ModelServerError", "message": cut_text("away")}
    event = AgentPaused(
        id=uuid4(),
        run_id=family.run_id,
        agent_id=family.root,
        turn=1,
        seq=1,
        time=now,
        data=AgentPausedData(reason="provider_away", **last),
    )
    agent = await _agent(family)
    failed = or_failure(agent, event, timedelta(0), now)
    assert isinstance(failed, AgentFailed)
    assert (failed.id, failed.seq) == (event.id, 1)
    assert failed.data == AgentFailedData(**last)
    assert or_failure(agent, event, HOUR, now) is event


@pytest.mark.parametrize("reason", ["money", "key", "model"])
async def test_a_pause_for_a_person_has_no_end_of_its_own(
    reason: PauseReason, family: Any, pauses: Pauses, database: Database
) -> None:
    await family.pause(reason=reason)
    agent = await _agent(family)
    assert (agent.state, agent.pause_reason) == (PAUSED, reason)
    assert agent.goes_on_at is None
    await _let_pass(database, family.root, 1_000 * HOUR)
    await pauses.end_due()
    assert await family.new_tasks() == set()
    # A person lets it go on, and the trouble is still there. So it waits again.
    await pauses.go_on(family.root)
    since = (await _agent(family)).paused_since
    briefing = await family.begin(family.root)
    assert (briefing.went_on, briefing.repeat_within) == ("pause_over", None)
    await family.pause(reason=reason)
    agent = await _agent(family)
    assert (agent.state, agent.paused_since) == (PAUSED, since)
    await pauses.go_on(family.root)
    await family.begin(family.root)
    await family.answered()
    agent = await _agent(family)
    assert (agent.pause_reason, agent.paused_since) == (None, None)


async def test_the_time_of_a_pause_counts_for_one_reason_alone(
    family: Any, pauses: Pauses, database: Database
) -> None:
    await family.pause(reason="money")
    await _let_pass(database, family.root, 72 * HOUR)
    await pauses.go_on(family.root)
    await family.begin(family.root)
    before = datetime.now(UTC)
    await family.pause()
    agent = await _agent(family)
    assert (agent.state, agent.pause_reason) == (PAUSED, "provider_away")
    assert agent.paused_since is not None
    assert agent.goes_on_at is not None
    assert agent.paused_since >= before
    assert agent.goes_on_at - agent.paused_since <= 11 * MINUTE


async def test_an_agent_without_money_pauses_when_no_time_is_allowed(
    family: Any,
) -> None:
    last = {"error": "ModelQuotaExceededError", "message": cut_text("spent")}
    event = AgentPaused(
        id=uuid4(),
        run_id=family.run_id,
        agent_id=family.root,
        turn=1,
        seq=1,
        time=datetime.now(UTC),
        data=AgentPausedData(reason="money", **last),
    )
    agent = await _agent(family)
    assert or_failure(agent, event, timedelta(0), datetime.now(UTC)) is event


@pytest.mark.parametrize("family", ["engineer"], indirect=True)
async def test_a_stop_ends_a_pause_and_leaves_no_workplace(
    family: Any,
    pauses: Pauses,
    runs: Runs,
    database: Database,
    to_close: list[CloseCopy],
    published: list[Task],
    told_stopped: list[UUID],
) -> None:
    await family.pause()
    # The workplace stays for the time after the pause.
    await family.new_tasks()
    assert to_close == []
    await runs.stop(family.run_id)
    agent = await _agent(family)
    assert (agent.state, agent.goes_on_at) == (AgentState.STOPPED, None)
    assert agent.paused_since is None
    await pauses.end_due()
    with pytest.raises(NotPausedError):
        await pauses.go_on(family.root)
    await family.new_tasks()
    assert [one.workplace.owner for one in to_close] == [family.root]
    assert [one.agent_id for one in published].count(family.root) == 1
    # No worker has it during a pause.
    assert told_stopped == []


async def test_an_agent_below_a_failed_one_is_stopped_in_its_pause(family: Any) -> None:
    await family.spawn("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.pause(child)
    await family.fail(family.root)
    assert await family.state(child) == AgentState.STOPPED


async def test_a_paused_agent_counts_among_those_of_its_run(family: Any) -> None:
    for call in ("a", "b", "c", "d"):
        await family.spawn(call)
    for child in await family.children():
        await family.begin(child)
        await family.pause(child)
    refused = await family.spawn("e")
    assert "5" in refused.reason


async def test_a_message_to_a_paused_agent_waits_for_it(
    family: Any, pauses: Pauses, messages: Messages
) -> None:
    await family.pause()
    await messages.write(family.root, "Use euros.")
    assert await family.new_tasks() == set()
    await pauses.go_on(family.root)
    briefing = await family.begin(family.root)
    assert [one.text for one in briefing.messages] == ["Use euros."]


async def test_a_wish_to_compact_wakes_no_paused_agent_and_waits_for_it(
    family: Any, pauses: Pauses, turns: Turns, wishes: Wishes
) -> None:
    for number in (1, 2):
        step = given(Step, number=number, message=b"[]")
        add = given(AddStep, agent_id=family.root, turn=1, step=step, takes=())
        assert isinstance(await turns.add_step(add), StepStored)
    await family.pause()
    await wishes.ask(family.root, "The prices.")
    assert await family.new_tasks() == set()
    assert (await _agent(family)).state == PAUSED
    await pauses.go_on(family.root)
    briefing = await family.begin(family.root)
    assert briefing.wish.keep == "The prices."


async def test_a_project_and_its_thread_count_as_at_work_during_a_pause(
    projects: Projects, threads: Threads, work: Work
) -> None:
    project = await projects.enter("parking", makes_repository=True)
    thread = await threads.open(project.id, "Count", None)
    family = await work(await threads.enter(thread.id, "a"))
    await family.pause()
    with pytest.raises(ThreadAtWorkError):
        await threads.close(thread.id, take_result=True)
    with pytest.raises(ProjectAtWorkError):
        await projects.archive(project.id)
    # What waits in the line gets no turn before.
    await threads.enter(thread.id, "b")
    states = [one.state for one in await threads.runs(thread.id)]
    assert sorted(states) == [RunState.RUNNING, RunState.WAITING]


async def test_an_agent_in_the_chat_of_a_user_who_goes_does_not_go_on(
    chats: Chats,
    work: Work,
    signed_in: Any,
    database: Database,
    live: Live,
    tasks: Tasks,
    pauses: Pauses,
) -> None:
    chat = await chats.begin("One")
    family = await work((await chats.runs(chat.id))[0].id)
    await family.pause()
    await _let_pass(database, family.root, HOUR)
    left_behind = ChatsLeftBehind(live, tasks, family._tree._catalog)
    async with database.transaction() as data:
        await left_behind.stop(data, signed_in.user_id, signed_in.user_id)
    assert await family.state() == AgentState.STOPPED
    await pauses.end_due()
    assert await family.new_tasks() == set()


async def test_the_api_tells_of_a_pause_and_ends_it(
    api: AsyncClient, family: Any, signed_in: Any
) -> None:
    async def agent() -> Any:
        return (await api.get(f"/api/runs/{family.run_id}/agents")).json()[0]

    path = f"/api/agents/{family.root}/go-on"
    assert (await api.post(path)).status_code == 409
    assert (await api.post(f"/api/agents/{uuid4()}/go-on")).status_code == 404
    await family.pause()
    held = await agent()
    assert (held["state"], held["went_on_by_user"]) == ("paused", None)
    assert held["pause_reason"] == "provider_away"
    assert held["paused_since"] < held["goes_on_at"]
    assert (await api.post(path)).status_code == 204
    held = await agent()
    assert (held["state"], held["goes_on_at"]) == ("ready", None)
    assert held["went_on_by_user"]["id"] == str(signed_in.user_id)
    events = (await api.get(f"/api/runs/{family.run_id}/events")).json()
    data = events[-1]["data"]
    assert events[-1]["kind"] == "agent_paused"
    assert (data["error"], data["message"]["text"]) == ("ModelServerError", "away")
