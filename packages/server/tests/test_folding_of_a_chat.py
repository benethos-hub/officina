"""The oldest texts of a long chat are folded into a summary."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.console import (
    AskConsole,
    ConsoleAnswer,
    SummarizeConversation,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import Author, RunState
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.shared.records import RunOfThread

# Each text and each answer below has 10 characters.
SIZES = SummarySizes(texts_of_chat=50, chat=20)
pytestmark = pytest.mark.parametrize("summaries", [SIZES], indirect=True)


async def _last(chats: Chats, chat: UUID) -> RunOfThread:
    return (await chats.runs(chat))[-1]


async def _briefing(family: Any) -> Briefing:
    briefing = await family.begin(family.root)
    assert isinstance(briefing, Briefing)
    return briefing


def _texts(briefing: Briefing) -> list[str]:
    assert briefing.talk is not None
    return [one.text for one in briefing.talk.said]


async def _talk(chats: Chats, work: Any, *numbers: int) -> UUID:
    """Let a person and an agent say one text each for every number."""
    chat = None
    for number in numbers:
        if chat is None:
            chat = (await chats.begin(f"question {number}")).id
        else:
            await chats.write(chat, f"question {number}")
        family = await work((await _last(chats, chat)).id)
        await family.finish(family.root, f"answer   {number}")
    assert chat is not None
    return chat


async def _summarize(
    console: Console, family: Any, briefing: Briefing, text: str
) -> ConsoleAnswer:
    return await console.ask(
        AskConsole(
            agent_id=family.root,
            turn=briefing.turn,
            step=2,
            call_id=str(uuid4()),
            request=SummarizeConversation(text=text),
        )
    )


async def test_the_oldest_texts_leave_for_a_summary(
    chats: Chats, work: Any, console_requests: Console
) -> None:
    chat = await _talk(chats, work, 1, 2)
    assert (await _last(chats, chat)).folds_to is None
    await chats.write(chat, "question 3")
    family = await work((await _last(chats, chat)).id)
    await family.finish(family.root, "answer   3")

    fold = await _last(chats, chat)
    assert (fold.place, fold.folds_to, fold.state) == (4, 2, RunState.OPENED)
    assert fold.entered_by == Author.SERVER
    family = await work(fold.id)
    briefing = await _briefing(family)
    assert _texts(briefing) == ["question 1", "answer   1", "question 2", "answer   2"]
    assert briefing.talk is not None
    assert briefing.talk.folds_to_size == 20
    assert (briefing.type.tools, briefing.skills) == ((), ())

    # A text that comes meanwhile waits.
    await chats.write(chat, "question 4")
    assert (await _last(chats, chat)).state == RunState.WAITING
    refused = await _summarize(console_requests, family, briefing, "x" * 26)
    assert isinstance(refused, NotAllowed)
    assert "20 is the limit" in refused.reason
    done = await _summarize(console_requests, family, briefing, "Two questions.")
    assert not isinstance(done, NotAllowed)
    await family.finish(family.root)

    family = await work((await _last(chats, chat)).id)
    briefing = await _briefing(family)
    assert _texts(briefing) == ["question 3", "answer   3"]
    assert briefing.talk is not None
    assert briefing.talk.summary == "Two questions."
    assert briefing.talk.folds_to_size is None
    # A person still reads all of it, and where it was folded.
    runs = await chats.runs(chat)
    assert [one.place for one in runs] == [1, 2, 3, 4, 5]
    assert (runs[3].conversation, runs[3].folds_to) == ("Two questions.", 2)


async def test_a_fold_that_fails_is_tried_again(chats: Chats, work: Any) -> None:
    chat = await _talk(chats, work, 1, 2, 3)
    family = await work((await _last(chats, chat)).id)
    await family.fail(family.root)
    # Nothing begins behind it until a person writes.
    assert (await _last(chats, chat)).place == 4
    await chats.write(chat, "question 4")
    family = await work((await _last(chats, chat)).id)
    briefing = await _briefing(family)
    assert len(_texts(briefing)) == 6
    assert briefing.talk is not None
    assert briefing.talk.summary is None
    await family.finish(family.root, "answer   4")
    fold = await _last(chats, chat)
    assert (fold.place, fold.folds_to) == (6, 3)


async def test_nothing_is_folded_while_a_text_waits(
    chats: Chats, work: Any, runs: Runs, signed_in: Any
) -> None:
    chat = await _talk(chats, work, 1, 2)
    third, fourth = [await chats.write(chat, f"question {one}") for one in (3, 4)]
    family = await work(third)
    await family.finish(family.root, "answer   3")
    last = await _last(chats, chat)
    assert (last.id, last.state) == (fourth, RunState.OPENED)
    # One that was stopped folds nothing either.
    await runs.stop(fourth, by=signed_in.user_id)
    assert (await _last(chats, chat)).id == fourth


async def test_only_a_run_that_folds_leaves_a_summary(
    chats: Chats, work: Any, console_requests: Console
) -> None:
    chat = (await chats.begin("question 1")).id
    family = await work((await _last(chats, chat)).id)
    briefing = await _briefing(family)
    answer = await _summarize(console_requests, family, briefing, "A summary.")
    assert isinstance(answer, NotAllowed)


async def test_the_list_counts_no_fold_as_a_text(chats: Chats, work: Any) -> None:
    chat = await _talk(chats, work, 1, 2, 3)
    *_, newest, fold = await chats.runs(chat)
    assert fold.folds_to is not None
    (listed,) = (await chats.page()).chats
    assert listed.last_text_at == newest.opened_at
