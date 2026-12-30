"""The agent of a chat gets what was said before."""

from __future__ import annotations

from typing import Any
from uuid import UUID

import pytest

from benethos_officina_common.messaging.chats import MAX_SAID, MAX_TALK, Said, Talk
from benethos_officina_common.messaging.events import WebSearched, WebSearchedData
from benethos_officina_common.messaging.turns import Briefing, FindPage, PageLookedUp
from benethos_officina_common.states import RunState
from benethos_officina_common.texts import cut_text
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.talk import in_a_talk
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.tree.messages import MessageRefusedError, Messages
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.shared.records import EarlierRun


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
    assert briefing.talk == Talk()
    assert briefing.task == "One"
    assert briefing.today is not None
    assert (briefing.from_memory, briefing.record, briefing.project_id) == (None,) * 3
    await family.finish(family.root, "Answer")

    await chats.write(chat.id, "Two")
    family = await work(await _last(chats, chat.id))
    talk = (await _briefing(family)).talk
    assert _said(talk) == [("person", "One"), ("agent", "Answer")]


async def test_a_text_without_an_answer_stays_in_the_talk(
    chats: Chats, runs: Runs, work: Any
) -> None:
    chat = await chats.begin("One")
    taken_out = await chats.write(chat.id, "Not meant")
    await chats.write(chat.id, "Two")
    await runs.stop(taken_out)
    family = await work((await chats.runs(chat.id))[0].id)
    await family.fail(family.root)
    family = await work(await _last(chats, chat.id))
    # What left the line before an agent saw it was never said.
    assert _said((await _briefing(family)).talk) == [("person", "One")]


async def test_a_run_outside_of_a_chat_has_no_talk(family: Any) -> None:
    assert (await _briefing(family)).talk is None


def _run(place: int, size: int) -> EarlierRun:
    return EarlierRun(place, "x" * size, RunState.FINISHED, "y" * size)


def test_a_long_talk_begins_later() -> None:
    size = MAX_TALK // 8
    talk = in_a_talk([_run(place, size) for place in range(1, 6)])
    assert (len(talk.said), talk.begins_later) == (8, True)
    assert not in_a_talk([_run(place, size) for place in range(1, 5)]).begins_later
    many = in_a_talk([_run(place, 1) for place in range(MAX_SAID)])
    assert (len(many.said), many.begins_later) == (MAX_SAID, True)
    assert many.said[0] == Said(by="person", text="x")


async def test_nobody_writes_beside_the_line_of_a_chat(
    chats: Chats, work: Any, messages: Messages
) -> None:
    chat = await chats.begin("One")
    family = await work(await _last(chats, chat.id))
    with pytest.raises(MessageRefusedError, match="into the chat"):
        await messages.write(family.root, "Two")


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
