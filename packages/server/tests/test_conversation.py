"""A run of a console carries what the runs before it left."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from agent_xt_common.messaging.console import (
    AskConsole,
    ConsoleAnswer,
    ConsoleRequest,
    Done,
    ReadRun,
    SummarizeRun,
)
from agent_xt_common.messaging.tree import NotAllowed
from agent_xt_common.messaging.turns import Briefing
from agent_xt_common.states import Author, RunState
from agent_xt_common.texts import MAX_LONG_TEXT, MAX_TEXT
from agent_xt_server.domain.console.conversation import write_conversation
from agent_xt_server.domain.console.requests import Console
from agent_xt_server.domain.projects.threads import Threads
from agent_xt_server.domain.tree.messages import Messages
from agent_xt_server.shared.records import RunOfConsole

Work = Callable[[UUID], Awaitable[Any]]

OFFER = "Shall I open a thread that goes through the whole code?"
LONG = "Four files were read. " + "x" * 1_700 + f" {OFFER}"
SUMMARY = f"The person asked about the code. I read four files. I asked: {OFFER}"


class Talk:
    """A person and a coordinator, one run after another."""

    def __init__(
        self, console: UUID, threads: Threads, work: Work, requests: Console
    ) -> None:
        self._console = console
        self._threads = threads
        self._work = work
        self._requests = requests
        self.family: Any = None

    async def say(self, text: str) -> str | None:
        """Begin a run with a text. Return what it carries from the ones before."""
        self.family = await self._work(await self._threads.enter(self._console, text))
        briefing = await self.family.begin(self.family.root)
        assert isinstance(briefing, Briefing)
        assert briefing.record is None
        assert briefing.console is not None
        return briefing.console.conversation

    async def summarize(self, text: str, call_id: str = "end") -> ConsoleAnswer:
        return await self.ask(SummarizeRun(text=text), call_id)

    async def ask(self, request: ConsoleRequest, call_id: str) -> ConsoleAnswer:
        call = AskConsole(
            agent_id=self.family.root,
            turn=2,
            step=2,
            call_id=call_id,
            request=request,
        )
        return await self._requests.ask(call)

    async def answer(self, text: str, summary: str | None = None) -> None:
        if summary is not None:
            assert isinstance(await self.summarize(summary), Done)
        await self.family.finish(self.family.root, text)


@pytest.fixture
def talk(
    console: UUID, threads: Threads, work: Work, console_requests: Console
) -> Talk:
    return Talk(console, threads, work, console_requests)


async def test_a_short_yes_meets_the_offer_that_it_answers(talk: Talk) -> None:
    assert await talk.say("Look at the code.") is None
    await talk.answer("I look.", "The person wants to know the code.")
    await talk.say("And?")
    await talk.answer(LONG, SUMMARY)
    assert await talk.say("Yes.") == (
        "Run 1, finished. Its summary:\nThe person wants to know the code.\n\n"
        f"Run 2, finished. Its summary:\n{SUMMARY}\n\n"
        f"Your newest answer, whole, from run 2:\n{LONG}"
    )


async def test_an_answer_stands_in_for_a_summary_that_is_missing(talk: Talk) -> None:
    text, answer = "t" * MAX_TEXT, "a" * MAX_TEXT
    await talk.say(text)
    await talk.answer(answer)
    await talk.say("Go on.")
    await talk.family.fail(talk.family.root)
    assert await talk.say("Once more.") == (
        "Run 1, finished. It left no summary.\n"
        f"A person wrote:\n{text}\nYou answered:\n{answer}\n\n"
        "Run 2, failed. It left no summary.\n"
        "A person wrote:\nGo on.\nIt failed with Error:\nbroken"
    )


async def test_a_summary_that_is_too_long_is_refused_and_not_cut(
    talk: Talk, console: UUID, api: AsyncClient
) -> None:
    async def stored() -> object:
        (run,) = (await api.get(f"/api/threads/{console}/runs")).json()
        return run["summary"]

    await talk.say("Count.")
    refused = await talk.summarize("s" * 1_001)
    assert isinstance(refused, NotAllowed)
    assert "has 1001 characters, and 1000 is the limit" in refused.reason
    assert await stored() is None
    for text, call_id in (("s" * 1_000, "again"), ("Shorter.", "once more")):
        assert isinstance(await talk.summarize(text, call_id), Done)
        assert await stored() == text


async def test_only_a_coordinator_leaves_a_summary(
    threads: Threads, console: UUID, work: Work, console_requests: Console
) -> None:
    project = (await threads.one(console)).project_id
    thread = await threads.open(project, "Cars", None)
    family = await work(await threads.enter(thread.id, "Count."))
    call = AskConsole(
        agent_id=family.root,
        turn=1,
        step=2,
        call_id="end",
        request=SummarizeRun(text="Counted."),
    )
    assert isinstance(await console_requests.ask(call), NotAllowed)


async def test_a_coordinator_reads_an_earlier_run_whole(
    talk: Talk, messages: Messages, threads: Threads, console: UUID
) -> None:
    text, answer = "t" * MAX_TEXT, "a" * 9_000
    await talk.say(text)
    await messages.write(talk.family.root, "Use euros.")
    await talk.answer(answer, "Short.")
    await talk.say("What was it?")
    first = await talk.ask(ReadRun(run=1), "first")
    second = await talk.ask(ReadRun(run=1, part=2), "second")
    assert isinstance(first, Done)
    assert isinstance(second, Done)
    begins = "This is part {} of 2.\n\n"
    assert first.text.startswith(begins.format(1))
    whole = first.text.removeprefix(begins.format(1)) + second.text.removeprefix(
        begins.format(2)
    )
    assert whole == (
        f"Run 1, finished.\n\nA person wrote:\n{text}\n\n"
        f"You answered:\n{answer}\n\n"
        "The person wrote, and you did not get it:\nUse euros.\n\n"
        "Your summary of it:\nShort."
    )
    for request, why in (
        (ReadRun(run=1, part=3), "Run 1 has 2 parts."),
        (ReadRun(run=2), "Only a run before this one can be read. This is run 2."),
    ):
        refused = await talk.ask(request, why[:20])
        assert isinstance(refused, NotAllowed)
        assert refused.reason == why


def _run(place: int, size: int, summary: str | None = None) -> RunOfConsole:
    return RunOfConsole(
        place,
        "t" * size,
        RunState.FINISHED,
        Author.PERSON,
        summary,
        "a" * size,
        None,
    )


def test_what_does_not_fit_is_named_and_not_cut() -> None:
    earlier = [_run(place, MAX_TEXT) for place in range(1, 7)]
    text = write_conversation([*earlier, _run(7, 8_000, "Seven.")])
    assert len(text) <= MAX_LONG_TEXT
    told = text.split("\n\n")
    assert told[:4] == [
        f"Run {place}, finished. It is too long to be told here. Use read_run."
        for place in (1, 2, 3, 4)
    ]
    assert ("t" * MAX_TEXT in told[4], "a" * MAX_TEXT in told[5]) == (True, True)
    assert text.endswith("a" * 8_000)


def test_the_text_of_the_server_is_not_told_as_one_of_a_person() -> None:
    one = RunOfConsole(1, "Told.", RunState.FINISHED, Author.SERVER, None, "So.", None)
    assert write_conversation([one]) == (
        "Run 1, finished. It left no summary.\nYou answered:\nSo."
    )
