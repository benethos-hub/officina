"""An agent of a chat goes on with the talk as if it had led it itself."""

from __future__ import annotations

import asyncio
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import pytest
from pydantic_ai.exceptions import UnexpectedModelBehavior
from pydantic_ai.messages import (
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    UserPromptPart,
)
from pydantic_ai.models.function import AgentInfo, FunctionModel

from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.messaging.chats import Said, Talk
from benethos_officina_common.messaging.events import AgentFinished, Event
from benethos_officina_common.messaging.turns import Briefing, Step, StepStored
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_worker.agent import build_agent, first_prompt
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.talk import (
    NO_ANSWER,
    SUMMARY,
    TAKEN_IN,
    as_messages,
)
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import reading_of
from given_messages import given

NO_TREE: Any = None
TALK = Talk(said=(Said(by="person", text="One"), Said(by="agent", text="Answer")))


def _briefing(**fields: Any) -> Briefing:
    kind = given(
        AgentType,
        name="chat-partner",
        description="Answers.",
        model="small",
        tools=("read_file",),
        spawns=(),
        instructions="Talk with the person.",
    )
    known: dict[str, Any] = {
        "turn": 1,
        "went_on": None,
        "type": kind,
        "task": "Two",
        "today": "Monday, 2026-12-28 (UTC)",
        "project_id": None,
        "instructions": None,
        "record": None,
        "thread_branch": None,
        "lacks_repository": False,
        "messages": (),
        "last_step": 0,
        "last_seq": 0,
        "confirm_within": 30,
        "max_requests": 50,
        "spawns": (),
        "workflows": (),
        "workflow": None,
        "check": None,
        "results": None,
        "console": None,
        "talk": TALK,
    }
    return given(Briefing, **(known | fields))


def _texts(messages: list[ModelMessage]) -> list[tuple[str, str]]:
    """Return who said what. A call of a tool and its result are left out."""
    return [
        ("person" if isinstance(part, UserPromptPart) else "agent", str(part.content))
        for message in messages
        for part in message.parts
        if isinstance(part, UserPromptPart | TextPart)
    ]


def test_a_text_without_an_answer_gets_a_note() -> None:
    said = [Said(by="person", text=text) for text in ("One", "Two")]
    told = _texts(as_messages(Talk(said=tuple(said))))
    note = ("agent", NO_ANSWER)
    assert told == [("person", "One"), note, ("person", "Two"), note]
    assert as_messages(None) == []


def test_a_note_below_an_answer_says_what_was_used_for_it() -> None:
    said = [
        Said(by="person", text="One"),
        Said(by="agent", text="Answer", used="Tools used: search_web."),
    ]
    told = _texts(as_messages(Talk(said=tuple(said))))
    assert told == [("person", "One"), ("agent", "Answer")]
    begun = first_prompt(_briefing(talk=Talk(said=tuple(said))))
    note = "[A note of the system on your answer above. Tools used: search_web.]"
    assert begun == f"{note}\n\nTwo"
    # The next run finds the same text, so the cache of the provider holds.
    later = [*said, Said(by="person", text="Two"), Said(by="agent", text="Second")]
    assert _texts(as_messages(Talk(said=tuple(later))))[2] == ("person", begun)


class _Partner:
    """Answers for the model of a chat, and keeps what it was asked with."""

    def __init__(self) -> None:
        self.asked: list[list[ModelMessage]] = []
        self.tools: set[str] = set()
        self.told = ""
        self.steps: list[Step] = []
        self.events: list[Event] = []

    def answer(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        self.asked.append(list(messages))
        self.tools = {tool.name for tool in info.function_tools}
        self.told = info.instructions or ""
        if isinstance(messages[-1], ModelRequest) and any(
            isinstance(part, UserPromptPart) for part in messages[-1].parts
        ):
            call = ToolCallPart("read_file", {"path": "a.txt"}, tool_call_id="a")
            return ModelResponse([call])
        return ModelResponse([TextPart("Second answer")])

    async def _store(self, step: Step, takes: Messages, meets: object) -> StepStored:
        assert step.number == len(self.steps) + 1
        self.steps.append(step)
        return given(StepStored, messages=())

    async def _report(self, event: Event) -> None:
        self.events.append(event)

    async def turn(self, folder: Path, number: int = 1, **given: Any) -> None:
        briefing = _briefing(
            turn=number,
            went_on="worker_lost" if number > 1 else None,
            last_step=len(self.steps),
            **given,
        )
        await work_turn(
            lambda briefing: build_agent(briefing, FunctionModel(self.answer)),
            briefing,
            Conversation(list(self.steps), self._store),
            PlaceOfAgent(
                reading_of(folder),
                uuid4(),
                Tree(NO_TREE, uuid4(), number),
            ),
            Reporter(uuid4(), uuid4(), number, 0, self._report),
        )


async def test_the_talk_stands_before_the_new_text(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("words")
    partner = _Partner()
    await partner.turn(tmp_path)
    # The new text stands alone, since the next run finds it in the talk like that.
    talk = [("person", "One"), ("agent", "Answer"), ("person", "Two")]
    assert [_texts(asked) for asked in partner.asked] == [talk, talk]
    assert first_prompt(_briefing()) == "Two"
    # What was said before is no step of this agent.
    stored = Conversation(partner.steps, partner._store).messages
    assert _texts(stored) == [("person", "Two"), ("agent", "Second answer")]
    last = partner.events[-1]
    assert isinstance(last, AgentFinished)
    assert (last.data.result.text, last.data.requests) == ("Second answer", 2)


async def test_another_worker_goes_on_with_the_talk(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("words")
    partner = _Partner()
    await partner.turn(tmp_path)
    before = partner.asked[-1]
    for stored in (1, 2, 3):
        partner.steps, partner.asked = partner.steps[:stored], []
        await partner.turn(tmp_path, number=2)
        assert len(partner.steps) == 4
        assert _texts(partner.asked[-1]) == _texts(before)


async def test_an_agent_of_a_chat_puts_a_question_into_its_answer(
    tmp_path: Path,
) -> None:
    (tmp_path / "a.txt").write_text("words")
    partner = _Partner()
    await partner.turn(tmp_path)
    assert partner.tools == {"read_file"}
    assert "Today is Monday" in partner.told
    assert "newest part" not in partner.told


async def test_an_agent_hears_that_a_talk_is_longer(tmp_path: Path) -> None:
    (tmp_path / "a.txt").write_text("words")
    partner = _Partner()
    await partner.turn(tmp_path, talk=TALK.model_copy(update={"begins_later": True}))
    assert "You see its newest part." in partner.told


def test_a_summary_comes_before_the_texts() -> None:
    told = _texts(as_messages(TALK.model_copy(update={"summary": "Two questions."})))
    assert told == [
        ("person", f"{SUMMARY}\n\nTwo questions."),
        ("agent", TAKEN_IN),
        ("person", "One"),
        ("agent", "Answer"),
    ]


async def test_a_run_that_folds_ends_with_a_summary() -> None:
    asked: list[AgentInfo] = []

    def answer(_: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        asked.append(info)
        return ModelResponse([TextPart("Hello")])

    talk = TALK.model_copy(update={"folds_to_size": 4_000})
    agent = build_agent(_briefing(talk=talk), FunctionModel(answer))
    with pytest.raises(UnexpectedModelBehavior):
        await agent.run("Fold.", deps=NO_TREE)
    assert [tool.name for tool in asked[0].output_tools] == ["end_fold"]
    assert "The summary has at most 4000 characters." in (asked[0].instructions or "")


class Partner:
    """Stands in for the model of a chat over the whole system."""

    def __init__(self) -> None:
        self.asked: list[list[tuple[str, str]]] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        if [tool.name for tool in info.output_tools] == ["end_fold"]:
            call = ToolCallPart("end_fold", {"summary": "Long words."}, "fold")
            return ModelResponse([call])
        self.asked.append(_texts(messages))
        return ModelResponse([TextPart(self.asked[-1][-1][1].upper())])


async def test_a_person_talks_with_an_agent_until_the_talk_is_folded(
    api: httpx.AsyncClient, run_worker: Any, tmp_path: Path
) -> None:
    partner = Partner()
    long = ["a" * MAX_TEXT, "b" * MAX_TEXT]
    async with run_worker(partner, tmp_path):
        begun = await api.post("/api/chats", json={"text": long[0]})
        path = f"/api/chats/{begun.json()['id']}"

        async def runs(count: int) -> list[dict[str, Any]]:
            """Wait until so many runs have finished, and return them."""
            async with asyncio.timeout(60):
                while True:
                    found = (await api.get(path)).json()["runs"]
                    ended = [one for one in found if one["state"] == "finished"]
                    if len(ended) == count:
                        return list(found)
                    await asyncio.sleep(0.02)

        await runs(1)
        await api.post(f"{path}/runs", json={"text": long[1]})
        fold = (await runs(3))[-1]
        assert (fold["folds_to"], fold["conversation"]) == (1, "Long words.")
        await api.post(f"{path}/runs", json={"text": "And now?"})
        assert (await runs(4))[-1]["answer"] == "AND NOW?"
    first, second, third = partner.asked
    assert first == [("person", long[0])]
    assert second == [*first, ("agent", long[0].upper()), ("person", long[1])]
    assert third == [
        ("person", f"{SUMMARY}\n\nLong words."),
        ("agent", TAKEN_IN),
        ("person", long[1]),
        ("agent", long[1].upper()),
        ("person", "And now?"),
    ]
