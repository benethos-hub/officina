"""A turn begins once for each request, and the newest one counts."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messages import Refused, TurnOver
from benethos_officina_common.messaging.events import (
    AgentFailed,
    Event,
    FoundPage,
    WebSearched,
    WebSearchedData,
)
from benethos_officina_common.messaging.giving_back import EventsOnTheWay, GiveTurnBack
from benethos_officina_common.messaging.turns import (
    MAX_STEP,
    AddStep,
    BeginTurn,
    Briefing,
    FindPage,
    NothingToDo,
    PageLookedUp,
    ReadSteps,
    Step,
    StepsPage,
    StepStored,
    Task,
)
from benethos_officina_common.texts import cut_text
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.runs.reading import (
    AgentState,
    RunState,
    StoredRuns,
)
from benethos_officina_server.domain.turns import turns as module
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from given_messages import given

MakeEvent = Callable[..., Event]
Start = Callable[..., Awaitable[Task]]


def _begin(task: Task) -> BeginTurn:
    return BeginTurn(id=uuid4(), task=task)


def _add(agent_id: UUID, turn: int, number: int, message: bytes = b"text") -> AddStep:
    return given(
        AddStep,
        agent_id=agent_id,
        turn=turn,
        step=given(Step, number=number, message=message),
        takes=(),
    )


async def test_the_first_turn_brings_a_briefing(
    start: Start,
    turns: Turns,
    stored_runs: StoredRuns,
    catalog: Catalog,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(module, "day_in_words", lambda _: "Monday, 2026-12-28 (UTC)")
    task = await start("Read a file.")
    project_id = (await stored_runs.run(task.run_id)).project_id
    assert await turns.begin(_begin(task)) == given(
        Briefing,
        turn=1,
        went_on=None,
        type=catalog.root,
        task="Read a file.",
        today="Monday, 2026-12-28 (UTC)",
        project_id=project_id,
        instructions=None,
        record=None,
        thread_branch=None,
        lacks_repository=False,
        last_step=0,
        last_seq=0,
        confirm_within=30,
        max_requests=50,
        spawns=catalog.choices(("helper", "reader")),
        workflows=catalog.workflows_led_by(("reader",)),
        workflow=None,
        check=None,
        results=None,
        console=None,
        messages=(),
    )
    (agent,) = await stored_runs.agents(task.run_id)
    assert (agent.state, agent.turn, agent.turn_open) == (AgentState.WORKING, 1, True)
    assert (await stored_runs.run(task.run_id)).state == RunState.RUNNING


async def test_a_briefing_carries_the_check_of_the_type(
    start: Start, stored_runs: StoredRuns, turns: Turns, catalog: Catalog
) -> None:
    task = await start("Change a file.", "engineer")
    briefing = await turns.begin(_begin(task))
    assert isinstance(briefing, Briefing)
    assert briefing.check is not None
    assert briefing.check == catalog.check_of(briefing.type)
    # The agent keeps the check that it began with.
    (agent,) = await stored_runs.agents(task.run_id)
    assert agent.check == briefing.check


async def test_the_same_request_gives_the_same_turn(start: Start, turns: Turns) -> None:
    request = _begin(await start())
    assert await turns.begin(request) == await turns.begin(request)


async def test_a_turn_that_never_ended_is_followed_by_another(
    start: Start, turns: Turns, events: Events, make_event: MakeEvent
) -> None:
    task = await start()
    await turns.begin(_begin(task))
    await turns.add_step(_add(task.agent_id, 1, 1))
    await turns.add_step(_add(task.agent_id, 1, 2))
    await events.take(make_event(task.run_id, 1))
    briefing = await turns.begin(_begin(task))
    assert isinstance(briefing, Briefing)
    assert (briefing.turn, briefing.went_on) == (2, "worker_lost")
    assert (briefing.last_step, briefing.last_seq) == (2, 1)


async def test_three_lost_turns_fail_the_agent(
    start: Start,
    turns: Turns,
    events: Events,
    stored_runs: StoredRuns,
    make_event: MakeEvent,
) -> None:
    task = await start()
    for turn in (1, 2, 3):
        briefing = await turns.begin(_begin(task))
        assert isinstance(briefing, Briefing)
        assert briefing.turn == turn
        await events.take(make_event(task.run_id, turn, turn=turn))
    assert await turns.begin(_begin(task)) == NothingToDo()

    (agent,) = await stored_runs.agents(task.run_id)
    assert (agent.state, agent.turn_open) == (AgentState.FAILED, False)
    assert (await stored_runs.run(task.run_id)).state == RunState.FAILED
    last = (await stored_runs.events(task.run_id, after=0, limit=10))[-1].event
    assert isinstance(last, AgentFailed)
    assert (last.turn, last.seq, last.data.error) == (3, 4, "WorkerLost")
    assert await turns.add_step(_add(task.agent_id, 3, 1)) == TurnOver()


def _give_back(begin: BeginTurn) -> GiveTurnBack:
    return GiveTurnBack(agent_id=begin.task.agent_id, begun_by=begin.id)


async def test_turns_that_were_given_back_do_not_count_as_lost(
    start: Start, turns: Turns, stored_runs: StoredRuns
) -> None:
    task = await start()
    for turn in range(1, 6):
        request = _begin(task)
        briefing = await turns.begin(request)
        assert isinstance(briefing, Briefing)
        assert briefing.turn == turn
        assert briefing.went_on == (None if turn == 1 else "worker_stopped")
        assert await turns.give_back(_give_back(request)) == TurnOver()
        # The worker has let go of it.
        assert await turns.add_step(_add(task.agent_id, turn, 1)) == TurnOver()
        (agent,) = await stored_runs.agents(task.run_id)
        assert (agent.state, agent.turn_open) == (AgentState.READY, False)
    assert (await stored_runs.run(task.run_id)).state == RunState.RUNNING


async def test_a_turn_that_was_given_back_leaves_the_lost_ones_counted(
    start: Start, turns: Turns
) -> None:
    task = await start()
    await turns.begin(_begin(task))
    await turns.begin(_begin(task))
    third = _begin(task)
    await turns.begin(third)
    await turns.give_back(_give_back(third))
    fourth = await turns.begin(_begin(task))
    assert isinstance(fourth, Briefing)
    assert fourth.went_on == "worker_stopped"
    # The fourth turn is the third one that was lost.
    assert await turns.begin(_begin(task)) == NothingToDo()


async def test_a_turn_stays_open_until_its_last_event_is_read(
    start: Start,
    turns: Turns,
    events: Events,
    stored_runs: StoredRuns,
    make_event: MakeEvent,
) -> None:
    task = await start()
    old, begin = _begin(task), _begin(task)
    await turns.begin(old)
    await turns.begin(begin)
    request = _give_back(begin).model_copy(update={"last_seq": 2})
    # The turn of the other worker is over, whatever it waits for.
    late = _give_back(old).model_copy(update={"last_seq": 9})
    assert await turns.give_back(late) == TurnOver()
    for seq, kind in ((1, "agent_started"), (2, "model_requested")):
        assert await turns.give_back(request) == EventsOnTheWay()
        (agent,) = await stored_runs.agents(task.run_id)
        assert (agent.state, agent.turn_open) == (AgentState.WORKING, True)
        await events.take(make_event(task.run_id, seq, kind, turn=2))
    # The same request again gives the same answer once the turn is over.
    for _ in range(2):
        assert await turns.give_back(request) == TurnOver()
    (agent,) = await stored_runs.agents(task.run_id)
    assert (agent.state, agent.turn_open) == (AgentState.READY, False)


async def test_only_the_open_turn_of_the_same_worker_is_given_back(
    start: Start,
    turns: Turns,
    events: Events,
    stored_runs: StoredRuns,
    make_event: MakeEvent,
) -> None:
    task = await start()
    old, new = _begin(task), _begin(task)
    await turns.begin(old)
    await turns.begin(new)
    assert await turns.give_back(_give_back(old)) == TurnOver()
    unknown = GiveTurnBack(agent_id=uuid4(), begun_by=new.id)
    assert await turns.give_back(unknown) == TurnOver()
    (agent,) = await stored_runs.agents(task.run_id)
    assert (agent.state, agent.turn_open) == (AgentState.WORKING, True)

    await events.take(make_event(task.run_id, 1, "agent_finished", turn=2))
    await turns.give_back(_give_back(new))
    (agent,) = await stored_runs.agents(task.run_id)
    assert agent.state == AgentState.FINISHED


@pytest.mark.parametrize("end", ["agent_finished", "agent_failed"])
async def test_an_agent_at_its_end_gets_no_turn(
    end: str, start: Start, turns: Turns, events: Events, make_event: MakeEvent
) -> None:
    task = await start()
    request = _begin(task)
    await turns.begin(request)
    await events.take(make_event(task.run_id, 1, end))
    # Neither the task that comes again nor a request that is repeated.
    assert await turns.begin(_begin(task)) == NothingToDo()
    assert await turns.begin(request) == NothingToDo()


async def test_a_task_that_is_not_stored_begins_nothing(
    start: Start, turns: Turns, stored_runs: StoredRuns
) -> None:
    task, other = await start(), await start()
    for wrong in (
        {"id": uuid4()},
        {"id": other.id},
        {"run_id": other.run_id},
        {"agent_id": uuid4()},
        {"run_id": uuid4()},
    ):
        request = _begin(task.model_copy(update=wrong))
        assert await turns.begin(request) == NothingToDo()
    (agent,) = await stored_runs.agents(task.run_id)
    assert agent.turn == 0


async def test_a_step_is_stored_once_and_in_order(start: Start, turns: Turns) -> None:
    task = await start()
    assert await turns.add_step(_add(task.agent_id, 1, 1)) == TurnOver()
    await turns.begin(_begin(task))
    first = _add(task.agent_id, 1, 1, b"\x00first")
    assert await turns.add_step(first) == given(StepStored, messages=())
    assert await turns.add_step(first) == given(StepStored, messages=())
    for wrong in (
        _add(task.agent_id, 1, 1, b"other"),
        _add(task.agent_id, 1, 3),
    ):
        assert isinstance(await turns.add_step(wrong), Refused)
    assert await turns.add_step(_add(uuid4(), 1, 1)) == TurnOver()
    page = await turns.read_steps(ReadSteps(agent_id=task.agent_id, after=0))
    assert page == StepsPage(steps=(first.step,))


async def test_a_step_keeps_what_it_is(start: Start, turns: Turns) -> None:
    task = await start()
    await turns.begin(_begin(task))
    steps = (
        given(Step, number=1, message=b"a"),
        Step(number=2, sort="compaction", message=b"b"),
        Step(number=3, sort="mark", message=b"c"),
    )
    for step in steps:
        request = given(AddStep, agent_id=task.agent_id, turn=1, step=step, takes=())
        assert await turns.add_step(request) == given(StepStored, messages=())
        assert await turns.add_step(request) == given(StepStored, messages=())
    page = await turns.read_steps(ReadSteps(agent_id=task.agent_id, after=0))
    assert page == StepsPage(steps=steps)


async def test_a_worker_that_was_cut_off_stores_no_step(
    start: Start, turns: Turns
) -> None:
    task = await start()
    await turns.begin(_begin(task))
    await turns.add_step(_add(task.agent_id, 1, 1))
    await turns.begin(_begin(task))
    assert await turns.add_step(_add(task.agent_id, 1, 2)) == TurnOver()
    # The number and the content are those of a stored step, the turn is not.
    assert isinstance(await turns.add_step(_add(task.agent_id, 2, 1)), Refused)
    assert await turns.add_step(_add(task.agent_id, 2, 2)) == given(
        StepStored, messages=()
    )


async def test_steps_are_read_in_pages_that_a_message_can_hold(
    start: Start, turns: Turns
) -> None:
    task = await start()
    await turns.begin(_begin(task))
    sizes = [MAX_STEP, MAX_STEP // 2, MAX_STEP // 2, 1]
    for number, size in enumerate(sizes, 1):
        await turns.add_step(_add(task.agent_id, 1, number, b"a" * size))
    pages: list[list[int]] = []
    after = 0
    while True:
        page = await turns.read_steps(ReadSteps(agent_id=task.agent_id, after=after))
        if not page.steps:
            break
        assert sum(len(step.message) for step in page.steps) <= MAX_STEP
        pages.append([step.number for step in page.steps])
        after = page.steps[-1].number
    assert pages == [[1], [2, 3], [4]]


async def test_a_page_counts_as_found_for_every_agent_of_its_run(
    start: Start, turns: Turns, events: Events
) -> None:
    address = "https://pages.example/one"
    task, other = await start(), await start()
    for one in (task, other):
        await turns.begin(_begin(one))
    ask = FindPage(agent_id=task.agent_id, turn=1, address=address)
    assert await turns.find_page(ask) == PageLookedUp(found=False)
    pages = (FoundPage(title="One", address=f"{address}#part"),)
    await events.take(
        WebSearched(
            id=uuid4(),
            run_id=task.run_id,
            agent_id=task.agent_id,
            turn=1,
            seq=1,
            time=datetime.now(UTC),
            data=WebSearchedData(
                call_id="1",
                question=cut_text("Which one?"),
                queries=(),
                pages=pages,
                input_tokens=0,
                output_tokens=0,
            ),
        )
    )
    assert await turns.find_page(ask) == PageLookedUp(found=True)
    # Another page, another run and a turn that is over.
    beside = ask.model_copy(update={"address": f"{address}/more"})
    assert await turns.find_page(beside) == PageLookedUp(found=False)
    foreign = FindPage(agent_id=other.agent_id, turn=1, address=address)
    assert await turns.find_page(foreign) == PageLookedUp(found=False)
    over = ask.model_copy(update={"turn": 2})
    assert await turns.find_page(over) == TurnOver()


async def test_an_agent_that_marks_points_is_told_the_kinds(
    start: Start, turns: Turns, catalog: Catalog
) -> None:
    root = catalog.root
    catalog._types[root.name] = root.model_copy(update={"tools": ("mark_point",)})
    briefing = await turns.begin(_begin(await start("Read a file.")))
    assert isinstance(briefing, Briefing)
    kinds = ("decision", "fact", "convention", "warning", "finding")
    assert briefing.point_kinds == kinds
