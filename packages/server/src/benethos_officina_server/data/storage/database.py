"""The open database and its transactions."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager
from uuid import UUID

from sqlalchemy import inspect, text
from sqlalchemy.exc import (
    DataError,
    IntegrityError,
    OperationalError,
    SQLAlchemyError,
)
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from benethos_officina_server.data.storage.address import (
    StorageError,
    options_of,
    with_driver,
)
from benethos_officina_server.data.storage.agents import (
    AgentTable,
    StepTable,
    TaskTable,
)
from benethos_officina_server.data.storage.archives import ArchiveTable
from benethos_officina_server.data.storage.calls import CallTable
from benethos_officina_server.data.storage.catalog_entries import (
    CatalogEntry,
    CatalogEntryTable,
    refuse_other_entries,
)
from benethos_officina_server.data.storage.chats import ChatTable
from benethos_officina_server.data.storage.console import (
    AnsweredTable,
    NoticeTable,
)
from benethos_officina_server.data.storage.conversations import ConversationTable
from benethos_officina_server.data.storage.credentials import CredentialTable
from benethos_officina_server.data.storage.directories import DirectoryTable
from benethos_officina_server.data.storage.factors import FactorTable
from benethos_officina_server.data.storage.files import FileTable
from benethos_officina_server.data.storage.given_files import GivenFileTable
from benethos_officina_server.data.storage.members import MemberTable
from benethos_officina_server.data.storage.memory import PointTable
from benethos_officina_server.data.storage.messages import PersonMessageTable
from benethos_officina_server.data.storage.packs import PackTable
from benethos_officina_server.data.storage.places import PlaceTable
from benethos_officina_server.data.storage.project_lists import ProjectListTable
from benethos_officina_server.data.storage.project_steps import ProjectStepTable
from benethos_officina_server.data.storage.projects import ProjectTable
from benethos_officina_server.data.storage.removed_files import RemovedFileTable
from benethos_officina_server.data.storage.results import ResultTable
from benethos_officina_server.data.storage.revisions import refuse_other_tables
from benethos_officina_server.data.storage.runs import EventTable, RunTable
from benethos_officina_server.data.storage.search import SearchTable
from benethos_officina_server.data.storage.sessions import SessionTable
from benethos_officina_server.data.storage.settings_for_all import (
    SettingsForAllTable,
)
from benethos_officina_server.data.storage.sign_ins import SignInTable
from benethos_officina_server.data.storage.skill_loads import SkillLoadTable
from benethos_officina_server.data.storage.tables.members import (
    chat_members,
    project_members,
)
from benethos_officina_server.data.storage.taking_part import TakingPartTable
from benethos_officina_server.data.storage.thread_lists import ThreadListTable
from benethos_officina_server.data.storage.threads import ThreadTable
from benethos_officina_server.data.storage.tokens import TokenTable
from benethos_officina_server.data.storage.users import UserTable
from benethos_officina_server.data.storage.waiting import WaitingTable
from benethos_officina_server.data.storage.waiting_pauses import WaitingPauseTable
from benethos_officina_server.data.storage.waiting_results import WaitingResultTable

# A transaction that asks nothing for so many milliseconds is ended by the database. An
# option of the address counts more.
_IDLE_LIMIT = "-c idle_in_transaction_session_timeout=60000"
# When a database counts as away that does not answer: in seconds, and the last one in
# milliseconds. Without them the server would wait for as long as the system does.
_AWAY_AFTER = {
    "connect_timeout": 10,
    "keepalives_idle": 30,
    "keepalives_interval": 10,
    "keepalives_count": 3,
    "tcp_user_timeout": 60_000,
}


def is_of_database(error: Exception) -> bool:
    """Say whether an error is one of the database itself, such as that it is away.

    What somebody asked for has no part in it then. A value that the database does not
    take is no such error.
    """
    return isinstance(error, SQLAlchemyError) and not isinstance(
        error, DataError | IntegrityError
    )


class Transaction:
    """The tables inside one transaction.

    ``entries`` are the entries of the catalog that are known.
    """

    def __init__(
        self, connection: AsyncConnection, entries: dict[UUID, CatalogEntry]
    ) -> None:
        self.places = PlaceTable(connection)
        self.projects = ProjectTable(connection)
        self.project_lists = ProjectListTable(connection)
        self.project_steps = ProjectStepTable(connection)
        self.removed_files = RemovedFileTable(connection)
        self.settings_for_all = SettingsForAllTable(connection)
        self.credentials = CredentialTable(connection)
        self.files = FileTable(connection)
        self.packs = PackTable(connection)
        self.given_files = GivenFileTable(connection)
        self.threads = ThreadTable(connection)
        self.results = ResultTable(connection)
        self.chats = ChatTable(connection)
        self.chat_members = MemberTable(connection, chat_members)
        self.project_members = MemberTable(connection, project_members)
        self.thread_lists = ThreadListTable(connection)
        self.search = SearchTable(connection)
        self.runs = RunTable(connection)
        self.events = EventTable(connection)
        self.agents = AgentTable(connection, CatalogEntryTable(connection, entries))
        self.steps = StepTable(connection)
        self.tasks = TaskTable(connection)
        self.calls = CallTable(connection)
        self.person_messages = PersonMessageTable(connection)
        self.waiting = WaitingTable(connection)
        self.waiting_results = WaitingResultTable(connection)
        self.waiting_pauses = WaitingPauseTable(connection)
        self.notices = NoticeTable(connection)
        self.answered = AnsweredTable(connection)
        self.points = PointTable(connection)
        self.archives = ArchiveTable(connection)
        self.directories = DirectoryTable(connection)
        self.conversations = ConversationTable(connection)
        self.taking_part = TakingPartTable(connection)
        self.skill_loads = SkillLoadTable(connection)
        self.users = UserTable(connection)
        self.sessions = SessionTable(connection)
        self.tokens = TokenTable(connection)
        self.factors = FactorTable(connection)
        self.sign_ins = SignInTable(connection)


class Database:
    """The open database. ``close`` ends its connections."""

    def __init__(self, url: str) -> None:
        address = with_driver(url)
        # They are few and never change. So each one is read once.
        self._entries: dict[UUID, CatalogEntry] = {}
        # The text of an error would hold tasks and results without
        # hide_parameters.
        self._engine = create_async_engine(
            address,
            hide_parameters=True,
            # A connection that ended while nobody used it is replaced.
            pool_pre_ping=True,
            connect_args={
                "options": f"{_IDLE_LIMIT} {options_of(address)}",
                **{
                    name: value
                    for name, value in _AWAY_AFTER.items()
                    if name not in address.query
                },
            },
        )

    async def close(self) -> None:
        await self._engine.dispose()

    async def revision(self) -> str | None:
        """Return the revision of the tables."""
        async with self._engine.connect() as connection:
            found: str | None = await connection.scalar(
                text("SELECT version_num FROM alembic_version")
            )
        return found

    async def look_at_tables(self) -> None:
        """Raise ``StorageError`` when the tables are not those of this server.

        What they hold of the catalog has to fit this server too.
        """
        try:
            async with self._engine.connect() as connection:
                there = await connection.run_sync(
                    lambda one: inspect(one).has_table("alembic_version")
                )
            refuse_other_tables(await self.revision() if there else None)
            async with self._engine.connect() as connection:
                await refuse_other_entries(connection)
        except OperationalError:
            raise StorageError("The database cannot be reached.") from None

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Transaction]:
        """Open a transaction. An error inside takes back what it wrote."""
        async with self._engine.begin() as connection:
            yield Transaction(connection, self._entries)
