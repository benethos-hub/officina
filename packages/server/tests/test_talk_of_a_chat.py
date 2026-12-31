"""The agent of a chat gets what was said before."""

from __future__ import annotations

import json
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.chats import MAX_SAID, MAX_TALK, Said, Talk
from benethos_officina_common.messaging.events import (
    ToolCalled,
    ToolCalledData,
    ToolReturned,
    ToolReturnedData,
    WebSearched,
    WebSearchedData,
)
from benethos_officina_common.messaging.turns import Briefing, FindPage, PageLookedUp
from benethos_officina_common.states import Author, RunState
from benethos_officina_common.texts import cut_text
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.talk import in_a_talk
from benethos_officina_server.domain.chats.used import used_in_words
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import MessageRefusedError, Messages
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.shared.chats import UsedTool
from benethos_officina_server.shared.records import RunOfConsole
from given_messages import given


async def _last(chats: Chats, chat: UUID) -> UUID:
    return (await chats.runs(chat))[-1].id


def _said(talk: Talk | None) -> list[tuple[str, str]]:
    assert talk is not None
    return [(one.by, one.text) for one in talk.said]


async def _briefing(family: Any) -> Briefing:
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    return briefing


async def test_the_next_agent_gets_the_talk(chats: Chats, work: Any) -> None:
    chat = await chats.begin("One")
    family = await work(await _last(chats, chat.id))
    # A turn that begins anew gets the same.
    briefing = await _briefing(family)
    assert briefing.talk == given(
        Talk,
    )
    assert briefing.task == "One"
    assert briefing.today is not None
    assert (briefing.from_memory, briefing.record, briefing.project_id) == (None,) * 3
    await family.finish(family.root, "Answer")

    await chats.write(chat.id, "Two")
    family = await work(await _last(chats, chat.id))
    talk = (await _briefing(family)).talk
    assert _said(talk) == [("person", "One"), ("agent", "Answer")]


async def test_a_later_agent_learns_what_was_used_for_an_answer(
    chats: Chats, work: Any, events: Events, database: Database, signed_in: Any
) -> None:
    async def call(tool: str, succeeded: bool = True, **arguments: Any) -> None:
        one = {"call_id": "a", "tool": tool}
        given = cut_text(json.dumps(arguments))
        called = ToolCalledData(**one, arguments=given)
        await events.take(ToolCalled(**family._frame(family.root), data=called))
        back = ToolReturnedData(**one, succeeded=succeeded, result=cut_text("secret"))
        await events.take(ToolReturned(**family._frame(family.root), data=back))

    waiting = WaitingFiles(database)
    sent = [
        (await waiting.take(name, b"1;2", by=signed_in.user_id)).id
        for name in ("a.csv", "b.csv")
    ]
    chat = await chats.begin("One", sent)
    family = await work(await _last(chats, chat.id))
    await call("read_project_file", name="a.csv")
    await call("read_project_file", name="a.csv", page=2)
    await call("read_project_file", False, name="b.csv")
    # A name that the chat does not have is not passed on.
    await call("read_project_file", name="of-others.csv")
    await call("search_web", question="What does a heat pump cost?")
    await family.finish(family.root, "Answer")

    await chats.write(chat.id, "Two")
    family = await work(await _last(chats, chat.id))
    talk = (await _briefing(family)).talk
    assert talk is not None
    assert [one.used for one in talk.said] == [
        None,
        "Tools used: read_project_file (3 times), search_web. Files read: a.csv.",
    ]


def test_the_line_on_an_answer_is_short() -> None:
    names = [f"{number}.csv" for number in range(12)]
    used = [UsedTool("read_project_file", json.dumps({"name": one})) for one in names]
    told = used_in_words(used, names)
    assert told is not None
    assert told.endswith("8.csv, 9.csv and 2 more.")
    odd = [UsedTool("read_project_file", one) for one in ("", "[1]", '{"name": 1}')]
    assert used_in_words(odd, names) == "Tools used: read_project_file (3 times)."
    assert used_in_words([], names) is None


async def test_a_text_without_an_answer_stays_in_the_talk(
    chats: Chats, runs: Runs, work: Any, signed_in: Any
) -> None:
    chat = await chats.begin("One")
    taken_out = await chats.write(chat.id, "Not meant")
    await chats.write(chat.id, "Two")
    await runs.stop(taken_out, by=signed_in.user_id)
    family = await work((await chats.runs(chat.id))[0].id)
    await family.fail(family.root)
    family = await work(await _last(chats, chat.id))
    # What left the line before an agent saw it was never said.
    assert _said((await _briefing(family)).talk) == [("person", "One")]


async def test_a_run_outside_of_a_chat_has_no_talk(family: Any) -> None:
    assert (await _briefing(family)).talk is None


def _run(place: int, size: int) -> RunOfConsole:
    return RunOfConsole(
        place=place,
        task="x" * size,
        state=RunState.FINISHED,
        entered_by=Author.PERSON,
        summary=None,
        answer="y" * size,
        failure=None,
    )


def test_a_long_talk_begins_later() -> None:
    size = MAX_TALK // 8
    talk = in_a_talk([_run(place, size) for place in range(1, 6)])
    assert (len(talk.said), talk.begins_later) == (8, True)
    assert not in_a_talk([_run(place, size) for place in range(1, 5)]).begins_later
    many = in_a_talk([_run(place, 1) for place in range(MAX_SAID)])
    assert (len(many.said), many.begins_later) == (MAX_SAID, True)
    assert many.said[0] == Said(by="person", text="x")


async def test_nobody_writes_beside_the_line_of_a_chat(
    chats: Chats, work: Any, messages: Messages, api: AsyncClient, signed_in: Any
) -> None:
    chat = await chats.begin("One")
    family = await work(await _last(chats, chat.id))
    with pytest.raises(MessageRefusedError, match="into the chat"):
        await messages.write(family.root, "Two", by=signed_in.user_id)
    url = f"/api/agents/{family.root}/messages"
    refused = await api.post(url, json={"text": "Two"})
    assert refused.status_code == 409
    assert refused.json()["detail"] == "Write the next text into the chat itself."


async def test_a_page_from_an_earlier_search_of_the_chat_can_be_read(
    chats: Chats, work: Any, events: Events, turns: Turns
) -> None:
    address = "https://pumps.example/heat"
    searched = WebSearchedData.model_validate(
        {
            "call_id": "a",
            "question": cut_text("Heat pumps?"),
            "queries": ("heat pumps",),
            "pages": ({"address": address, "title": "Heat pumps"},),
            "input_tokens": 1,
            "output_tokens": 1,
        }
    )

    async def finds(family: Any) -> bool:
        briefing = await _briefing(family)
        ask = FindPage(agent_id=family.root, turn=briefing.turn, address=address)
        found = await turns.find_page(ask)
        assert isinstance(found, PageLookedUp)
        return found.found

    chat = await chats.begin("One")
    family = await work(await _last(chats, chat.id))
    await events.take(WebSearched(**family._frame(family.root), data=searched))
    await family.finish(family.root, "Answer")
    await chats.write(chat.id, "Two")
    assert await finds(await work(await _last(chats, chat.id)))
    other = await chats.begin("Another chat")
    assert not await finds(await work(await _last(chats, other.id)))
