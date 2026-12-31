"""Begin the turns of the agents and keep their steps."""

from __future__ import annotations

from collections.abc import Collection
from contextlib import suppress
from dataclasses import replace
from datetime import UTC, datetime
from urllib.parse import urldefrag
from uuid import uuid4

from benethos_officina_common.messages import Refused, TurnOver
from benethos_officina_common.messaging.beginnings import BeginAnew, NewBeginning
from benethos_officina_common.messaging.events import AgentFailed, AgentFailedData
from benethos_officina_common.messaging.giving_back import EventsOnTheWay, GiveTurnBack
from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.tree import CallResult, CallResults
from benethos_officina_common.messaging.turns import (
    MAX_STEP,
    AddStep,
    BeginTurn,
    Briefing,
    FindPage,
    NothingToDo,
    PageLookedUp,
    PersonMessage,
    ReadSteps,
    StartFound,
    StartKept,
    StepsPage,
    StepStored,
    Task,
)
from benethos_officina_common.states import AgentState, RunPurpose
from benethos_officina_common.texts import MAX_MESSAGE, MAX_NAMES, cut_text
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.talk import talk_before
from benethos_officina_server.domain.console.briefing import console_briefing
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.copies import files_folder_of, source_of
from benethos_officina_server.domain.memory.by_subject import given_from_memory
from benethos_officina_server.domain.memory.from_below import handed_up
from benethos_officina_server.domain.memory.wording import write_handed_up
from benethos_officina_server.domain.projects.record import record_for
from benethos_officina_server.domain.runs.closing import close_again
from benethos_officina_server.domain.runs.given_files import files_of_task
from benethos_officina_server.domain.runs.line import Effect, pass_on
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.requesting import request_for_run
from benethos_officina_server.domain.runs.states import (
    MAX_LOST_TURNS,
    given_back,
    is_at_end,
    set_state_of_run,
)
from benethos_officina_server.domain.skills import in_a_list
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.texts import shortened
from benethos_officina_server.domain.turns.beginning import new_beginning
from benethos_officina_server.domain.turns.day import day_in_words
from benethos_officina_server.domain.turns.events import store_event
from benethos_officina_server.domain.turns.skills import skills_for
from benethos_officina_server.shared.memory import KINDS_IN_USE
from benethos_officina_server.shared.records import Agent, Run, StoredCall

# The most steps in one answer. Each adds a little to the size of its message.
_PAGE = 500
# The most characters that the results in one briefing have together. One
# character takes up to 6 bytes in a message, and NATS carries 1 MiB.
_RESULTS_SIZE = 80_000
# The most characters of the points that one child hands up. They get no more than half
# as much together as the results.
_POINTS_SIZE = 8_000


class Turns:
    """Answers what a worker asks in a turn.

    ``confirm_within`` is the time in seconds after which a task that is not
    reported as in progress goes to another worker. ``max_requests`` is the
    most requests to a model in one turn. ``summaries`` is how long the texts can be
    that a coordinator leaves for its later runs. ``point_kinds`` are the kinds of
    points that an agent can mark.
    """

    def __init__(
        self,
        database: Database,
        live: Live,
        tasks: Tasks,
        catalog: Catalog,
        *,
        confirm_within: float,
        max_requests: int,
        summaries: SummarySizes,
        point_kinds: Collection[PointKind] = KINDS_IN_USE,
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog
        self._confirm_within = confirm_within
        self._max_requests = max_requests
        self._summaries = summaries
        # A note has a request of its own.
        self._point_kinds = tuple(one for one in point_kinds if one != PointKind.NOTE)

    async def begin(self, request: BeginTurn) -> Briefing | NothingToDo:
        """Begin the next turn of an agent, when its task still needs one.

        The same request gives the same turn again. An error that keeps the turn from
        beginning is counted and raised. The worker asks again, and at the limit the
        agent has failed.
        """
        try:
            answer, effect = await self._begin(request)
        except Exception as error:
            # Without the database nothing is counted, and the first error says more.
            with suppress(Exception):
                await self._count_not_begun(request.task, type(error).__name__)
            raise
        if effect is not None:
            await pass_on(effect, request.task.run_id, self._tasks, self._live)
        return answer

    async def _begin(
        self, request: BeginTurn
    ) -> tuple[Briefing | NothingToDo, Effect | None]:
        async with self._database.transaction() as data:
            found = await _needs_turn(data, request.task)
            if found is None:
                added = await _close_again(data, request.task)
                return NothingToDo(), Effect(task_added=True) if added else None
            run, agent = found
            if agent.turn_open and agent.turn_request == request.id:
                return await self._briefing(data, run, agent), None
            if agent.turn_open:
                # It belongs to a worker that is gone.
                agent = replace(
                    agent, lost_turns=agent.lost_turns + 1, went_on="worker_lost"
                )
            answer: Briefing | NothingToDo
            if agent.lost_turns >= MAX_LOST_TURNS:
                why = f"{MAX_LOST_TURNS} turns in a row began and never ended."
                effect = await _fail(data, self._catalog, run, agent, "WorkerLost", why)
                answer = NothingToDo()
            else:
                agent = replace(
                    agent,
                    state=AgentState.WORKING,
                    turn=agent.turn + 1,
                    turn_open=True,
                    turn_request=request.id,
                )
                await data.agents.change(agent)
                effect = await set_state_of_run(data, self._catalog, run, agent)
                answer = await self._briefing(data, run, agent)
        return answer, effect

    async def _count_not_begun(self, task: Task, error: str) -> None:
        """Count a turn that the server could not begin like one that was lost.

        At the limit the agent fails. Without that its run would wait for good, and
        nobody would learn why.
        """
        async with self._database.transaction() as data:
            found = await _needs_turn(data, task)
            if found is None:
                return
            run, agent = found
            agent = replace(agent, lost_turns=agent.lost_turns + 1)
            if agent.lost_turns < MAX_LOST_TURNS:
                await data.agents.change(agent)
                return
            if not agent.turn_open:
                agent = replace(agent, turn=agent.turn + 1, turn_open=True)
            why = (
                f"The server could not begin the turn, because of an error of its own:"
                f" {error}. The log of the server says where it happened."
            )
            effect = await _fail(data, self._catalog, run, agent, "TurnNotBegun", why)
        await pass_on(effect, run.id, self._tasks, self._live)

    async def give_back(self, request: GiveTurnBack) -> TurnOver | EventsOnTheWay:
        """End the turn of a worker that is stopped. It does not count as lost.

        The task stays, and its next turn goes on after the last stored step. The turn
        stays open while the last event that the worker names is still on its way. An
        event that comes after the end of its turn is dropped.
        """
        async with self._database.transaction() as data:
            run_id = await data.agents.run_of(request.agent_id)
            if run_id is None:
                return TurnOver()
            await data.runs.lock(run_id)
            agent = await data.agents.lock(request.agent_id)
            if agent is None or not agent.turn_open:
                return TurnOver()
            if agent.turn_request != request.begun_by:
                return TurnOver()
            if request.last_seq is not None:
                read = await data.events.last_number(run_id, agent.id)
                if read < request.last_seq:
                    return EventsOnTheWay()
            await data.agents.change(given_back(agent))
        await self._live.tell(run_id, run_changed=False)
        return TurnOver()

    async def start_found(self, request: StartFound) -> StartKept | TurnOver:
        """Keep where a run starts. The first worker that says so sets it."""
        async with self._database.transaction() as data:
            run_id = await data.agents.run_of(request.agent_id)
            run = None if run_id is None else await data.runs.lock(run_id)
            agent = await data.agents.lock(request.agent_id)
            if run is None or agent is None:
                return TurnOver()
            if request.turn != agent.turn or not agent.turn_open:
                return TurnOver()
            if run.start_commit is not None:
                return StartKept(commit=run.start_commit)
            await data.runs.set_start(
                run.id, request.branch, request.commit, request.remote
            )
        await self._live.tell(run.id, run_changed=True)
        return StartKept(commit=request.commit)

    async def add_step(self, request: AddStep) -> StepStored | TurnOver | Refused:
        """Store the next step of the newest turn of an agent.

        A step that is stored already is confirmed again. The answer brings what
        a person wrote to the agent, until a step holds it.
        """
        step = request.step
        async with self._database.transaction() as data:
            agent = await data.agents.lock(request.agent_id)
            if agent is None or request.turn != agent.turn or not agent.turn_open:
                return TurnOver()
            known = await data.steps.one(agent.id, step.number)
            if known == (request.turn, step):
                return await _stored(data, agent)
            if step.number != await data.steps.last_number(agent.id) + 1:
                return Refused(reason="The step does not follow the last stored one.")
            await data.steps.add(agent.id, agent.turn, step)
            await data.person_messages.end(agent.id, request.takes, "taken")
            after = _with_wish(agent, request)
            if after != agent:
                agent = after
                await data.agents.change(agent)
            return await _stored(data, agent)

    async def read_steps(self, request: ReadSteps) -> StepsPage:
        """Return the steps after a number, as many as one message holds."""
        async with self._database.transaction() as data:
            steps = await data.steps.after(
                request.agent_id, request.after, limit=_PAGE, max_bytes=MAX_STEP
            )
        return StepsPage(steps=tuple(steps))

    async def begin_anew(self, request: BeginAnew) -> NewBeginning | TurnOver:
        """Say what an agent begins with now that compacts its history."""
        async with self._database.transaction() as data:
            run_id = await data.agents.run_of(request.agent_id)
            run = None if run_id is None else await data.runs.lock(run_id)
            agent = await data.agents.lock(request.agent_id)
            if run is None or agent is None:
                return TurnOver()
            if request.turn != agent.turn or not agent.turn_open:
                return TurnOver()
            return await new_beginning(data, run, agent, self._summaries)

    async def find_page(self, request: FindPage) -> PageLookedUp | TurnOver:
        """Say whether a search of any agent of the run returned a page.

        In a chat a search of any of its runs counts.
        """
        async with self._database.transaction() as data:
            agent = await data.agents.lock(request.agent_id)
            if agent is None or request.turn != agent.turn or not agent.turn_open:
                return TurnOver()
            found = await data.events.pages_found(agent.run_id)
        return PageLookedUp(
            found=request.address in {urldefrag(address).url for address in found}
        )

    async def _briefing(self, data: Transaction, run: Run, agent: Agent) -> Briefing:
        project = await data.projects.of_run(run.id)
        is_first = agent.parent_id is None
        source = await source_of(data, run.id)
        last_step = await data.steps.last_number(agent.id)
        console = await console_briefing(
            data, run, agent, self._summaries, begins=last_step == 0
        )
        skills = skills_for(self._catalog, agent, project)
        for_all = await data.settings_for_all.read()
        language = for_all.answer_language if agent.type.talks_to_person else None
        # What the agent begins with is a part of its first step.
        begins = last_step == 0 and not (console and console.folds)
        talk = await talk_before(data, run, self._summaries.chat) if is_first else None
        # In a chat it stands beside the task, and so in no step.
        tells_day = begins or talk is not None
        today = day_in_words(datetime.now(UTC).astimezone()) if tells_day else None
        marks = "mark_point" in agent.type.tools
        from_the_memory = await given_from_memory(data, run, agent) if begins else None
        place = agent.workplace
        # Work that does not count never comes into the branch of the thread.
        counts = place is None or place.keeps_work
        return Briefing.model_validate(
            {
                "turn": agent.turn,
                "went_on": agent.went_on,
                "type": agent.type,
                "system": self._catalog.system,
                "memory": self._catalog.memory_text(agent.type),
                "point_kinds": self._point_kinds if marks else (),
                "task": agent.task,
                "files": await files_of_task(data, run) if begins and is_first else (),
                "today": today,
                "from_memory": from_the_memory,
                "project_id": project and project.id,
                "instructions": (project and project.instructions) or None,
                "writing_rules": for_all.writing_rules or None,
                "own_text": await _own_text(data, run),
                "answer_language": language or None,
                "record": await record_for(data, project, run) if is_first else None,
                "thread_branch": source.thread_branch if source and counts else None,
                "lacks_repository": project is not None and project.repository is None,
                "largest_file": source and source.largest_file,
                "files_folder": project and files_folder_of(project),
                "last_step": last_step,
                "newest_mark": await data.steps.newest_mark(agent.id),
                "last_seq": await data.events.last_number(agent.run_id, agent.id),
                "confirm_within": self._confirm_within,
                "max_requests": self._max_requests,
                "spawns": self._catalog.choices(agent.type.spawns),
                "skills": () if run.folds_to is not None else in_a_list(skills),
                "workflows": self._catalog.workflows_led_by(agent.type.spawns),
                "workflow": agent.workflow,
                "check": agent.check,
                "results": await _results(data, agent),
                "console": console,
                "talk": talk,
                "request_to_merge": (
                    await request_for_run(data, project, run) if is_first else None
                ),
                "ends": run.purpose.value if is_first and run.purpose else None,
                "messages": await _waiting(data, agent),
                "wish": agent.wish,
            }
        )


async def _own_text(data: Transaction, run: Run) -> str | None:
    """Return what the user who started a run wrote for the own agents."""
    # What the agent of a request to merge writes leaves the system.
    if run.entered_by_id is None or run.purpose == RunPurpose.REQUEST_TO_MERGE:
        return None
    return (await data.users.text_of(run.entered_by_id) or "").strip() or None


def _with_wish(agent: Agent, request: AddStep) -> Agent:
    """Return an agent whose compaction began or ended with a step.

    A wish that came meanwhile has not begun and stays.
    """
    if request.step.sort == "mark" and agent.wish_begun:
        return replace(agent, wish=None, wish_begun=False)
    if agent.wish is not None and request.meets == agent.wish.id:
        return replace(agent, wish_begun=True)
    return agent


async def _stored(data: Transaction, agent: Agent) -> StepStored:
    """Confirm a step, and bring what waits for the agent."""
    return StepStored(
        messages=await _waiting(data, agent),
        # The worker that began to meet it knows it.
        wish=None if agent.wish_begun else agent.wish,
    )


async def _waiting(data: Transaction, agent: Agent) -> tuple[PersonMessage, ...]:
    """Return what persons wrote to an agent and no step of it holds yet.

    The oldest come first, as many as fit into one answer. The others follow with
    the answer to the step that holds these.
    """
    messages: list[PersonMessage] = []
    size = 0
    for one in await data.person_messages.waiting(agent.id, MAX_NAMES):
        size += len(one.text)
        if messages and size > MAX_MESSAGE:
            break
        messages.append(one)
    return tuple(messages)


async def _results(data: Transaction, agent: Agent) -> CallResults | None:
    """Return the results of the calls of one answer, once all are there."""
    calls = await data.calls.newest(agent.id)
    results = []
    for call in calls:
        if call.outcome is None:
            return None
        # A long result of each of many children is more than NATS carries.
        text = shortened(call.result or "", _RESULTS_SIZE // len(calls))
        results.append(
            CallResult.model_validate(
                {
                    "call_id": call.call_id,
                    "outcome": call.outcome,
                    "agent_id": call.child_id,
                    "text": text,
                    "points": await _points(data, agent, call, len(calls)),
                }
            )
        )
    if not results:
        return None
    return CallResults(step=calls[0].step, results=tuple(results))


async def _points(
    data: Transaction, agent: Agent, call: StoredCall, calls: int
) -> str | None:
    """Write what a child that ended hands up beside its answer."""
    if call.outcome not in {"finished", "failed"} or agent.type.memory == "none":
        return None
    points = [] if call.child_id is None else await handed_up(data, call.child_id)
    return write_handed_up(points, min(_POINTS_SIZE, _RESULTS_SIZE // 2 // calls))


async def _close_again(data: Transaction, task: Task) -> bool:
    """Do as ``close_again`` says for a task that needs no turn any more."""
    stored = await data.tasks.one(task.id)
    if stored is None or (stored.run_id, stored.agent_id) != (
        task.run_id,
        task.agent_id,
    ):
        return False
    run = await data.runs.lock(task.run_id)
    agent = await data.agents.lock(task.agent_id)
    return run is not None and agent is not None and await close_again(data, run, agent)


async def _needs_turn(data: Transaction, task: Task) -> tuple[Run, Agent] | None:
    """Lock the run and the agent of a task, when the task still needs a turn."""
    run = await data.runs.lock(task.run_id)
    agent = await data.agents.lock(task.agent_id)
    stored = await data.tasks.one(task.id)
    if run is None or agent is None or stored is None:
        return None
    if (stored.run_id, stored.agent_id) != (run.id, agent.id):
        return None
    if stored.ended or is_at_end(agent):
        return None
    return run, agent


async def _fail(
    data: Transaction, catalog: Catalog, run: Run, agent: Agent, error: str, why: str
) -> Effect:
    """Let an agent fail whose turns do not begin or do not end, again and again."""
    seq = await data.events.last_number(run.id, agent.id) + 1
    failed = AgentFailed(
        id=uuid4(),
        run_id=run.id,
        agent_id=agent.id,
        turn=agent.turn,
        seq=seq,
        time=datetime.now(UTC),
        data=AgentFailedData(
            error=error,
            message=cut_text(why),
        ),
    )
    return await store_event(data, catalog, run, agent, failed)
