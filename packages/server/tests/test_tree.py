"""An agent spawns others, waits, and goes on when all results are there."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest

from agent_xt_common.events import (
    AgentFailed,
    AgentFailedData,
    AgentFinished,
    AgentFinishedData,
    AgentWaits,
    AgentWaitsData,
    WaitingCall,
)
from agent_xt_common.messages import TurnOver
from agent_xt_common.texts import MAX_TEXT, cut_text
from agent_xt_common.tree import (
    Accepted,
    AnswerAgent,
    AskAbove,
    CallResults,
    NotAllowed,
    SpawnAgent,
)
from agent_xt_common.turns import BeginTurn, Briefing, NothingToDo, Task
from agent_xt_server.domain.events import Events
from agent_xt_server.domain.questions import NoQuestionError, Questions
from agent_xt_server.domain.reading import Agent, AgentState, RunState, StoredRuns
from agent_xt_server.domain.tasks import Tasks
from agent_xt_server.domain.tree import Tree
from agent_xt_server.domain.turns import Turns

Start = Callable[..., Awaitable[Task]]


class Family:
    """The agents of one run, moved by hand as their workers would."""

    def __init__(
        self,
        root: Task,
        turns: Turns,
        tree: Tree,
        questions: Questions,
        events: Events,
        tasks: Tasks,
        published: list[Task],
        reader: StoredRuns,
    ) -> None:
        self.root = root.agent_id
        self.run_id = root.run_id
        self._turns = turns
        self._tree = tree
        self._questions = questions
        self._events = events
        self._tasks = tasks
        self._published = published
        self._reader = reader
        self._turn: dict[UUID, int] = {}
        self._seq: dict[UUID, int] = {}

    async def begin(self, agent_id: UUID) -> Briefing | NothingToDo:
        """Begin a turn with the newest task of an agent."""
        await self._tasks.publish()
        task = [one for one in self._published if one.agent_id == agent_id][-1]
        briefing = await self._turns.begin(BeginTurn(id=uuid4(), task=task))
        if isinstance(briefing, Briefing):
            self._turn[agent_id] = briefing.turn
            self._seq[agent_id] = briefing.last_seq
        return briefing

    async def spawn(
        self, call_id: str, kind: str = "helper", by: UUID | None = None, **other: Any
    ) -> Accepted | NotAllowed | TurnOver:
        parent = by or self.root
        fields = self._call(parent, call_id, 2) | {
            "type": kind,
            "task": f"part {call_id}",
            "workflow": None,
        }
        return await self._tree.spawn(SpawnAgent(**fields | other))

    def _call(self, agent_id: UUID, call_id: str, step: int) -> dict[str, Any]:
        turn = self._turn[agent_id]
        return {"agent_id": agent_id, "turn": turn, "step": step, "call_id": call_id}

    async def ask(
        self,
        agent_id: UUID,
        question: str = "Why?",
        call_id: str = "ask",
        step: int = 2,
    ) -> Accepted | NotAllowed | TurnOver:
        call = self._call(agent_id, call_id, step)
        return await self._questions.ask(
            AskAbove(**call, question=question, tried="Nothing.")
        )

    async def answer(
        self,
        parent_id: UUID,
        child_id: UUID,
        answer: str = "So.",
        call_id: str = "answer",
    ) -> Accepted | NotAllowed | TurnOver:
        call = self._call(parent_id, call_id, 4)
        return await self._questions.answer(
            AnswerAgent(**call, child_id=child_id, answer=answer)
        )

    def _frame(self, agent_id: UUID) -> dict[str, Any]:
        self._seq[agent_id] += 1
        return {
            "id": uuid4(),
            "run_id": self.run_id,
            "agent_id": agent_id,
            "turn": self._turn[agent_id],
            "seq": self._seq[agent_id],
            "time": datetime.now(UTC),
        }

    async def wait(self, *call_ids: str, agent_id: UUID | None = None) -> None:
        calls = tuple(WaitingCall(call_id=one, tool="a_tool") for one in call_ids)
        frame = self._frame(agent_id or self.root)
        await self._events.take(AgentWaits(**frame, data=AgentWaitsData(calls=calls)))

    async def finish(self, agent_id: UUID, result: str = "done") -> None:
        data = AgentFinishedData(
            result=cut_text(result), requests=1, input_tokens=2, output_tokens=3
        )
        await self._events.take(AgentFinished(**self._frame(agent_id), data=data))

    async def fail(self, agent_id: UUID) -> None:
        data = AgentFailedData(error="Error", message=cut_text("broken"))
        await self._events.take(AgentFailed(**self._frame(agent_id), data=data))

    async def agents(self) -> list[Agent]:
        return await self._reader.agents(self.run_id)

    async def children(self) -> list[UUID]:
        return [one.id for one in await self.agents() if one.parent_id is not None]

    async def state(self, agent_id: UUID | None = None) -> AgentState:
        wanted = agent_id or self.root
        return next(one.state for one in await self.agents() if one.id == wanted)


@pytest.fixture
async def family(
    start: Start,
    turns: Turns,
    tree: Tree,
    questions: Questions,
    events: Events,
    tasks: Tasks,
    published: list[Task],
    stored_runs: StoredRuns,
) -> Family:
    family = Family(
        await start(), turns, tree, questions, events, tasks, published, stored_runs
    )
    await family.begin(family.root)
    return family


def _texts(briefing: Briefing | NothingToDo) -> dict[str, tuple[str, str]]:
    assert isinstance(briefing, Briefing)
    assert isinstance(briefing.results, CallResults)
    return {one.call_id: (one.outcome, one.text) for one in briefing.results.results}


async def test_a_parent_goes_on_when_every_child_has_ended(
    family: Family, stored_runs: StoredRuns
) -> None:
    assert await family.spawn("a") == Accepted()
    assert await family.spawn("b") == Accepted()
    first, second = await family.children()
    agents = await family.agents()
    assert [(one.parent_id, one.task) for one in agents[1:]] == [
        (family.root, "part a"),
        (family.root, "part b"),
    ]
    await family.wait("a", "b")
    await family.begin(first)
    await family.begin(second)
    await family.finish(first, "one")
    assert await family.state() == AgentState.WAITING
    await family.fail(second)
    assert await family.state() == AgentState.READY
    # The run follows its root alone.
    assert (await stored_runs.run(family.run_id)).state == RunState.RUNNING

    briefing = await family.begin(family.root)
    assert _texts(briefing) == {
        "a": ("finished", "one"),
        "b": ("failed", "Error: broken"),
    }
    assert isinstance(briefing, Briefing)
    assert (briefing.turn, briefing.went_on) == (2, "results")
    await family.finish(family.root)
    assert (await stored_runs.run(family.run_id)).state == RunState.FINISHED


async def test_a_child_can_end_before_its_parent_waits(family: Family) -> None:
    await family.spawn("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.finish(child)
    assert await family.state() == AgentState.WORKING
    await family.wait("a")
    assert await family.state() == AgentState.READY
    assert _texts(await family.begin(family.root)) == {"a": ("finished", "done")}


async def test_a_call_that_is_made_again_spawns_one_child(family: Family) -> None:
    await family.spawn("a")
    # Its worker was lost before the agent waited. The next one calls again.
    await family.begin(family.root)
    assert await family.spawn("a", turn=1) == TurnOver()
    assert await family.spawn("a") == Accepted()
    assert len(await family.children()) == 1
    # The same id in a later answer of the model is another call.
    assert await family.spawn("a", step=4) == Accepted()
    assert len(await family.children()) == 2


async def test_the_results_come_again_when_the_next_worker_is_lost(
    family: Family,
) -> None:
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.finish(child)
    first = await family.begin(family.root)
    second = await family.begin(family.root)
    assert _texts(first) == _texts(second)
    assert isinstance(second, Briefing)
    assert second.went_on == "worker_lost"


async def test_a_child_whose_workers_are_lost_gives_its_parent_a_failure(
    family: Family,
) -> None:
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    for _ in range(3):
        await family.begin(child)
    assert await family.begin(child) == NothingToDo()
    assert await family.state() == AgentState.READY
    ((outcome, text),) = _texts(await family.begin(family.root)).values()
    assert outcome == "failed"
    assert "never ended" in text


async def test_a_type_that_the_parent_may_not_spawn_is_refused(family: Family) -> None:
    answer = await family.spawn("a", "writer")
    assert isinstance(answer, NotAllowed)
    assert "Allowed: helper, reader." in answer.reason
    await family.spawn("b")
    (child,) = await family.children()
    await family.begin(child)
    answer = await family.spawn("c", by=child)
    assert isinstance(answer, NotAllowed)
    assert "Allowed: none." in answer.reason


async def test_a_child_leads_the_workflow_that_its_parent_names(
    family: Family,
) -> None:
    assert await family.spawn("a", "reader", workflow="read-twice") == Accepted()
    (child,) = await family.children()
    briefing = await family.begin(child)
    assert isinstance(briefing, Briefing)
    assert briefing.workflow is not None
    assert briefing.workflow.instructions == "Read everything twice."


@pytest.mark.parametrize(
    ("kind", "workflow", "reason"),
    [
        ("reader", "other", "There is no workflow other."),
        (
            "helper",
            "read-twice",
            "An agent of the type reader leads the workflow read-twice.",
        ),
    ],
)
async def test_a_workflow_that_does_not_fit_is_refused(
    kind: str, workflow: str, reason: str, family: Family
) -> None:
    answer = await family.spawn("a", kind, workflow=workflow)
    assert answer == NotAllowed(reason=reason)
    assert await family.children() == []


async def test_a_run_has_a_largest_number_of_agents(family: Family) -> None:
    for number in range(4):
        assert await family.spawn(str(number)) == Accepted()
    answer = await family.spawn("more")
    assert isinstance(answer, NotAllowed)
    assert "5 agents" in answer.reason
    # What was accepted stays so.
    assert await family.spawn("0") == Accepted()


async def test_a_tree_has_a_greatest_depth(family: Family) -> None:
    parent = family.root
    for _ in range(2):
        assert await family.spawn("a", "reader", by=parent) == Accepted()
        parent = (await family.children())[-1]
        await family.begin(parent)
    answer = await family.spawn("a", "reader", by=parent)
    assert isinstance(answer, NotAllowed)
    assert "greatest depth" in answer.reason


async def test_long_results_are_cut_and_say_so(family: Family) -> None:
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.finish(child, "a" * (MAX_TEXT + 1))
    ((_, text),) = _texts(await family.begin(family.root)).values()
    assert len(text) == MAX_TEXT
    assert text.endswith("[The end is missing. The text was too long.]")


async def test_an_agent_that_is_not_there_spawns_nothing(tree: Tree) -> None:
    request = SpawnAgent(
        agent_id=uuid4(),
        turn=1,
        step=1,
        call_id="a",
        type="helper",
        task="x",
        workflow=None,
    )
    assert await tree.spawn(request) == TurnOver()


QUESTION = "Why?\n\nTried so far:\nNothing."


async def _child_that_asks(family: Family) -> UUID:
    """Let a child ask its parent, and the parent go on with the question."""
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    await family.begin(child)
    assert await family.ask(child) == Accepted()
    await family.wait("ask", agent_id=child)
    return child


async def test_a_question_goes_to_the_parent_and_the_answer_back(
    family: Family,
) -> None:
    child = await _child_that_asks(family)
    assert _texts(await family.begin(family.root)) == {"a": ("asks", QUESTION)}
    assert await family.answer(family.root, child) == Accepted()
    assert await family.state(child) == AgentState.READY
    # The parent waits for what the child gives back next.
    await family.wait("answer")
    assert await family.state() == AgentState.WAITING
    assert _texts(await family.begin(child)) == {"ask": ("answered", "So.")}
    await family.finish(child, "one")
    assert _texts(await family.begin(family.root)) == {"answer": ("finished", "one")}


async def test_a_parent_hears_a_question_only_when_the_child_waits(
    family: Family,
) -> None:
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.ask(child)
    assert await family.state() == AgentState.WAITING
    # The same question again changes nothing, another one is refused.
    assert await family.ask(child) == Accepted()
    assert isinstance(await family.ask(child, call_id="more"), NotAllowed)
    await family.wait("ask", agent_id=child)
    assert await family.state() == AgentState.READY


async def test_a_child_is_answered_once(family: Family) -> None:
    child = await _child_that_asks(family)
    await family.begin(family.root)
    assert await family.answer(family.root, child) == Accepted()
    # The worker of the parent was lost. The next one makes the call again.
    await family.begin(family.root)
    assert await family.answer(family.root, child, "Other.") == Accepted()
    assert isinstance(
        await family.answer(family.root, child, call_id="more"), NotAllowed
    )
    assert _texts(await family.begin(child)) == {"ask": ("answered", "So.")}


async def test_an_agent_answers_only_its_own_child(family: Family) -> None:
    child = await _child_that_asks(family)
    await family.begin(family.root)
    for parent, asked in ((family.root, family.root), (family.root, uuid4())):
        assert isinstance(await family.answer(parent, asked), NotAllowed)
    await family.spawn("b", "reader", step=4)
    other = (await family.children())[-1]
    await family.begin(other)
    assert isinstance(await family.answer(other, child), NotAllowed)


async def test_a_person_answers_only_a_root(
    family: Family, questions: Questions
) -> None:
    child = await _child_that_asks(family)
    with pytest.raises(NoQuestionError):
        await questions.answer_as_person(child, "So.")
    await family.begin(family.root)
    await family.ask(family.root, step=4)
    await family.wait("ask")
    assert await family.state() == AgentState.WAITING
    await questions.answer_as_person(family.root, "So.")
    assert _texts(await family.begin(family.root)) == {"ask": ("answered", "So.")}


async def test_a_question_ends_with_its_agent(
    family: Family, questions: Questions
) -> None:
    await family.ask(family.root)
    await family.fail(family.root)
    assert (await family.agents())[0].question is None
    with pytest.raises(NoQuestionError):
        await questions.answer_as_person(family.root, "So.")
