"""The whole server in one process: the intake and the API."""

from __future__ import annotations

import asyncio
import logging
import signal
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager, contextmanager
from datetime import timedelta

import uvicorn
from uvicorn.server import HANDLED_SIGNALS

from benethos_officina_server.data.messaging.connection import connect
from benethos_officina_server.data.messaging.queue import TaskQueue
from benethos_officina_server.data.messaging.stream import create_stream
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.leaving import LeftBehind
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.own import PointLimits
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.places import Places
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.credentials import (
    Credentials,
    Seal,
    read_seal,
)
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.files_in_archive import EveryFile
from benethos_officina_server.domain.projects.histories import Histories
from benethos_officina_server.domain.projects.links import Links
from benethos_officina_server.domain.projects.listing import Lists
from benethos_officina_server.domain.projects.members import ProjectMembers
from benethos_officina_server.domain.projects.owners import Owners
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.skills import SkillLists
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import StoredRuns
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.runs.signs import Signs
from benethos_officina_server.domain.system import System
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.pauses import Pauses
from benethos_officina_server.domain.tree.tree import Limits, Tree
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.tree.wishes import Wishes
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.skills import SkillsOfAgents
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.sessions import SessionLimits, Sessions
from benethos_officina_server.domain.workers import Workers
from benethos_officina_server.intake.events import Intake
from benethos_officina_server.intake.parts import PartsOfIntake
from benethos_officina_server.intake.requests import answer_requests
from benethos_officina_server.intake.signs import take_signs, take_worker_signs
from benethos_officina_server.shared.settings import Settings
from benethos_officina_server.web.app import create_app
from benethos_officina_server.web.pages import Pages, read_pages
from benethos_officina_server.web.parts import PartsOfWeb
from benethos_officina_server.web.who_asks import SignIn

# How long open connections may take to end when the server stops.
_LAST_SECONDS = 5
# How long the last entries of the record may take after that.
_LAST_ENTRIES_SECONDS = 2.0

_log = logging.getLogger(__name__)


class _WebServer(uvicorn.Server):
    """Stops on a signal and leaves the rest of the server time to stop.

    uvicorn raises the signal again as soon as it has stopped itself. That
    would end the process while the intake still stores an event.
    """

    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        before = {one: signal.signal(one, self.handle_exit) for one in HANDLED_SIGNALS}
        try:
            yield
        finally:
            for one, handler in before.items():
                signal.signal(one, handler)


async def serve(settings: Settings, stop: asyncio.Event | None = None) -> None:
    """Run the server until a signal arrives or ``stop`` is set."""
    catalog = read_catalog(settings.config_folder)
    for folder, reason in catalog.skills.refused.items():
        _log.warning("The skill in the folder %s is left out. %s", folder, reason)
    for kind in catalog.types:
        for name in catalog.skills.missing(kind.skills):
            _log.warning("The type %s names the unknown skill %s.", kind.name, name)
    file = settings.credentials_key_file
    seal = None if file is None else read_seal(file)
    built = settings.pages_folder
    pages = None if built is None else read_pages(built)
    database = Database(settings.database_url.get_secret_value())
    try:
        await database.look_at_tables()
        await _serve(settings, database, catalog, seal, pages, stop or asyncio.Event())
    finally:
        await database.close()


async def _serve(
    settings: Settings,
    database: Database,
    catalog: Catalog,
    seal: Seal | None,
    pages: Pages | None,
    stop: asyncio.Event,
) -> None:
    reader = StoredRuns(database)
    live = Live(reader)
    prefix = settings.subject_prefix

    async with connect(
        settings.nats_address,
        settings.nats_user,
        settings.nats_password.get_secret_value(),
    ) as client:
        stream = await create_stream(
            client, prefix, max_bytes=settings.stream_max_bytes
        )
        queue = TaskQueue(client, prefix)
        tasks = await _open_tasks(database, queue, settings.task_confirm_within)
        summaries = SummarySizes(
            run=settings.summary_of_run,
            runs=settings.summaries_of_runs,
            conversation=settings.summary_of_conversation,
            texts_of_chat=settings.texts_of_chat,
            chat=settings.summary_of_chat,
        )
        events = Events(
            database,
            live,
            tasks,
            catalog,
            summaries,
            pause_at_most=timedelta(hours=settings.pause_hours),
        )
        workers = Workers()
        intake = Intake(client, prefix, events.take, events.give_up)
        of_web = _parts_of_web(
            settings,
            database,
            catalog,
            seal,
            reader=reader,
            live=live,
            tasks=tasks,
            queue=queue,
            workers=workers,
        )
        of_intake = _parts_of_intake(
            settings, database, catalog, of_web, tasks=tasks, summaries=summaries
        )
        app = create_app(
            of_web,
            host=settings.host,
            public_address=settings.public_address,
            pages=pages,
        )
        web = _WebServer(
            uvicorn.Config(
                app,
                host=settings.host,
                port=settings.port,
                log_config=None,
                # The brakes of the sign-in count for the address. Whoever is believed
                # here can name any. Without a list it would be this machine.
                proxy_headers=bool(settings.proxies),
                forwarded_allow_ips=list(settings.proxies),
                timeout_graceful_shutdown=_LAST_SECONDS,
            )
        )

        async def take_events() -> None:
            try:
                await intake.run(stream, stop)
            finally:
                stop.set()

        async def stop_web() -> None:
            await stop.wait()
            web.should_exit = True
            tasks.wake()
            of_web.packs.wake()

        await take_signs(client, prefix, Signs(database, live).take)
        await take_worker_signs(client, prefix, workers.take)
        ending = _finishing_record(of_web.sign_in.entrance.sessions)
        async with ending, asyncio.TaskGroup() as group:
            group.create_task(take_events())
            for one in (
                tasks,
                of_web.pauses,
                of_web.removed_files,
                of_web.packs,
                of_web.waiting_files,
            ):
                group.create_task(one.run(stop))
            group.create_task(stop_web())
            await answer_requests(client, prefix, of_intake)
            await web.serve()
            stop.set()


def _parts_of_web(
    settings: Settings,
    database: Database,
    catalog: Catalog,
    seal: Seal | None,
    *,
    reader: StoredRuns,
    live: Live,
    tasks: Tasks,
    queue: TaskQueue,
    workers: Workers,
) -> PartsOfWeb:
    """Make the parts that the routes of the web interface ask."""
    return PartsOfWeb(
        places=Places(database),
        reader=reader,
        projects=Projects(database, live, tasks, catalog, settings.remotes_without_tls),
        owners=Owners(database, live),
        project_members=ProjectMembers(database, live),
        credentials=Credentials(database, live, seal),
        files=Files(database, live),
        removed_files=RemovedFiles(database, live),
        packs=RepositoryPacks(database, live, queue),
        waiting_files=WaitingFiles(database),
        links=Links(database, live),
        threads=Threads(database, live, tasks, catalog),
        chats=Chats(database, live, tasks, catalog, settings.remotes_without_tls),
        chat_members=ChatMembers(database, live),
        results=Results(database, live, tasks, catalog),
        lists=Lists(database),
        runs=Runs(database, live, tasks, catalog),
        messages=Messages(database, live, tasks, settings.questions_per_agent),
        verdicts=Verdicts(database, live, tasks),
        wishes=Wishes(database, live),
        pauses=Pauses(database, live, tasks),
        console=ConsoleByPerson(database, live, tasks, catalog),
        points=PointStories(database),
        written_memory=MemoryWrittenOut(database),
        histories=Histories(database),
        every_file=EveryFile(database),
        point_questions=PointQuestions(database),
        memory=MemoryByPerson(database, live, tasks, catalog),
        skills=SkillLists(database, catalog),
        system=System(database, catalog, workers, queue),
        live=live,
        sign_in=_sign_in(settings, database, seal, LeftBehind(live, tasks, catalog)),
    )


def _parts_of_intake(
    settings: Settings,
    database: Database,
    catalog: Catalog,
    of_web: PartsOfWeb,
    *,
    tasks: Tasks,
    summaries: SummarySizes,
) -> PartsOfIntake:
    """Make the parts that answer the workers. Some are those of the web too."""
    live = of_web.live
    points = PointLimits(settings.points_per_turn, settings.point_kinds)
    limits = Limits(agents=settings.agents_per_run, depth=settings.tree_depth)
    return PartsOfIntake(
        turns=Turns(
            database,
            live,
            tasks,
            catalog,
            confirm_within=settings.task_confirm_within,
            max_requests=settings.requests_per_turn,
            summaries=summaries,
            point_kinds=settings.point_kinds,
        ),
        closing=Closing(database, live, tasks, catalog),
        results=of_web.results,
        tree=Tree(database, live, tasks, catalog, limits),
        messages=of_web.messages,
        verdicts=of_web.verdicts,
        console=Console(database, live, tasks, catalog, summaries),
        memory=Memory(database, live, points),
        credentials=of_web.credentials,
        files=AgentFiles(database, live),
        skills=SkillsOfAgents(database, catalog),
        packs=of_web.packs,
    )


async def _open_tasks(
    database: Database, queue: TaskQueue, confirm_within: float
) -> Tasks:
    """Open the queue of the tasks. A new one has lost what was handed over before."""
    is_new = await queue.open(confirm_within)
    tasks = Tasks(database, queue)
    if is_new:
        await tasks.turns_are_lost()
    return tasks


@asynccontextmanager
async def _finishing_record(sessions: Sessions) -> AsyncIterator[None]:
    """Let the record be finished at the end, also when something failed."""
    try:
        yield
    finally:
        await sessions.finish_record(_LAST_ENTRIES_SECONDS)


def _sign_in(
    settings: Settings, database: Database, seal: Seal | None, left: LeftBehind
) -> SignIn:
    limits = SessionLimits(
        unused=timedelta(hours=settings.session_unused_hours),
        whole=timedelta(hours=settings.session_hours),
    )
    return SignIn(
        Entrance(database, limits, seal, left),
        cookie=f"officina_session_{settings.port}",
    )
