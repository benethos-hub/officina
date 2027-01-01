"""Answer what an agent asks of the memory."""

from __future__ import annotations

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.console import ConsoleAnswer, Done
from benethos_officina_common.messaging.memory import (
    AskAboutPoint,
    AskMemory,
    ChangePoint,
    LeavePoints,
    ListPoints,
    ListUndecided,
    MarkOutOfDate,
    MarkPoint,
    ReadChild,
    ReadPoint,
    SearchMemory,
    SetOutcome,
    TakeBackPoint,
    TakeInPoint,
    WriteDirectory,
    WriteNote,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.memory.by_subject import write_directory
from benethos_officina_server.domain.memory.from_below import (
    leave,
    set_outcome,
    take_in,
    undecided,
)
from benethos_officina_server.domain.memory.notes import (
    change_note,
    note_of,
    take_back_note,
    write_note,
)
from benethos_officina_server.domain.memory.offers import OfferRequest, decide
from benethos_officina_server.domain.memory.own import (
    PointLimits,
    change,
    mark,
    take_back,
)
from benethos_officina_server.domain.memory.reach import console_of
from benethos_officina_server.domain.memory.reading import (
    list_points,
    read_child,
    read_point,
    search,
)
from benethos_officina_server.domain.memory.refusals import PointRefusedError
from benethos_officina_server.domain.memory.wording import write_undecided
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.texts import done
from benethos_officina_server.domain.tree.waiting import agent_at_work
from benethos_officina_server.shared.projects import Project
from benethos_officina_server.shared.runs import Agent

# What changes the memory of a project or a note, when the coordinator asks it.
_DECISIONS = (
    TakeInPoint,
    LeavePoints,
    MarkOutOfDate,
    AskAboutPoint,
    WriteNote,
    ChangePoint,
    TakeBackPoint,
)


class Memory:
    """Answers the requests of the agents at once.

    An answer is stored with what it did. A call that is made again gets it back and
    does nothing a second time.
    """

    def __init__(self, database: Database, live: Live, limits: PointLimits) -> None:
        self._database = database
        self._live = live
        self._limits = limits

    async def ask(self, call: AskMemory) -> ConsoleAnswer:
        """Do what an agent asks and say what became of it."""
        async with self._database.transaction() as data:
            agent = await agent_at_work(data, call)
            if agent is None:
                return TurnOver()
            before = await data.answered.one(call)
            if before is not None:
                same, stored = before
                if not same:
                    return NotAllowed(reason="Another call has the same id.")
                return stored
            answer = await self._answer(data, agent, call)
            await data.answered.add(call, answer)
            project = None
            if isinstance(answer, Done):
                project = await _changed(data, agent, call)
        if project is not None:
            self._live.put(Change("memory", project_id=project.id))
        return answer

    async def _answer(
        self, data: Transaction, agent: Agent, call: AskMemory
    ) -> ConsoleAnswer:
        kind = call.request.kind
        # The worker asks this one by itself.
        may = kind in agent.type.tools or isinstance(call.request, ListUndecided)
        # What its run is for lets an agent write a directory, and no type does.
        writes = isinstance(call.request, WriteDirectory)
        if not writes and (agent.type.memory == "none" or not may):
            return NotAllowed(reason="Your type does not do this with the memory.")
        try:
            return done(await self._do(data, agent, call))
        except PointRefusedError as error:
            return NotAllowed(reason=str(error))

    async def _do(self, data: Transaction, agent: Agent, call: AskMemory) -> str:
        """Do what is asked, or raise ``PointRefusedError``."""
        if isinstance(call.request, OfferRequest):
            project = await console_of(data, agent)
            if project is not None:
                return await decide(data, project, agent, call.request)
        match call.request:
            case MarkPoint() as asked:
                return await mark(data, agent, asked, self._limits)
            case WriteNote() | ChangePoint() | TakeBackPoint() as asked:
                return await _keep(data, agent, asked)
            case TakeInPoint() as asked:
                return await take_in(data, agent, asked)
            case LeavePoints() as asked:
                return await leave(data, agent, asked)
            case SetOutcome() as asked:
                return await set_outcome(data, agent, asked)
            case WriteDirectory() as asked:
                return await write_directory(data, agent, asked)
            case ListUndecided():
                return write_undecided(await undecided(data, agent))
            case _:
                return await _read(data, agent, call)


async def _changed(data: Transaction, agent: Agent, call: AskMemory) -> Project | None:
    """Return the project whose memory or notes a call can have changed."""
    if isinstance(call.request, SetOutcome) and agent.parent_id is None:
        # The offer of a finding of the thread is taken back with it.
        return await data.projects.of_run(agent.run_id)
    if isinstance(call.request, WriteDirectory):
        return await data.projects.of_run(agent.run_id)
    if isinstance(call.request, _DECISIONS):
        return await console_of(data, agent)
    return None


async def _keep(
    data: Transaction, agent: Agent, asked: WriteNote | ChangePoint | TakeBackPoint
) -> str:
    """Do something with a point of an agent, or with a note of the coordinator."""
    if isinstance(asked, WriteNote):
        return await write_note(data, agent, asked)
    note = await note_of(data, agent, asked.point)
    if isinstance(asked, ChangePoint):
        if note is not None:
            return await change_note(data, agent, note, asked)
        return await change(data, agent, asked)
    if note is not None:
        return await take_back_note(data, agent, note, asked)
    return await take_back(data, agent, asked)


async def _read(data: Transaction, agent: Agent, call: AskMemory) -> str:
    """Return what an agent wants to read, or raise ``PointRefusedError``."""
    match call.request:
        case SearchMemory() as asked:
            return await search(data, agent, asked)
        case ListPoints() as asked:
            return await list_points(data, agent, asked)
        case ReadPoint() as asked:
            return await read_point(data, agent, asked)
        case ReadChild() as asked:
            return await read_child(data, agent, asked)
    raise PointRefusedError("Only the coordinator of a project does this.")
