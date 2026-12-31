"""Answer what the coordinator of a project asks."""

from __future__ import annotations

from dataclasses import replace

from benethos_officina_common.messages import TurnOver
from benethos_officina_common.messaging.console import (
    AskConsole,
    ChangeInstructions,
    ConsoleAnswer,
    ReadRun,
    SummarizeConversation,
    SummarizeRun,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.states import ThreadKind
from benethos_officina_server.data.storage.database import Database, Transaction
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.console.conversation import SummarySizes, summarize
from benethos_officina_server.domain.console.earlier import read_run
from benethos_officina_server.domain.console.files import FileRequest, remove_file
from benethos_officina_server.domain.console.folders import (
    FolderRequest,
    do_with_folders,
)
from benethos_officina_server.domain.console.instructions import (
    change_instructions,
)
from benethos_officina_server.domain.console.links import LinkRequest, do_with_links
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.console.threads import (
    ThreadRequest,
    do_with_threads,
    needs_a_person,
)
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.domain.runs.person import person_in
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.texts import done
from benethos_officina_server.domain.tree.waiting import agent_at_work
from benethos_officina_server.shared.records import Agent, Project, Run

_SUMMARIES = (SummarizeRun, SummarizeConversation)
# What the coordinator does only when a person asks for it.
_FOR_A_PERSON = FileRequest | FolderRequest | LinkRequest | ChangeInstructions


class Console:
    """Answers the requests of the coordinators at once.

    An answer is stored with what it did. A call that is made again gets it back
    and does nothing a second time.
    """

    def __init__(
        self,
        database: Database,
        live: Live,
        tasks: Tasks,
        catalog: Catalog,
        summaries: SummarySizes,
    ) -> None:
        self._database = database
        self._live = live
        self._tasks = tasks
        self._catalog = catalog
        self._summaries = summaries

    async def ask(self, call: AskConsole) -> ConsoleAnswer:
        """Do what the coordinator asks and say what became of it."""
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
            answer, outcome = await self._answer(data, agent, call)
            await data.answered.add(call, answer)
        await self._tell(outcome)
        return answer

    async def _answer(
        self, data: Transaction, agent: Agent, call: AskConsole
    ) -> tuple[ConsoleAnswer, Outcome]:
        run = await data.runs.one(agent.run_id)
        if run is not None and isinstance(call.request, SummarizeConversation):
            if await _is_of_chat(data, run):
                return await self._fold_chat(data, run, call.request)
        if run is not None and isinstance(call.request, ReadRun):
            if await _reads_in_thread(data, agent, run):
                return await _read_in_thread(data, run, call.request)
        project = await _project_of(data, agent, run, call)
        if run is None or project is None:
            reason = "Only the coordinator in the console of a project can do this."
            return NotAllowed(reason=reason), Outcome("")
        try:
            outcome = await self._do(data, project, run, call)
        except NotDoneError as error:
            return NotAllowed(reason=str(error)), Outcome("")
        return done(outcome.text), outcome

    async def _fold_chat(
        self, data: Transaction, run: Run, request: SummarizeConversation
    ) -> tuple[ConsoleAnswer, Outcome]:
        """Store what stands for the older texts of a chat from now on."""
        sizes = replace(self._summaries, conversation=self._summaries.chat)
        try:
            outcome = await summarize(data, run, request, sizes)
        except NotDoneError as error:
            return NotAllowed(reason=str(error)), Outcome("")
        return done(outcome.text), outcome

    async def _do(
        self, data: Transaction, project: Project, run: Run, call: AskConsole
    ) -> Outcome:
        """Do what is asked. ``NotDoneError`` means that nothing was changed."""
        if isinstance(call.request, ThreadRequest):
            person = None
            if needs_a_person(project, call.request):
                person = await person_in(data, run, call.agent_id)
            return await do_with_threads(
                data, self._catalog, project, call.request, person
            )
        if isinstance(call.request, _SUMMARIES):
            return await summarize(data, run, call.request, self._summaries)
        if isinstance(call.request, _FOR_A_PERSON):
            person = await person_in(data, run, call.agent_id)
            if isinstance(call.request, FileRequest):
                return await remove_file(data, project, person, call.request)
            if isinstance(call.request, FolderRequest):
                return await do_with_folders(data, project, person, call.request)
            if isinstance(call.request, ChangeInstructions):
                return await change_instructions(data, project, person, call.request)
            return await do_with_links(data, project, person, call.request)
        return await read_run(data, run, call.request)

    async def _tell(self, outcome: Outcome) -> None:
        """Pass on what changed, once it is stored."""
        if outcome.runs or outcome.written_to is not None or outcome.thread is not None:
            self._tasks.wake()
        for run_id in outcome.runs:
            await self._live.tell(run_id, run_changed=True)
        if outcome.written_to is not None:
            await self._live.tell(outcome.written_to, run_changed=False)
        if outcome.thread is not None:
            thread = outcome.thread
            change = Change("thread", thread_id=thread.id, project_id=thread.project_id)
            self._live.put(change)
        if outcome.project_id is not None:
            self._live.put(Change("project", project_id=outcome.project_id))


async def _reads_in_thread(data: Transaction, agent: Agent, run: Run) -> bool:
    """Say whether an agent is the first one of a run in a thread and has the tool."""
    if agent.parent_id is not None or "read_run" not in agent.type.tools:
        return False
    if run.thread_id is None:
        return False
    thread = await data.threads.one(run.thread_id)
    return thread is not None and thread.kind == ThreadKind.WORK


async def _read_in_thread(
    data: Transaction, run: Run, request: ReadRun
) -> tuple[ConsoleAnswer, Outcome]:
    try:
        outcome = await read_run(data, run, request, in_console=False)
    except NotDoneError as error:
        return NotAllowed(reason=str(error)), Outcome("")
    return done(outcome.text), outcome


async def _is_of_chat(data: Transaction, run: Run) -> bool:
    if run.thread_id is None:
        return False
    return await data.chats.one(run.thread_id) is not None


async def _project_of(
    data: Transaction, agent: Agent, run: Run | None, call: AskConsole
) -> Project | None:
    """Return the project whose coordinator an agent is, if it is one.

    Its run stands in the console, and its type names the tool. Every coordinator can
    leave a summary.
    """
    if run is None or run.thread_id is None:
        return None
    summarizes = isinstance(call.request, _SUMMARIES)
    if not summarizes and call.request.kind not in agent.type.tools:
        return None
    thread = await data.threads.one(run.thread_id)
    if thread is None or thread.kind != ThreadKind.CONSOLE:
        return None
    return await data.projects.one(thread.project_id)
