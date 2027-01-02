"""The client asks the application of the server in the same process."""

from __future__ import annotations

import secrets
from base64 import b32decode
from collections.abc import AsyncIterator
from datetime import UTC, datetime, timedelta
from io import BytesIO
from time import time
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import httpx
import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from pydantic import SecretStr

from benethos_officina_client import Client, RefusedError, ServerAwayError
from benethos_officina_common.descriptions.agent_types import AgentType
from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.messaging.event_data import (
    AgentStartedData,
    AgentWaitsData,
    WaitingCall,
)
from benethos_officina_common.messaging.events import AgentStarted as Reported
from benethos_officina_common.messaging.events import AgentWaits
from benethos_officina_common.messaging.files import FileGroup, FileSide
from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.tree import AskVerdict, Question, SendMessage
from benethos_officina_common.messaging.turns import AnyTask, BeginTurn, Task
from benethos_officina_common.points import (
    ClearArchive,
    EntryChange,
    NewEntry,
    PointDecision,
)
from benethos_officina_common.projects import NewProject, ProjectChange, WantedState
from benethos_officina_common.runs import Run
from benethos_officina_common.states import (
    AgentState,
    Author,
    ChatAge,
    FileOrder,
    PackState,
    PointState,
    ProjectFilter,
    ResultState,
    RunState,
    ThreadFilter,
    ThreadState,
    Whose,
)
from benethos_officina_common.stored_events import AgentStarted
from benethos_officina_common.system import SettingsForAll
from benethos_officina_common.texts import cut_text
from benethos_officina_common.threads import ProjectForChat, Thread
from benethos_officina_common.users import Access, Proof, Role
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.leaving import LeftBehind
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.places import Places
from benethos_officina_server.domain.projects.credentials import Credentials, Seal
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
from benethos_officina_server.domain.system import System
from benethos_officina_server.domain.tasks import Tasks
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.pauses import Pauses
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.tree.wishes import Wishes
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.domain.users.sessions import SessionLimits
from benethos_officina_server.domain.workers import Workers
from benethos_officina_server.web.app import create_app, describe
from benethos_officina_server.web.parts import PartsOfWeb
from benethos_officina_server.web.who_asks import SignIn
from given_messages import given


class Server:
    """The application, and what the worker of a run would do."""

    def __init__(self, database: Database) -> None:
        self.asked: list[tuple[str, str]] = []
        self._published: list[AnyTask] = []
        self._database = database
        reader = StoredRuns(database)
        live = Live(reader)
        self._tasks = Tasks(database, self)
        types = [
            given(
                AgentType,
                name=name,
                description="Reads.",
                model="default",
                tools=("run_command",),
                spawns=(),
                workplace="own",
                checks="careful",
                instructions="Read.",
            )
            for name in ("dispatcher", "reader", "chat-partner")
        ]
        check = Check(
            name="careful",
            description="Asks a person.",
            allow=(),
            refuse=(),
            judge="default",
            person=True,
            instructions="Judge.",
        )
        catalog = Catalog(types, checks=[check])
        self._messages = Messages(database, live, self._tasks, 10)
        self._verdicts = Verdicts(database, live, self._tasks)
        self._events = Events(database, live, self._tasks, catalog, SummarySizes())
        self._turns = Turns(
            database,
            live,
            self._tasks,
            catalog,
            confirm_within=30,
            max_requests=5,
            summaries=SummarySizes(),
        )
        runs = Runs(database, live, self._tasks, catalog)
        limits = SessionLimits(unused=timedelta(hours=8), whole=timedelta(hours=24))
        left = LeftBehind(live, self._tasks, catalog)
        entrance = Entrance(database, limits, Seal(secrets.token_bytes(32)), left)
        self.users = entrance.users
        self._app = httpx.ASGITransport(
            app=create_app(
                PartsOfWeb(
                    places=Places(database),
                    reader=reader,
                    projects=Projects(database, live, self._tasks, catalog),
                    owners=Owners(database, live),
                    project_members=ProjectMembers(database, live),
                    credentials=Credentials(
                        database, live, Seal(secrets.token_bytes(32))
                    ),
                    files=Files(database, live),
                    removed_files=RemovedFiles(database, live),
                    packs=RepositoryPacks(database, live, self),
                    waiting_files=WaitingFiles(database),
                    links=Links(database, live),
                    threads=Threads(database, live, self._tasks, catalog),
                    chats=Chats(database, live, self._tasks, catalog),
                    chat_members=ChatMembers(database, live),
                    results=Results(database, live, self._tasks, catalog),
                    lists=Lists(database),
                    runs=runs,
                    messages=self._messages,
                    verdicts=self._verdicts,
                    wishes=Wishes(database, live),
                    pauses=Pauses(database, live, self._tasks),
                    console=ConsoleByPerson(database, live, self._tasks, catalog),
                    points=PointStories(database),
                    written_memory=MemoryWrittenOut(database),
                    histories=Histories(database),
                    every_file=EveryFile(database),
                    point_questions=PointQuestions(database),
                    memory=MemoryByPerson(database, live, self._tasks, catalog),
                    skills=SkillLists(database, catalog),
                    system=System(database, catalog, Workers(), _NoQueue()),
                    live=live,
                    sign_in=SignIn(entrance, "officina_session"),
                ),
            )
        )

    async def publish(self, task: AnyTask) -> None:
        self._published.append(task)

    async def tell_stopped(self, agent_id: UUID) -> None:
        """Do nothing. No worker listens in these tests."""

    async def answer(self, request: httpx.Request) -> httpx.Response:
        self.asked.append((request.method, request.url.path))
        return await self._app.handle_async_request(request)

    async def note_start(self, run_id: UUID) -> None:
        """Note where a run starts. Only then its repository can be packed."""
        async with self._database.transaction() as data:
            await data.runs.set_start(run_id, "main", "0a" * 20, None)

    async def ask_a_person(self, run_id: UUID) -> UUID:
        """Begin the first turn of a run and let its agent ask."""
        await self._tasks.publish()
        tasks = [one for one in self._published if isinstance(one, Task)]
        task = next(one for one in tasks if one.run_id == run_id)
        await self._turns.begin(BeginTurn(id=uuid4(), task=task))
        started = given(
            AgentStartedData,
            agent="dispatcher",
            model="default",
            task=cut_text("a task"),
            record=None,
        )
        await self._events.take(
            Reported(
                id=uuid4(),
                run_id=run_id,
                agent_id=task.agent_id,
                turn=1,
                seq=1,
                time=datetime.now(UTC),
                data=started,
            )
        )
        question = Question(text="Which one?", tried="All.")
        await self._messages.send(
            SendMessage(
                agent_id=task.agent_id, turn=1, step=2, call_id="a", message=question
            )
        )
        await self._verdicts.ask(
            AskVerdict(
                agent_id=task.agent_id,
                turn=1,
                step=2,
                call_id="b",
                command="make",
                reason="Who knows?",
            )
        )
        waiting = tuple(
            WaitingCall(call_id=one, tool="a_tool", waits_for="result") for one in "ab"
        )
        await self._events.take(
            AgentWaits(
                id=uuid4(),
                run_id=run_id,
                agent_id=task.agent_id,
                turn=1,
                seq=2,
                time=datetime.now(UTC),
                data=AgentWaitsData(calls=waiting),
            )
        )
        return task.agent_id


class _NoQueue:
    async def load(self) -> None:
        return None


class _Transport(httpx.AsyncBaseTransport):
    def __init__(self, server: Server) -> None:
        self._server = server

    async def handle_async_request(self, request: httpx.Request) -> httpx.Response:
        return await self._server.answer(request)


@pytest.fixture
def signed_in(empty_postgres_url: str, let_in: Any) -> Any:
    """Who asks."""
    upgrade(empty_postgres_url)
    return let_in(empty_postgres_url)


@pytest.fixture
async def server(empty_postgres_url: str, signed_in: Any) -> AsyncIterator[Server]:
    database = Database(empty_postgres_url)
    yield Server(database)
    await database.close()


@pytest.fixture
async def client(server: Server, signed_in: Any) -> AsyncIterator[Client]:
    async with Client("http://127.0.0.1", transport=_Transport(server)) as client:
        cookie = signed_in.headers.get("Cookie")
        if cookie is not None:
            name, _, secret = cookie.partition("=")
            client._http.cookies.set(name, secret)
        yield client


async def _use_files(client: Client, project_id: UUID) -> dict[str, str]:
    """Use each request for files. Return which part of a path stands for which id."""
    with pytest.raises(RefusedError, match="no such file"):
        await client.save_file(project_id, "fees.csv", b"1", FileSide.RESULTS)
    file = await client.save_file(project_id, "fees.csv", b"1;2")
    assert (file.version, file.kind) == (1, "text/csv")
    assert file.belongs_to == FileSide.ATTACHMENTS
    assert (await client.save_file(project_id, "fees.csv", b"")).version == 2
    assert [one.version for one in await client.files(project_id)] == [2]
    page = await client.attachments(project_id, text="FEES", group=FileGroup.TABLE)
    assert ([one.version for one in page.files], page.by_group.table) == ([2], 1)
    page = await client.attachments(project_id, order=FileOrder.NAME, skip=1, most=1)
    assert (page.files, page.more, page.total) == ([], False, 1)
    assert (await client.results(project_id)).total == 0
    versions = await client.versions_of_file(project_id, "fees.csv")
    assert [one.size for one in versions] == [0, 3]
    assert await client.load_file(project_id, "fees.csv") == b""
    assert await client.load_file(project_id, "fees.csv", 1) == b"1;2"
    packed = b"".join([one async for one in client.download_project(project_id)])
    with ZipFile(BytesIO(packed)) as archive:
        assert archive.namelist()[:2] == ["project.md", "attachments/fees.csv"]
    packed = b"".join([one async for one in client.download_results(project_id)])
    with ZipFile(BytesIO(packed)) as archive:
        assert archive.namelist() == []
    await client.remove_file(project_id, "fees.csv")
    assert await client.files(project_id) == []

    [first] = (await client.removed_files(project_id, text="fees")).files
    assert (first.name, first.versions, first.name_taken) == ("fees.csv", 2, False)
    assert (await client.removed_files(project_id, FileSide.RESULTS)).total == 0
    back = await client.bring_file_back(project_id, first.id, "old.csv")
    assert (back.name, back.version) == ("old.csv", 2)
    await client.remove_file(project_id, "old.csv")
    [second] = (await client.removed_files(project_id)).files
    await client.delete_file_for_good(project_id, second.id)
    with pytest.raises(RefusedError, match="no such file"):
        await client.bring_file_back(project_id, second.id)
    return {str(one.id): "{removed_id}" for one in (first, second)}


async def _use_the_pack(client: Client, project_id: UUID) -> None:
    assert await client.repository_pack(project_id) is None
    pack = await client.ask_for_repository_pack(project_id)
    assert (pack.state, pack.reason) == (PackState.WAITING, None)
    assert await client.repository_pack(project_id) == pack
    with pytest.raises(RefusedError, match="packed in another state"):
        await client.ask_for_repository_pack(
            project_id, WantedState(kind="commit", name="c" * 7)
        )
    assert await client.repository_folder(project_id, "src") is None
    with pytest.raises(RefusedError, match="no such folder or file"):
        await anext(client.load_file_of_repository(project_id, "src/a b.py", "c" * 40))
    with pytest.raises(RefusedError, match="No pack of this commit"):
        await anext(client.load_pack(project_id, "c" * 40))


async def _look_at_the_server(client: Client) -> None:
    assert (await client.skills()).skills == []
    known = await client.configuration()
    assert "dispatcher" in {one.name for one in known.agent_types}
    settings = await client.settings()
    assert (settings.writing_rules, settings.new_project.threads_at_work) == ("", 3)
    settings = await client.set_settings(SettingsForAll(writing_rules="Be brief."))
    assert settings == await client.settings()
    assert settings.writing_rules == "Be brief."
    state = await client.state()
    assert (state.workers, state.missing, state.nats_answers) == ([], None, False)


async def _use_links(client: Client, project_id: UUID) -> None:
    docs = ProjectLink(name="docs", address="https://docs.example/")
    await client.add_link(project_id, docs)
    with pytest.raises(RefusedError, match="has a link docs already"):
        await client.add_link(project_id, docs)
    papers = docs.model_copy(update={"name": "papers", "inside": True})
    await client.change_link(project_id, "docs", papers)
    project = await client.project(project_id)
    assert project.links == [papers]
    # The path has the name that the link had before.
    await client.change_link(project_id, "papers", docs)
    await client.remove_link(project_id, "docs")
    project = await client.project(project_id)
    assert project.links == []


async def _use_the_memory(client: Client, project_id: UUID) -> None:
    new = NewEntry(kind=PointKind.FACT, text="Two gates.", pinned=True)
    entry = await client.write_entry(project_id, new)
    change = EntryChange(text="Three gates.", why="Counted.")
    entry = await client.change_entry(entry.id, change)
    assert (entry.text, entry.pinned, entry.kind) == ("Three gates.", True, "fact")
    entry = await client.undo_decision(entry.id)
    assert entry.text == "Two gates."
    directory = await client.memory_directory(project_id)
    assert (directory.whole, directory.lines, directory.size) == (1, [], 0)
    with pytest.raises(RefusedError, match="not out of date"):
        await client.use_entry_again(entry.id, both_hold=True)
    assert (await client.block_point(entry.id)).state == PointState.BLOCKED
    archive = await client.memory_archive(project_id)
    # A note was taken back before.
    assert (archive.points, archive.full) == (1, False)
    wanted = ClearArchive(what="with_originals", seen=archive.with_originals.seen)
    cleared = await client.clear_memory_archive(project_id, wanted)
    assert (cleared.points, cleared.limit) == (0, archive.limit)


async def _use_notes(client: Client, project_id: UUID) -> None:
    note = await client.write_note(project_id, "Know the cars.")
    assert await client.notes(project_id) == [note]
    gone = await client.take_back_note(note.id, "Known.")
    assert gone.state == PointState.TAKEN_BACK
    assert await client.notes(project_id) == []


async def _use_lists(client: Client, thread: Thread) -> None:
    """Read the lists while a thread has two runs."""
    (last,) = await client.runs(thread.project_id, most=1)
    (first,) = await client.runs(thread.project_id, after=last.id)
    assert (last.place, first.place) == (2, 1)
    assert await client.points_of_thread(thread.id) == []
    project_id = thread.project_id
    memory = await client.points_of_project(
        project_id, pinned=False, state=PointState.IN_USE, thread_id=thread.id, after=7
    )
    assert (memory.points, memory.by_state.in_use) == ([], 0)
    await _use_the_memory(client, project_id)
    found = await client.list_of_projects(ProjectFilter.WORKING, "LOTS")
    assert [(one.id, one.runs_working) for one in found.projects] == [(project_id, 1)]
    assert (await client.list_of_projects(text="cars")).projects == []
    hits = await client.search("COUNT", most=1)
    assert [one.id for one in hits.threads.hits] == [thread.id]
    assert (hits.projects.hits, hits.threads.more) == ([], False)
    page = await client.page_of_threads(
        project_id, state=ThreadFilter.WORKING, title="count"
    )
    assert [(one.id, one.runs) for one in page.threads] == [(thread.id, 2)]
    assert (page.by_state.open, page.older) == (1, False)
    page = await client.page_of_threads(
        project_id, opened_by=Author.PERSON, after=thread.id
    )
    assert page.threads == []


async def _use_the_chats(client: Client) -> dict[str, str]:
    """Do everything that belongs to a chat. Return its id and what it is."""
    sent = [await client.send_file(f"{one}.csv", b"1;2") for one in ("a", "b", "c")]
    assert (sent[0].name, sent[0].kind, sent[0].size) == ("a.csv", "text/csv", 3)
    first, second, third = (one.id for one in sent)
    chat = await client.begin_chat("Count sheep", [first])
    assert [one.id for one in chat.runs[0].attachments] == [first]
    assert (await client.write_into_chat(chat.id, "And goats?", [second])).place == 2
    assert await client.load_file_of_text(second) == b"1;2"
    await client.drop_file(third)
    assert (await client.rename_chat(chat.id, "Animals")).title == "Animals"
    runs = (await client.chat(chat.id)).runs
    assert [one.task for one in runs] == ["Count sheep", "And goats?"]
    page = await client.chats(
        age=ChatAge.TODAY, title="anim", day_began=chat.opened_at, most=1
    )
    assert ([one.id for one in page.chats], page.older) == ([chat.id], False)
    # The one from before the page is older.
    assert chat.id not in [one.id for one in (await client.chats(after=chat.id)).chats]
    hits = await client.search("animals")
    assert [one.id for one in hits.chats.hits] == [chat.id]
    for run in reversed(runs):
        await client.stop_run(run.id)
    moved = await client.move_chat(chat.id, ProjectForChat(name="zoo"))
    assert (moved.id, moved.short) == (chat.id, "animals")
    other = await client.begin_chat("Count goats")
    await client.stop_run(other.runs[0].id)
    thread = await client.move_chat(other.id, moved.project_id)
    assert thread.project_id == moved.project_id
    stopped = [one.id for one in (*runs, *other.runs)]
    ids = {str(one): "{chat_id}" for one in (chat.id, other.id)}
    ids |= {f"/api/files/{one.name}": "/api/files/{name}" for one in sent}
    ids |= {str(one.id): "{file_id}" for one in sent}
    return ids | {str(one): "{run_id}" for one in stopped}


async def _hand_over(client: Client, project_id: UUID) -> None:
    """Give a project to nobody, and to the one who owns it already."""
    with pytest.raises(RefusedError, match="no such user"):
        await client.hand_project_over(project_id, uuid4())
    user = (await client.session()).user
    assert user is not None
    assert (await client.hand_project_over(project_id, user.id)).owner.id == user.id


async def _take_back(client: Client, project_id: UUID) -> None:
    """Take an archived project back, and read who did what with it."""
    assert (await client.take_project_back(project_id, "lots")).name == "lots"
    asks = (await client.session()).user
    name = asks and asks.name
    page = await client.changes_of_project(project_id, most=2)
    assert [(one.what, one.by_user and one.by_user.name) for one in page.steps] == [
        ("taken_back", name),
        ("archived", name),
    ]
    older = await client.changes_of_project(project_id, after=page.steps[1].number)
    assert older.steps[0].number < page.steps[1].number


async def _use_the_remote(client: Client, project_id: UUID, address: str) -> None:
    """Change the address of the remote, and set and remove its credential."""
    remote = ProjectChange(remote=address)
    assert not (await client.change_project(project_id, remote)).has_credential
    secret = secrets.token_hex()
    assert (await client.set_credential(project_id, secret, "one")).has_credential
    with pytest.raises(RefusedError) as refused:
        await client.set_credential(project_id, f"{secret} ")
    assert secret not in str(refused.value)
    assert not (await client.remove_credential(project_id)).has_credential


async def _use_a_project(client: Client, server: Server) -> dict[str, str]:
    """Do everything that belongs to a project. Return the ids and their names."""
    address = "https://git.example/parking"
    project = await client.enter_project(
        NewProject(name="parking", description="Lots.", remote=address)
    )
    assert await client.projects() == [project]
    change = ProjectChange(instructions="Write English.")
    project = await client.change_project(project.id, change)
    assert (project.description, project.instructions) == ("Lots.", "Write English.")
    assert await client.project(project.id) == project

    await _use_the_remote(client, project.id, f"{address}.git")
    removed = await _use_files(client, project.id)
    await _use_links(client, project.id)
    await _use_notes(client, project.id)
    with pytest.raises(RefusedError, match="no run that is not summed up"):
        await client.fold_console(project.id, "The prices.")
    thread = await client.open_thread(project.id, "Count cars")
    first, console = await client.threads(project.id)
    assert (first, console.kind) == (thread, "console")
    begun = await client.enter_run(thread.id, "Count.")
    waits = await client.enter_run(thread.id, "Count again.", type="reader")
    assert [begun.state, waits.state] == [RunState.OPENED, RunState.WAITING]
    done, next_one = await client.runs_of_thread(thread.id)
    assert (done.id, done.answer, next_one.id) == (begun.id, None, waits.id)
    assert await client.runs(project.id) == [waits, begun]
    await _use_lists(client, thread)
    assert (begun.thread, begun.project) == ("Count cars", "parking")
    assert (await client.take_run_out(waits.id)).state == RunState.STOPPED
    assert (await client.stop_run(begun.id)).state == RunState.STOPPED
    assert (await client.thread(thread.id)).held_by == begun.id
    assert (await client.let_line_go_on(thread.id)).held_by is None
    last = await client.enter_run(thread.id, "Count.", let_line_go_on=True)
    assert last.state == RunState.OPENED
    closed = await client.close_thread(thread.id)
    assert closed.state == ThreadState.CLOSED
    # The project does not move the branch that its threads start from.
    assert closed.result is not None
    assert closed.result.state == ResultState.NOT_ASKED
    await _nothing_follows_from_the_result(client, thread.id)
    # Something of the repository can be packed once a run has started in it.
    await server.note_start(begun.id)
    await _use_the_pack(client, project.id)
    with pytest.raises(RefusedError, match="Runs at work: 1"):
        await client.archive_project(project.id)
    await client.stop_run(last.id)
    assert (await client.archive_project(project.id)).archived_at is not None
    assert await client.projects() == []
    assert [one.id for one in await client.projects(archived=True)] == [project.id]
    await _hand_over(client, project.id)
    await _take_back(client, project.id)
    return removed | {
        str(project.id): "{project_id}",
        "/files/fees.csv": "/files/{name}",
        "/files/old.csv": "/files/{name}",
        "/links/docs": "/links/{name}",
        "/links/papers": "/links/{name}",
        str(thread.id): "{thread_id}",
        str(begun.id): "{run_id}",
        str(waits.id): "{run_id}",
        str(last.id): "{run_id}",
    }


async def test_a_download_that_is_refused_says_why(client: Client) -> None:
    with pytest.raises(RefusedError, match="no project") as refused:
        await anext(client.download_project(uuid4()))
    assert refused.value.status == 404


async def test_a_download_from_a_server_that_is_away() -> None:
    async with Client("http://127.0.0.1:1") as client:
        with pytest.raises(ServerAwayError):
            await anext(client.download_project(uuid4()))


async def _sign_in(client: Client, server: Server, ids: dict[str, str]) -> None:
    """Come as a new user with a one-time password, change it and sign out."""
    await client.sign_out()
    assert (await client.session()).state == "nobody"
    made = await server.users.create_administrator("Ada")
    with pytest.raises(RefusedError, match="is wrong") as refused:
        await client.sign_in("Ada", "a wrong password")
    assert refused.value.status == 403
    assert (await client.sign_in("Ada", made.password)).state == "password_due"
    first, second = "a password of my own", "another one of my own"
    assert (await client.change_password(first)).state == "signed_in"
    own = Proof(password=SecretStr(first))
    # A request that changes something goes through with a session.
    ids[str((await client.begin_chat("a text")).id)] = "{chat_id}"
    made_token = await client.make_token("a trial", 30, own)
    async with Client(
        transport=httpx.MockTransport(server.answer), token=made_token.value
    ) as program:
        assert (await program.session()).state == "signed_in"
    (token,) = (await client.tokens()).tokens
    assert (token.id, token.name) == (made_token.token.id, "a trial")
    await client.remove_token(token.id)
    ids[str(token.id)] = "{token_id}"
    await _manage_the_users(client, own, ids)
    await _keep_the_own_user(client, ids)
    await _use_a_second_factor(client, own, ids)
    session = await client.change_password(second, own)
    assert session == await client.session()
    assert session.user is not None and session.user.name == "Ada"
    await client.sign_out()
    assert (await client.session()).state == "nobody"


async def _write_and_ask_to_compact(client: Client, agent_id: UUID) -> None:
    await client.write_to_agent(agent_id, "Look at b.txt.")
    with pytest.raises(RefusedError, match="did nothing yet"):
        await client.compact_history(agent_id, "The prices.")
    with pytest.raises(RefusedError, match="No wish waits"):
        await client.take_compaction_back(agent_id)
    with pytest.raises(RefusedError, match="not paused"):
        await client.end_pause(agent_id)
    # Nobody is paused, so nothing happens.
    await client.end_every_pause("money")


async def _keep_the_own_user(client: Client, ids: dict[str, str]) -> None:
    assert (await client.write_own_text("Answer in short.")).name == "Ada"
    assert (await client.own_user()).text == "Answer in short."
    await client.end_other_sessions()
    (session,) = (await client.own_sessions()).sessions
    assert session.own
    unknown = uuid4()
    with pytest.raises(RefusedError, match="no session"):
        await client.end_own_session(unknown)
    ids[str(unknown)] = "{session_id}"
    newest = (await client.own_sign_ins(most=1)).entries[0]
    assert (await client.own_sign_ins(after=newest.number)).entries


async def _manage_the_users(client: Client, own: Proof, ids: dict[str, str]) -> None:
    """Make a user, change everything about them and remove them."""
    made = await client.make_user("Bo", own)
    user = made.user
    ids[str(user.id)] = "{user_id}"
    # The user who asked before comes after them.
    names = [one.name for one in (await client.users()).users]
    assert names[:2] == ["Ada", "Bo"]
    active = (await client.active_users()).users
    assert [one.name for one in active] == names
    await _share_a_chat(client, user.id, ids)
    await _share_a_project(client, user.id, ids)
    assert (await client.rename_user(user.id, "Bob", own)).name == "Bob"
    changed = await client.give_role(user.id, Role.ADMINISTRATOR, own)
    assert changed.role == Role.ADMINISTRATOR
    given = await client.give_one_time_password(user.id, own)
    assert given.password != made.password
    assert (await client.switch_user_off(user.id)).state == "switched_off"
    assert (await client.switch_user_on(user.id, own)).state == "password_due"
    await client.end_sessions_of(user.id)
    await client.take_second_factor_of(user.id, own)
    await client.end_tokens_of(user.id)
    me = (await client.session()).user
    assert me is not None
    # The user owns no project, so nobody gets one.
    await client.remove_user(user.id, own, me.id)
    newest = await client.sign_ins(most=1, user_id=user.id)
    assert (newest.older, newest.entries[0].kind) == (True, "user_removed")
    after = await client.sign_ins(after=newest.entries[0].number)
    assert after.entries[0].kind == "tokens_ended"


async def _share_a_chat(client: Client, other: UUID, ids: dict[str, str]) -> None:
    """Give another user access to a chat, change it and end it."""
    chat = await client.begin_chat("Count cows")
    ids[str(chat.id)] = "{chat_id}"
    given = await client.give_access_to_chat(chat.id, other, Access.READ)
    assert (given.user.id, given.access) == (other, Access.READ)
    changed = await client.give_access_to_chat(chat.id, other, Access.WRITE)
    assert changed == given.model_copy(update={"access": Access.WRITE})
    assert (await client.members_of_chat(chat.id)).members == [changed]
    await client.end_access_to_chat(chat.id, other)
    assert (await client.members_of_chat(chat.id)).members == []
    # Nobody shares a chat with the one who asks.
    page = await client.chats(whose=Whose.SHARED)
    assert (page.chats, page.by_whose.shared, page.by_whose.own > 0) == ([], 0, True)


async def _share_a_project(client: Client, other: UUID, ids: dict[str, str]) -> None:
    """Give another user access to a project and end it."""
    project = await client.enter_project(NewProject(name="herds"))
    ids[str(project.id)] = "{project_id}"
    given = await client.give_access_to_project(project.id, other, Access.READ)
    assert (given.user.id, given.access) == (other, Access.READ)
    changed = await client.give_access_to_project(project.id, other, Access.WRITE)
    assert changed == given.model_copy(update={"access": Access.WRITE})
    assert (await client.members_of_project(project.id)).members == [changed]
    await client.end_access_to_project(project.id, other)
    assert (await client.members_of_project(project.id)).members == []


async def _use_a_second_factor(client: Client, own: Proof, ids: dict[str, str]) -> None:
    """Add an app, sign in with a recovery code and remove the app."""
    begun = await client.begin_app(own)
    maker = TOTP(b32decode(begun.secret), 6, SHA1(), 30)
    codes = (await client.add_app("a phone", maker.generate(time()).decode())).codes
    assert codes is not None
    (app,) = (await client.second_factor()).apps
    ids[str(app.id)] = "{app_id}"
    password = own.password.get_secret_value()
    begun_only = await client.sign_in("Ada", password)
    assert (begun_only.state, begun_only.ways) == (
        "second_factor_due",
        ["code", "recovery_code"],
    )
    with pytest.raises(RefusedError, match="no passkey"):
        await client.ask_device_for_sign_in()
    done = await client.show_second_factor(recovery_code=codes[0])
    assert done.state == "signed_in"
    more = own.model_copy(update={"recovery_code": SecretStr(codes[1])})
    made = (await client.make_recovery_codes(more)).codes
    assert made is not None and len(made) == 10
    with pytest.raises(RefusedError, match="no passkey"):
        await client.ask_device_for_proof()
    # The address of this server is in numbers, so no device makes a passkey for it.
    with pytest.raises(RefusedError, match="needs a name"):
        await client.begin_device(own)
    with pytest.raises(RefusedError, match="Begin again"):
        await client.add_device("a key", {})
    device_id = uuid4()
    ids[str(device_id)] = "{device_id}"
    one = own.model_copy(update={"recovery_code": SecretStr(made[1])})
    with pytest.raises(RefusedError, match="no second factor"):
        await client.remove_device(device_id, one)
    last = own.model_copy(update={"recovery_code": SecretStr(made[0])})
    await client.remove_app(app.id, last)
    assert (await client.second_factor()).apps == []


async def _begin_a_run(client: Client, type: str | None = None) -> Run:
    """Begin a run in the only thread of a new project."""
    project = await client.enter_project(NewProject(name="yard"))
    thread = await client.open_thread(project.id, "The only one")
    return await client.enter_run(thread.id, "a task", type=type)


async def _nothing_else_waits(client: Client) -> None:
    """Look at the lists in which no question and no command waits."""
    for project_id in (None, uuid4()):
        assert await client.held_lines(project_id) == []
        assert await client.waiting_pauses(project_id) == []
        assert await client.waiting_results(project_id) == []


async def _nothing_follows_from_the_result(client: Client, thread_id: UUID) -> None:
    with pytest.raises(RefusedError, match="does not move the branch"):
        await client.bring_in(thread_id)
    with pytest.raises(RefusedError, match="does not wait"):
        await client.leave_result(thread_id)
    assert (await client.reopen_thread(thread_id)).state == "open"


async def test_the_client_has_a_method_for_each_request_of_the_api(
    client: Client, server: Server
) -> None:
    ids = await _use_a_project(client, server)
    run = await _begin_a_run(client)
    assert (run.task, run.state) == ("a task", RunState.OPENED)
    assert await client.run(run.id) == run
    assert (run.thread, run.project) == ("The only one", "yard")
    assert await client.runs(run.project_id, at_work=True) == [run]
    assert len(await client.runs()) == 4

    agent_id = await server.ask_a_person(run.id)
    (agent,) = await client.agents(run.id)
    assert (agent.id, agent.type, agent.state) == (
        agent_id,
        "dispatcher",
        AgentState.WAITING,
    )
    assert agent.question == "Which one?\n\nTried so far:\nAll."
    (command,) = agent.commands
    assert (command.command, command.reason) == ("make", "Who knows?")
    # What waits since the same time comes in a fixed order.
    of_question, of_command = await client.waiting()
    assert await client.waiting(uuid4()) == []
    await _nothing_else_waits(client)
    assert (of_command.command, of_question.command) == (command, None)
    assert (of_question.question, of_question.run_id) == (agent.question, run.id)
    event, _ = await client.events(run.id)
    assert isinstance(event, AgentStarted)
    assert event.data.task.text == "a task"
    assert len(await client.events(run.id, after=event.position)) == 1

    assert await client.points(run.id) == []
    with pytest.raises(RefusedError, match="no point with this number"):
        await client.point(7)
    assert await client.points(run.id, after=3, most=5) == []
    assert await client.point_questions() == []
    with pytest.raises(RefusedError, match="no point with this number"):
        await client.decide_on_point(7, PointDecision(answer="leave"))

    await client.answer_agent(agent_id, "The first.")
    (agent,) = await client.agents(run.id)
    assert agent.question is None
    await client.decide_on_command(agent_id, command, "allow")
    (agent,) = await client.agents(run.id)
    assert (agent.commands, agent.state) == ([], AgentState.READY)
    with pytest.raises(RefusedError, match="No such command"):
        await client.decide_on_command(agent_id, command, "refuse")
    await _write_and_ask_to_compact(client, agent_id)
    assert (await client.stop_run(run.id)).state == RunState.STOPPED
    with pytest.raises(RefusedError, match="at its end"):
        await client.write_to_agent(agent_id, "Look at c.txt.")

    await _look_at_the_server(client)
    ids |= await _use_the_chats(client) | {
        str(run.id): "{run_id}",
        str(run.project_id): "{project_id}",
        str(run.thread_id): "{thread_id}",
        str(agent_id): "{agent_id}",
    }
    await _sign_in(client, server, ids)
    for number in (1, 2, 7):
        ids[f"points/{number}"] = "points/{number}"
    asked = set()
    for method, path in server.asked:
        for one, name in ids.items():
            path = path.replace(one, name)
        asked.add((method, path))
    described = {
        (method.upper(), path)
        for path, methods in describe()["paths"].items()
        for method in methods
    }
    assert asked == described


async def test_a_run_begins_with_the_type_that_is_named(client: Client) -> None:
    run = await _begin_a_run(client, type="reader")
    (agent,) = await client.agents(run.id)
    assert agent.type == "reader"


async def test_the_reason_of_the_server_is_passed_on(client: Client) -> None:
    with pytest.raises(RefusedError, match="There is no run with this id.") as refused:
        await client.run(uuid4())
    assert refused.value.status == 404
    run = await _begin_a_run(client)
    assert run.thread_id is not None
    with pytest.raises(RefusedError, match="There is no such agent type.") as refused:
        await client.enter_run(run.thread_id, "a task", type="writer")
    assert refused.value.status == 422
    (agent,) = await client.agents(run.id)
    with pytest.raises(RefusedError, match="no question") as refused:
        await client.answer_agent(agent.id, "The first.")
    assert refused.value.status == 409
    # The server names the wrong field of a query in a form of its own.
    with pytest.raises(RefusedError, match=r"^The field query\.limit is not valid: "):
        await client.events(run.id, limit=0)


async def test_what_the_api_refuses_is_not_sent(client: Client, server: Server) -> None:
    with pytest.raises(RefusedError, match="The field task is not valid"):
        await client.enter_run(uuid4(), " ")
    with pytest.raises(RefusedError, match="The field answer is not valid"):
        await client.answer_agent(uuid4(), "")
    assert server.asked == []


async def test_a_server_that_is_away_is_said_to_be() -> None:
    # Nothing listens on port 1.
    async with Client("http://127.0.0.1:1", timeout=5) as client:
        with pytest.raises(ServerAwayError, match="cannot be reached"):
            await client.runs()
