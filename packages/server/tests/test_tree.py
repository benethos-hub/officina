"""An agent spawns others, waits, and goes on when all results are there."""

from __future__ import annotations

from dataclasses import replace
from typing import Any
from uuid import UUID, uuid4

import pytest
from sqlalchemy.exc import IntegrityError

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.tree import (
    Accepted,
    Answer,
    CallResults,
    NotAllowed,
    SpawnAgent,
)
from benethos_officina_common.messaging.turns import Briefing, NothingToDo
from benethos_officina_common.texts import MAX_TEXT
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.runs.reading import (
    AgentState,
    RunState,
    StoredRuns,
)
from benethos_officina_server.domain.tree.messages import MessageRefusedError, Messages
from benethos_officina_server.domain.tree.tree import Tree


def _texts(briefing: Briefing | NothingToDo) -> dict[str, tuple[str, str]]:
    assert isinstance(briefing, Briefing)
    assert isinstance(briefing.results, CallResults)
    return {one.call_id: (one.outcome, one.text) for one in briefing.results.results}


async def test_a_parent_goes_on_when_every_child_has_ended(
    family: Any, stored_runs: StoredRuns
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


async def test_a_child_can_end_before_its_parent_waits(family: Any) -> None:
    await family.spawn("a")
    (child,) = await family.children()
    await family.begin(child)
    await family.finish(child)
    assert await family.state() == AgentState.WORKING
    await family.wait("a")
    assert await family.state() == AgentState.READY
    assert _texts(await family.begin(family.root)) == {"a": ("finished", "done")}


async def test_a_call_that_is_made_again_spawns_one_child(family: Any) -> None:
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
    family: Any,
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
    family: Any,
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


async def test_a_type_that_the_parent_may_not_spawn_is_refused(family: Any) -> None:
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
    family: Any,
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
    kind: str, workflow: str, reason: str, family: Any
) -> None:
    answer = await family.spawn("a", kind, workflow=workflow)
    assert answer == NotAllowed(reason=reason)
    assert await family.children() == []


async def test_a_run_has_a_largest_number_of_agents(family: Any) -> None:
    for number in range(4):
        assert await family.spawn(str(number)) == Accepted()
    answer = await family.spawn("more")
    assert isinstance(answer, NotAllowed)
    assert "5 agents" in answer.reason
    # What was accepted stays so.
    assert await family.spawn("0") == Accepted()


async def test_a_tree_has_a_greatest_depth(family: Any) -> None:
    parent = family.root
    for _ in range(2):
        assert await family.spawn("a", "reader", by=parent) == Accepted()
        parent = (await family.children())[-1]
        await family.begin(parent)
    answer = await family.spawn("a", "reader", by=parent)
    assert isinstance(answer, NotAllowed)
    assert "greatest depth" in answer.reason


async def test_long_results_are_cut_and_say_so(family: Any) -> None:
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
        begins_from=None,
    )
    assert await tree.spawn(request) == TurnOver()


QUESTION = "Why?\n\nTried so far:\nNothing."


async def _child_that_asks(family: Any) -> UUID:
    """Let a child ask its parent, and the parent go on with the question."""
    await family.spawn("a")
    await family.wait("a")
    (child,) = await family.children()
    await family.begin(child)
    assert await family.ask(child) == Accepted()
    await family.wait("ask", agent_id=child)
    return child


async def test_a_question_goes_to_the_parent_and_the_answer_back(
    family: Any,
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


async def test_an_agent_asks_the_one_above_it_only_so_often(
    family: Any, messages: Messages
) -> None:
    child = await _child_that_asks(family)
    for number in range(1, 4):
        await family.begin(family.root)
        call_id = f"answer {number}"
        assert await family.answer(family.root, child, call_id=call_id) == Accepted()
        await family.wait(call_id)
        await family.begin(child)
        again = await family.ask(child, call_id=f"ask {number}")
        if number == 3:
            break
        assert again == Accepted()
        await family.wait(f"ask {number}", agent_id=child)
    assert isinstance(again, NotAllowed)
    assert again.reason.startswith("You have asked often enough.")
    # The same call that came before is no new question.
    assert await family.ask(child, call_id="ask 2") == Accepted()
    await family.finish(child, "one")

    # A person can answer the first agent more often.
    for number in range(4):
        await family.begin(family.root)
        assert await family.ask(family.root, call_id=f"why {number}") == Accepted()
        await family.wait(f"why {number}")
        await messages.send_as_person(Answer(to=family.root, text="So."))


async def test_the_database_keeps_one_open_question_of_an_agent(
    family: Any, database: Database
) -> None:
    await family.ask(family.root)
    async with database.transaction() as data:
        open_one = await data.calls.question_of(family.root)
    assert open_one is not None
    with pytest.raises(IntegrityError, match="calls_open_question_key"):
        async with database.transaction() as data:
            await data.calls.add(replace(open_one, call_id="more"))


async def test_a_parent_hears_a_question_only_when_the_child_waits(
    family: Any,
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


async def test_a_child_is_answered_once(family: Any) -> None:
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


async def test_an_agent_answers_only_its_own_child(family: Any) -> None:
    child = await _child_that_asks(family)
    await family.begin(family.root)
    for parent, asked in ((family.root, family.root), (family.root, uuid4())):
        assert isinstance(await family.answer(parent, asked), NotAllowed)
    await family.spawn("b", "reader", step=4)
    other = (await family.children())[-1]
    await family.begin(other)
    assert isinstance(await family.answer(other, child), NotAllowed)


async def test_a_person_answers_only_a_root(family: Any, messages: Messages) -> None:
    child = await _child_that_asks(family)
    with pytest.raises(MessageRefusedError):
        await messages.send_as_person(Answer(to=child, text="So."))
    await family.begin(family.root)
    await family.ask(family.root, step=4)
    await family.wait("ask")
    assert await family.state() == AgentState.WAITING
    await messages.send_as_person(Answer(to=family.root, text="So."))
    assert _texts(await family.begin(family.root)) == {"ask": ("answered", "So.")}


async def test_a_question_ends_with_its_agent(family: Any, messages: Messages) -> None:
    await family.ask(family.root)
    await family.fail(family.root)
    assert (await family.agents())[0].question is None
    with pytest.raises(MessageRefusedError):
        await messages.send_as_person(Answer(to=family.root, text="So."))
