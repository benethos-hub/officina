"""A run of a console carries what the runs before it left."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.descriptions.agent_types import (
    FOLDING_TOOLS,
    MEMORY_TOOLS,
)
from benethos_officina_common.messaging.console import (
    AskConsole,
    ConsoleAnswer,
    ConsoleBriefing,
    ConsoleRequest,
    Done,
    ReadRun,
    SummarizeConversation,
    SummarizeRun,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import Author, RunState
from benethos_officina_common.texts import MAX_LONG_TEXT, MAX_TEXT
from benethos_officina_server.domain.console.conversation import (
    SummarySizes,
    write_conversation,
)
from benethos_officina_server.domain.console.folding import those_that_leave
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.projects.threads import RunOfThread, Threads
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.shared.records import RunOfConsole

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
        # It is the last one of the line, and a run that folds counts too.
        assert briefing.console.place == len(await self.runs())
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

    async def runs(self) -> list[RunOfThread]:
        return await self._threads.runs(self._console)

    async def fold(self) -> ConsoleBriefing:
        """Begin the run that folds, which is the last of the line."""
        last = (await self.runs())[-1]
        self.family = await self._work(last.id)
        briefing = await self.family.begin(self.family.root)
        assert isinstance(briefing, Briefing)
        assert briefing.console is not None
        # It opens no thread and gives nobody a task.
        assert set(briefing.type.tools) == FOLDING_TOOLS - MEMORY_TOOLS
        # Its type has no tool for the memory, so it is told of none.
        assert "mark_point" not in briefing.task
        assert "a note" not in briefing.task
        return briefing.console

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


async def test_a_summary_that_is_much_too_long_is_refused_and_not_cut(
    talk: Talk, console: UUID, api: AsyncClient
) -> None:
    async def stored() -> object:
        (run,) = (await api.get(f"/api/threads/{console}/runs")).json()
        return run["summary"]

    await talk.say("Count.")
    refused = await talk.summarize("s" * 1_251)
    assert isinstance(refused, NotAllowed)
    assert "has 1251 characters, and 1000 is the limit" in refused.reason
    assert await stored() is None
    for text, call_id in (("s" * 1_250, "again"), ("Shorter.", "once more")):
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
    seventh = _run(7, 8_000, "Seven.")
    text = write_conversation([*earlier, seventh], seventh)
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


SMALL = pytest.mark.parametrize(
    "summaries", [SummarySizes(run=100, runs=200, conversation=150)], indirect=True
)
ONE, TWO, THREE, FOUR = (letter * 80 for letter in "1234")


async def _three_runs(talk: Talk) -> None:
    for text in (ONE, TWO, THREE):
        await talk.say(f"Say {text[0]}.")
        await talk.answer(f"Whole {text[0]}.", text)


@SMALL
async def test_the_oldest_summaries_are_folded_into_one(talk: Talk) -> None:
    await _three_runs(talk)
    *_, third, fold = await talk.runs()
    assert third.state == RunState.FINISHED
    assert (fold.state, fold.entered_by) == (RunState.OPENED, Author.SERVER)
    assert (fold.place, fold.folds_to) == (4, 2)
    told = await talk.fold()
    assert (told.folds, told.summary_size, told.place) == (True, 150, 4)
    # It gets those that leave and no other one.
    assert told.conversation == (
        f"Run 1, finished. Its summary:\n{ONE}\n\nRun 2, finished. Its summary:\n{TWO}"
    )
    long = await talk.ask(SummarizeConversation(text="s" * 188), "long")
    assert isinstance(long, NotAllowed)
    assert "150 is the limit" in long.reason
    # It leaves no summary of itself.
    assert isinstance(await talk.summarize("Folded.", "other"), NotAllowed)
    folded = await talk.ask(SummarizeConversation(text="One and two."), "short")
    assert isinstance(folded, Done)
    await talk.answer("Written.")
    last = (await talk.runs())[-1]
    assert (last.folds_to, last.summary) == (2, None)
    assert last.conversation == "One and two."
    assert await talk.say("Go on.") == (
        "The conversation so far, in your words:\nOne and two.\n\n"
        f"Run 3, finished. Its summary:\n{THREE}\n\n"
        "Your newest answer, whole, from run 3:\nWhole 3."
    )
    # The next fold takes up what the first one wrote.
    await talk.answer("Whole 5.", FOUR)
    await talk.say("And on.")
    await talk.answer("Whole 6.", ONE)
    assert (await talk.fold()).conversation == (
        "The conversation so far, in your words:\nOne and two.\n\n"
        f"Run 3, finished. Its summary:\n{THREE}\n\n"
        f"Run 5, finished. Its summary:\n{FOUR}"
    )


@SMALL
@pytest.mark.parametrize("writes", [True, False])
async def test_a_fold_that_fails_leaves_every_summary(
    writes: bool, talk: Talk, threads: Threads, console: UUID
) -> None:
    await _three_runs(talk)
    await talk.fold()
    if writes:
        await talk.ask(SummarizeConversation(text="One and two."), "short")
    await talk.family.fail(talk.family.root)
    assert not (await threads.one(console)).held
    carried = await talk.say("Go on.")
    assert carried is not None
    assert all(text in carried for text in (ONE, TWO, THREE))
    assert "One and two." not in carried
    # The run after it is followed by another try.
    assert len(await talk.runs()) == 5
    await talk.answer("Whole 5.", FOUR)
    assert [one.folds_to for one in await talk.runs()][3:] == [2, None, 3]


async def _fold_path(threads: Threads, console: UUID) -> str:
    return f"/api/projects/{(await threads.one(console)).project_id}/console/fold"


async def test_a_person_has_the_conversation_summed_up_between_two_runs(
    talk: Talk, api: AsyncClient, threads: Threads, console: UUID
) -> None:
    path = await _fold_path(threads, console)
    empty = await api.post(path, json={})
    assert empty.status_code == 409
    assert "no run that is not summed up" in empty.json()["detail"]
    await talk.say("Say 1.")
    at_work = await api.post(path, json={})
    assert at_work.status_code == 409
    assert "works or waits" in at_work.json()["detail"]
    await talk.answer("Whole 1.", ONE)
    # The summaries are short, so none folds by itself.
    assert len(await talk.runs()) == 1
    entered = await api.post(path, json={"keep": "The prices."})
    assert entered.status_code == 201
    assert entered.json()["entered_by"] == "person"
    told = await talk.fold()
    assert (told.folds, told.place) == (True, 2)
    assert told.conversation == f"Run 1, finished. Its summary:\n{ONE}"
    fold = (await talk.runs())[-1]
    assert (fold.folds_to, fold.keep) == (1, "The prices.")
    assert fold.task.startswith("A person asks you to sum up the conversation.")
    assert fold.task.endswith("keep this:\nThe prices.")
    (_, shown) = (await api.get(f"/api/threads/{fold.thread_id}/runs")).json()
    assert shown["keep"] == "The prices."
    await talk.ask(SummarizeConversation(text="One."), "short")
    await talk.answer("Written.")
    # It is not followed by another one, and nothing is left to sum up.
    assert len(await talk.runs()) == 2
    assert (await api.post(path, json={})).status_code == 409
    carried = await talk.say("Go on.")
    assert carried is not None
    assert carried.startswith("The conversation so far, in your words:\nOne.")
    # A run reads the wish as the words of the person, and not the task around them.
    read = await talk.ask(ReadRun(run=2), "read")
    assert isinstance(read, Done)
    assert "A person asked you to sum up the conversation" in read.text
    assert "The prices." in read.text
    assert "A person wrote:" not in read.text


async def test_a_fold_that_a_person_asks_for_frees_a_line_that_is_held(
    talk: Talk, api: AsyncClient, threads: Threads, console: UUID
) -> None:
    await talk.say("Say 1.")
    await talk.family.fail(talk.family.root)
    assert (await threads.one(console)).held
    path = await _fold_path(threads, console)
    assert (await api.post(path, json={})).status_code == 201
    assert not (await threads.one(console)).held
    assert (await talk.fold()).folds


async def test_a_fold_is_refused_without_a_project_that_is_in_use(
    api: AsyncClient, threads: Threads, console: UUID
) -> None:
    unknown = f"/api/projects/{uuid4()}/console/fold"
    assert (await api.post(unknown, json={})).status_code == 404
    path = await _fold_path(threads, console)
    archive = path.replace("console/fold", "archive")
    assert (await api.post(archive)).is_success
    refused = await api.post(path, json={})
    assert (refused.status_code, refused.json()["detail"]) == (
        409,
        "The project is archived.",
    )


@SMALL
async def test_a_text_that_waits_goes_before_a_fold(
    talk: Talk, threads: Threads, console: UUID
) -> None:
    for text in (ONE, TWO):
        await talk.say("Say it.")
        await talk.answer("Said.", text)
    await talk.say("Say 3.")
    await threads.enter(console, "And 4.")
    await talk.answer("Said.", THREE)
    line = await talk.runs()
    assert [(one.state, one.folds_to) for one in line[2:]] == [
        (RunState.FINISHED, None),
        (RunState.OPENED, None),
    ]


def _with(place: int, size: int) -> RunOfConsole:
    return _run(place, 1, "s" * size)


@pytest.mark.parametrize(
    ("sizes", "leave"),
    [
        # At the limit nothing leaves.
        ((50, 50), 0),
        ((50, 50, 1), 2),
        ((60, 49, 1), 1),
        ((20, 20, 20, 20, 21), 3),
        # The last one stays, however long it is.
        ((10, 200), 1),
        ((200,), 0),
        ((), 0),
    ],
)
def test_the_newest_summaries_stay(sizes: tuple[int, ...], leave: int) -> None:
    carried = [_with(place, size) for place, size in enumerate(sizes, start=1)]
    assert those_that_leave(carried, 100) == carried[:leave]
