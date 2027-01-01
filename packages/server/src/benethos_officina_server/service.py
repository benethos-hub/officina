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
from benethos_officina_server.domain.chats.leaving import ChatsLeftBehind
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.own import PointLimits
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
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
    database = Database(settings.database_url.get_secret_value())
    try:
        await database.look_at_tables()
        await _serve(settings, database, catalog, seal, stop or asyncio.Event())
    finally:
        await database.close()


async def _serve(
    settings: Settings,
    database: Database,
    catalog: Catalog,
    seal: Seal | None,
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
        runs = Runs(database, live, tasks, catalog)
        summaries = SummarySizes(
            run=settings.summary_of_run,
            runs=settings.summaries_of_runs,
            conversation=settings.summary_of_conversation,
            texts_of_chat=settings.texts_of_chat,
            chat=settings.summary_of_chat,
        )
        points = PointLimits(settings.points_per_turn, settings.point_kinds)
        turns = Turns(
            database,
            live,
            tasks,
            catalog,
            confirm_within=settings.task_confirm_within,
            max_requests=settings.requests_per_turn,
            summaries=summaries,
            point_kinds=settings.point_kinds,
        )
        closing = Closing(database, live, tasks, catalog)
        sign_in = _sign_in(
            settings, database, seal, ChatsLeftBehind(live, tasks, catalog)
        )
        results = Results(database, live, tasks, catalog)
        limits = Limits(agents=settings.agents_per_run, depth=settings.tree_depth)
        tree = Tree(database, live, tasks, catalog, limits)
        messages = Messages(database, live, tasks, settings.questions_per_agent)
        verdicts = Verdicts(database, live, tasks)
        credentials = Credentials(database, live, seal)
        files = Files(database, live)
        removed_files = RemovedFiles(database, live)
        packs = RepositoryPacks(database, live, queue)
        waiting_files = WaitingFiles(database)
        events = Events(
            database,
            live,
            tasks,
            catalog,
            summaries,
            pause_at_most=timedelta(hours=settings.pause_hours),
        )
        pauses = Pauses(database, live, tasks)
        workers = Workers()
        intake = Intake(client, prefix, events.take, events.give_up)
        app = create_app(
            PartsOfWeb(
                reader=reader,
                projects=Projects(
                    database, live, tasks, catalog, settings.remotes_without_tls
                ),
                credentials=credentials,
                files=files,
                removed_files=removed_files,
                packs=packs,
                waiting_files=waiting_files,
                links=Links(database, live),
                threads=Threads(database, live, tasks, catalog),
                chats=Chats(
                    database, live, tasks, catalog, settings.remotes_without_tls
                ),
                results=results,
                lists=Lists(database),
                runs=runs,
                messages=messages,
                verdicts=verdicts,
                wishes=Wishes(database, live),
                pauses=pauses,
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
                sign_in=sign_in,
            ),
            host=settings.host,
            public_address=settings.public_address,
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
            packs.wake()

        await take_signs(client, prefix, Signs(database, live).take)
        await take_worker_signs(client, prefix, workers.take)
        ending = _finishing_record(sign_in.entrance.sessions)
        async with ending, asyncio.TaskGroup() as group:
            group.create_task(take_events())
            for one in (tasks, pauses, removed_files, packs, waiting_files):
                group.create_task(one.run(stop))
            group.create_task(stop_web())
            await answer_requests(
                client,
                prefix,
                PartsOfIntake(
                    turns=turns,
                    closing=closing,
                    results=results,
                    tree=tree,
                    messages=messages,
                    verdicts=verdicts,
                    console=Console(database, live, tasks, catalog, summaries),
                    memory=Memory(database, live, points),
                    credentials=credentials,
                    files=AgentFiles(database, live),
                    skills=SkillsOfAgents(database, catalog),
                    packs=packs,
                ),
            )
            await web.serve()
            stop.set()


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
    settings: Settings, database: Database, seal: Seal | None, chats: ChatsLeftBehind
) -> SignIn:
    limits = SessionLimits(
        unused=timedelta(hours=settings.session_unused_hours),
        whole=timedelta(hours=settings.session_hours),
    )
    return SignIn(
        Entrance(database, limits, seal, chats),
        cookie=f"officina_session_{settings.port}",
    )
