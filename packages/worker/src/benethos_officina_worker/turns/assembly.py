"""Put together what an agent works with in one turn, and let it work."""

from __future__ import annotations

from collections.abc import Callable
from dataclasses import KW_ONLY, dataclass
from uuid import UUID

from pydantic_ai.models import Model

from benethos_officina_common.messaging.turns import (
    AddStep,
    Briefing,
    FindPage,
    ReadSteps,
    StartFound,
    Step,
    StepStored,
    Task,
)
from benethos_officina_worker.connection.opening import WorkerConnection
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Start
from benethos_officina_worker.copies.sources import Sources
from benethos_officina_worker.reading.reader import Reader
from benethos_officina_worker.shared.contents import Contents
from benethos_officina_worker.shared.errors import ServerConnectionError
from benethos_officina_worker.shared.folders import Folders
from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.tools.calls import Tree
from benethos_officina_worker.turns.agent import RunnableAgent, build_agent
from benethos_officina_worker.turns.attachments import AttachmentsOfAgent
from benethos_officina_worker.turns.beginning import beginning_for
from benethos_officina_worker.turns.commands import commands_for
from benethos_officina_worker.turns.conversation import Conversation, Messages
from benethos_officina_worker.turns.files import files_for
from benethos_officina_worker.turns.remote import SignIns, remote_for
from benethos_officina_worker.turns.repeating import BRIEFLY, Repeated
from benethos_officina_worker.turns.reporting import Reporter
from benethos_officina_worker.turns.requests_to_merge import request_for
from benethos_officina_worker.turns.signs import Signs, Watched
from benethos_officina_worker.turns.skills import skills_for
from benethos_officina_worker.turns.sources import SourcesOfAgent
from benethos_officina_worker.turns.turn import work_turn
from benethos_officina_worker.turns.web import WebOfAgent
from benethos_officina_worker.turns.workplace import (
    Making,
    PlaceOfAgent,
    WorkplaceOfAgent,
)


@dataclass(frozen=True)
class Means:
    """What a worker has for every turn, whoever the agent is."""

    connection: WorkerConnection
    # Returns the model behind a logical name, for requests with the given marks.
    model_for: Callable[[str, Marks], Model]
    copies: Copies
    # The same for the model that searches the web.
    searcher: Callable[[Marks], Model] | None
    _: KW_ONLY
    sources: Sources
    # What was found out about the image and about a file counts for all agents.
    contents: Contents | None
    reader: Reader | None
    sign_interval: float
    repeat_within: float


class TurnRequests:
    """What is asked of the server for one turn of an agent."""

    def __init__(self, connection: WorkerConnection, agent_id: UUID, turn: int) -> None:
        self._connection = connection
        self._agent_id = agent_id
        self._turn = turn

    async def store(
        self, step: Step, takes: Messages, meets: UUID | None
    ) -> StepStored:
        """Store a step with the messages that it takes."""
        return await self._connection.add_step(
            AddStep(
                agent_id=self._agent_id,
                turn=self._turn,
                step=step,
                takes=tuple(one.id for one in takes),
                meets=meets,
            )
        )

    async def keep_start(self, start: Start) -> str:
        """Tell where the run starts, and return the commit that is kept."""
        return await self._connection.start_found(
            StartFound(
                agent_id=self._agent_id,
                turn=self._turn,
                branch=start.branch,
                commit=start.commit,
                remote=start.remote,
            )
        )

    async def find_page(self, address: str) -> bool:
        """Ask whether a search of the run returned a page."""
        return await self._connection.find_page(
            FindPage(agent_id=self._agent_id, turn=self._turn, address=address)
        )


async def work_on(
    means: Means, task: Task, briefing: Briefing, reporter: Reporter, making: Making
) -> None:
    """Let the agent of a task work until its turn ends.

    ``making`` shows whether its place is still being made.
    """
    marks = Marks(task.run_id, task.agent_id, briefing.project_id)
    asks = TurnRequests(means.connection, task.agent_id, briefing.turn)
    signs = Signs(
        task.run_id,
        task.agent_id,
        briefing.turn,
        means.connection.show_sign,
        means.sign_interval,
    )
    conversation = Conversation(
        await _stored_steps(means.connection, task, briefing),
        asks.store,
        briefing.messages,
        briefing.wish,
    )
    attachments = AttachmentsOfAgent(briefing, means.connection, task.agent_id)
    briefing, place = await _place_for(
        means, task, briefing, marks, asks, attachments, reporter, making
    )

    def build(briefing: Briefing) -> RunnableAgent:
        asked = Watched(means.model_for(briefing.type.model, marks), signs)
        model = Repeated(asked, means.repeat_within, at_most=briefing.repeat_within)
        counts = task.workplace is None or task.workplace.keeps_work
        return build_agent(briefing, model, work_counts=counts)

    told = await attachments.told()
    begin_anew = beginning_for(briefing, means.connection, task.agent_id, attachments)
    await work_turn(build, briefing, conversation, place, reporter, told, begin_anew)


async def _place_for(
    means: Means,
    task: Task,
    briefing: Briefing,
    marks: Marks,
    asks: TurnRequests,
    attachments: AttachmentsOfAgent,
    reporter: Reporter,
    making: Making,
) -> tuple[Briefing, PlaceOfAgent]:
    """Return where the agent works, and its briefing.

    An agent that writes a request to merge gets another briefing.
    """
    connection, agent_id = means.connection, task.agent_id
    copies = means.copies.made_from(task.source)
    sign_ins = SignIns(connection, agent_id, briefing.turn)
    remote = remote_for(
        briefing, task.source, copies, task.workplace, sign_ins, reporter
    )
    request = request_for(briefing, remote)
    if request is not None:
        briefing = await request.begin(briefing)
    commands = commands_for(
        briefing,
        copies,
        task.workplace,
        lambda name: _asked_briefly(means, means.model_for(name, marks)),
        reporter,
        remote,
    )
    # What the image of the sandbox holds is of no use to an agent without commands.
    contents = None if commands is None else means.contents
    place = PlaceOfAgent(
        copies,
        task.run_id,
        Tree(connection, agent_id, briefing.turn),
        workplace=_workplace_of(task, briefing),
        commands=commands,
        keep_start=asks.keep_start,
        web=_web_for(means, marks, asks, attachments, reporter),
        papers=None if briefing.console is None else briefing.console.papers,
        sign_ins=sign_ins,
        remote=remote,
        files=files_for(briefing, connection, agent_id),
        folders=_folders_for(means, briefing, attachments),
        skills=skills_for(briefing, connection, agent_id, reporter, contents),
        reader=means.reader,
        ask_to_merge=None if request is None else request.open,
        making=making,
    )
    return briefing, place


def _workplace_of(task: Task, briefing: Briefing) -> WorkplaceOfAgent | None:
    if task.workplace is None:
        return None
    own = task.workplace.owner == task.agent_id
    return WorkplaceOfAgent(
        task.workplace,
        own=own,
        new=briefing.last_step == 0,
        broken_off=briefing.went_on in {"worker_lost", "worker_stopped"},
        # The agent above hears this id with the result.
        temp_folder=None if own else f"agent-{task.agent_id.hex[:8]}",
    )


def _asked_briefly(means: Means, model: Model) -> Model:
    """Return a model that is asked beside the agent, which waits for its answer."""
    return Repeated(model, means.repeat_within, at_most=BRIEFLY)


def _web_for(
    means: Means,
    marks: Marks,
    asks: TurnRequests,
    attachments: AttachmentsOfAgent,
    reporter: Reporter,
) -> WebOfAgent | None:
    """Return the web, which an agent has with a search or with links to read."""
    if means.searcher is None and not attachments.has_links:
        return None
    searcher = None
    if means.searcher is not None:
        searcher = _asked_briefly(means, means.searcher(marks))
    return WebOfAgent(searcher, reporter, asks.find_page, attachments.links)


def _folders_for(
    means: Means, briefing: Briefing, attachments: AttachmentsOfAgent
) -> Folders | None:
    """Return what reads the source code behind links, for an agent that reads them."""
    if briefing.project_id is None or not attachments.has_links:
        return None
    sources = SourcesOfAgent(means.sources, briefing.project_id, attachments.links)
    return Folders(sources.of)


async def _stored_steps(
    connection: WorkerConnection, task: Task, briefing: Briefing
) -> list[Step]:
    """Return the steps from the newest mark on, or all when there is none."""
    steps: list[Step] = []
    # The mark is the first of them.
    after = max(briefing.newest_mark - 1, 0)
    while after < briefing.last_step:
        page = await connection.read_steps(
            ReadSteps(agent_id=task.agent_id, after=after)
        )
        if not page.steps:
            raise ServerConnectionError("The server gave fewer steps than it has.")
        steps += page.steps
        after = page.steps[-1].number
    return steps
