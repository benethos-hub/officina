"""A person talks to one agent in a chat, without a project."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.states import RunState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats, UnknownChatError
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.runs.runs import Runs


async def _states(chats: Chats, chat: UUID) -> list[RunState]:
    return [one.state for one in await chats.runs(chat)]


async def test_a_chat_begins_with_a_text_that_gives_it_its_title(
    chats: Chats,
) -> None:
    chat = await chats.begin("\n  How  does a heat pump work?\nIn short.")
    assert chat.title == "How does a heat pump work?"
    assert await chats.one(chat.id) == chat
    (run,) = await chats.runs(chat.id)
    assert (run.place, run.state) == (1, RunState.OPENED)
    long = await chats.begin("x" * 100)
    assert len(long.title) == 80


async def test_the_agent_of_a_chat_works_alone_and_changes_nothing(
    chats: Chats, stored_runs: StoredRuns
) -> None:
    chat = await chats.begin("Hello")
    (run,) = await chats.runs(chat.id)
    (agent,) = await stored_runs.agents(run.id)
    kind = agent.type
    assert kind.name == "chat-partner"
    assert kind.tools == ("search_web", "read_page", "read_project_file")
    assert kind.spawns == ()
    assert (kind.workplace, kind.network, kind.memory) == ("none", False, "none")


async def test_the_texts_of_a_chat_are_answered_one_after_another(
    chats: Chats, work: Any
) -> None:
    chat = await chats.begin("One")
    second = await chats.write(chat.id, "Two")
    third = await chats.write(chat.id, "Three")
    waits, opened = RunState.WAITING, RunState.OPENED
    assert await _states(chats, chat.id) == [opened, waits, waits]
    first = (await chats.runs(chat.id))[0].id
    family = await work(first)
    await family.finish(family.root, "Answer")
    assert await _states(chats, chat.id) == [RunState.FINISHED, opened, waits]
    assert [one.id for one in await chats.runs(chat.id)] == [first, second, third]


async def test_a_failure_does_not_hold_a_chat(chats: Chats, work: Any) -> None:
    chat = await chats.begin("One")
    await chats.write(chat.id, "Two")
    family = await work((await chats.runs(chat.id))[0].id)
    await family.fail(family.root)
    assert await _states(chats, chat.id) == [RunState.FAILED, RunState.OPENED]


async def test_the_next_text_begins_after_a_run_was_stopped(
    chats: Chats, runs: Runs, signed_in: Any
) -> None:
    chat = await chats.begin("One")
    waiting = await chats.write(chat.id, "Two")
    await runs.stop((await chats.runs(chat.id))[0].id, by=signed_in.user_id)
    assert await _states(chats, chat.id) == [RunState.STOPPED, RunState.OPENED]
    await runs.stop(waiting, by=signed_in.user_id)
    await chats.write(chat.id, "Three")
    assert (await _states(chats, chat.id))[-1] == RunState.OPENED


async def test_a_chat_gets_another_title(chats: Chats) -> None:
    chat = await chats.begin("One")
    assert (await chats.rename(chat.id, "Heat pumps")).title == "Heat pumps"
    assert (await chats.one(chat.id)).title == "Heat pumps"


async def test_an_unknown_chat_is_refused(chats: Chats, console: UUID) -> None:
    # A thread of a project is no chat.
    for unknown in (uuid4(), console):
        with pytest.raises(UnknownChatError):
            await chats.one(unknown)
        with pytest.raises(UnknownChatError):
            await chats.write(unknown, "Hello")
        with pytest.raises(UnknownChatError):
            await chats.rename(unknown, "Hello")


async def test_a_chat_is_no_thread_of_a_project(
    chats: Chats, database: Database
) -> None:
    chat = await chats.begin("One")
    async with database.transaction() as data:
        assert await data.threads.one(chat.id) is None
        assert await data.threads.lock(chat.id) is None
