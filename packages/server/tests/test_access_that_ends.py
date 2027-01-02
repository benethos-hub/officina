"""An access to a chat ends while its user acts. What holds at the act counts."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient, Response

from benethos_officina_common.states import AgentState
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.data.storage.waiting_pauses import WaitingPauseTable
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.pauses import Pauses
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.refusals import NO_MORE
from given_chats import OF_A_CHAT, chat_that_waits, nowhere, told

Work = Callable[[UUID], Awaitable[Any]]
Lose = Callable[[Transaction, UUID, Any, Any], Awaitable[object]]
# What takes an access to write.
ACTS = [one for one in OF_A_CHAT if PATHS[one].right == Right.OPERATE]


@pytest.fixture
def chat_members(database: Database, live: Live) -> ChatMembers:
    return ChatMembers(database, live)


@pytest.fixture
async def bo(somebody: Any) -> Any:
    """The owner of the chat."""
    return await somebody("Bo")


@pytest.fixture
async def cy(somebody: Any) -> Any:
    """Who can write in the chat."""
    return await somebody("Cy")


@pytest.fixture
async def chat(
    bo: Any, cy: Any, chat_members: ChatMembers, work: Work, database: Database
) -> dict[str, Any]:
    """The ids of a chat whose agent waits."""
    ids = await chat_that_waits(bo.api, work, database)
    await chat_members.give(UUID(ids["chat_id"]), cy.id, Access.WRITE, by=bo.id)
    return ids


async def _ask(page: AsyncClient, act: str, ids: dict[str, Any]) -> Response:
    method, path = act.split()
    return await page.request(method, path.format(**ids), json=OF_A_CHAT[act])


async def _ended(data: Transaction, chat_id: UUID, bo: Any, cy: Any) -> None:
    await data.chat_members.end(chat_id, cy.id)


async def _lowered(data: Transaction, chat_id: UUID, bo: Any, cy: Any) -> None:
    await data.chat_members.give(chat_id, cy.id, Access.READ)


async def _switched_off(data: Transaction, chat_id: UUID, bo: Any, cy: Any) -> None:
    await data.users.switch(bo.id, active=False)


async def _removed(data: Transaction, chat_id: UUID, bo: Any, cy: Any) -> None:
    await data.users.remove(bo.id)


@pytest.mark.parametrize("lose", [_ended, _lowered, _switched_off, _removed])
async def test_who_loses_an_access_before_the_act_is_refused(
    lose: Lose,
    chat: dict[str, Any],
    bo: Any,
    cy: Any,
    database: Database,
    until_waiting: Any,
) -> None:
    """Each request came through the check in front, and waits for the chat then."""
    chat_id = UUID(chat["chat_id"])
    nothing = [told(await _ask(cy.api, act, nowhere())) for act in ACTS]
    no_more = (403, {"detail": NO_MORE})
    async with asyncio.timeout(20):
        async with database.transaction() as data:
            await data.chats.lock(chat_id)
            asking = [asyncio.create_task(_ask(cy.api, act, chat)) for act in ACTS]
            await until_waiting(len(ACTS))
            await lose(data, chat_id, bo, cy)
        answers = [await one for one in asking]
    for act, answer, unknown in zip(ACTS, answers, nothing, strict=True):
        if lose is _lowered:
            assert (answer.status_code, answer.json()) == no_more, act
        else:
            assert told(answer) == unknown, act
    async with database.transaction() as data:
        (run,) = await data.runs.of_thread(chat_id)
        (agent,) = await data.agents.of_run(run.id)
    assert (run.state.value, agent.state) == ("running", AgentState.WAITING)
    assert agent.wish is None


async def test_a_text_that_came_before_its_chat_went_is_stopped(
    api: AsyncClient,
    chat: dict[str, Any],
    bo: Any,
    cy: Any,
    chats: Chats,
    database: Database,
    until_waiting: Any,
) -> None:
    """Somebody else writes into the chat of a user who is switched off right then."""
    chat_id = UUID(chat["chat_id"])
    async with asyncio.timeout(20):
        async with database.transaction() as data:
            await data.chats.lock(chat_id)
            writing = asyncio.create_task(chats.write(chat_id, "Two", by=cy.id))
            await until_waiting(1)
            off = api.patch(f"/api/users/{bo.id}", json={"switched_off": True})
            switching = asyncio.create_task(off)
            await until_waiting(2)
        entered = await writing
        assert (await switching).status_code == 200
    async with database.transaction() as data:
        runs = await data.runs.of_thread(chat_id)
    assert [one.id for one in runs] == [UUID(chat["run_id"]), entered]
    assert {one.state.value for one in runs} == {"stopped"}


@pytest.mark.parametrize(
    ("act", "status"),
    [
        ("POST /api/chats/{chat_id}/runs", 201),
        ("POST /api/runs/{run_id}/take-out", 200),
        ("POST /api/runs/{run_id}/stop", 200),
    ],
)
async def test_what_was_done_before_an_access_ended_is_answered(
    act: str,
    status: int,
    chat: dict[str, Any],
    bo: Any,
    cy: Any,
    chats: Chats,
    runs: Runs,
    chat_members: ChatMembers,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    chat_id = UUID(chat["chat_id"])
    if "take-out" in act:
        waits = await chats.write(chat_id, "Two", by=bo.id)
        chat = chat | {"run_id": str(waits)}

    def and_then_end(part: object, name: str) -> None:
        do = getattr(part, name)

        async def done(*given: Any, **named: Any) -> Any:
            found = await do(*given, **named)
            await chat_members.end(chat_id, cy.id, by=bo.id)
            return found

        monkeypatch.setattr(part, name, done)

    and_then_end(chats, "write")
    and_then_end(runs, "stop")
    and_then_end(runs, "take_out")
    answer = await _ask(cy.api, act, chat)
    assert answer.status_code == status, answer.text
    assert answer.json()["thread_id"] == chat["chat_id"]
    assert (await cy.api.get(f"/api/chats/{chat_id}")).status_code == 404


async def test_a_lost_access_holds_up_no_other_pause(
    bo: Any,
    cy: Any,
    chats: Chats,
    chat_members: ChatMembers,
    pauses: Pauses,
    work: Work,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    families = []
    for access in (Access.READ, Access.WRITE):
        chat = await chats.begin("Heat pumps", by=bo.id)
        await chat_members.give(chat.id, cy.id, access, by=bo.id)
        (run,) = await chats.runs(chat.id, by=bo.id)
        families.append(await work(run.id))
        await families[-1].pause(reason="money")

    async def both(*_: Any, **__: Any) -> list[UUID]:
        """Stand for a look at a time when Cy could still write in both."""
        return [one.root for one in families]

    monkeypatch.setattr(WaitingPauseTable, "with_reason", both)
    await pauses.every_go_on("money", by=cy.id)
    states = [await one.state() for one in families]
    assert states == [AgentState.PAUSED, AgentState.READY]
