"""The open database and its transactions."""

from __future__ import annotations

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from sqlalchemy import inspect, text
from sqlalchemy.exc import OperationalError
from sqlalchemy.ext.asyncio import AsyncConnection, create_async_engine

from benethos_officina_server.data.storage.address import StorageError, with_driver
from benethos_officina_server.data.storage.agents import (
    AgentTable,
    StepTable,
    TaskTable,
)
from benethos_officina_server.data.storage.archives import ArchiveTable
from benethos_officina_server.data.storage.calls import CallTable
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
from benethos_officina_server.data.storage.memory import PointTable
from benethos_officina_server.data.storage.messages import PersonMessageTable
from benethos_officina_server.data.storage.packs import PackTable
from benethos_officina_server.data.storage.project_lists import ProjectListTable
from benethos_officina_server.data.storage.project_steps import ProjectStepTable
from benethos_officina_server.data.storage.projects import ProjectTable
from benethos_officina_server.data.storage.removed_files import RemovedFileTable
from benethos_officina_server.data.storage.runs import EventTable, RunTable
from benethos_officina_server.data.storage.search import SearchTable
from benethos_officina_server.data.storage.sessions import SessionTable
from benethos_officina_server.data.storage.settings_for_all import (
    SettingsForAllTable,
)
from benethos_officina_server.data.storage.sign_ins import SignInTable
from benethos_officina_server.data.storage.skill_loads import SkillLoadTable
from benethos_officina_server.data.storage.thread_lists import ThreadListTable
from benethos_officina_server.data.storage.threads import ThreadTable
from benethos_officina_server.data.storage.tokens import TokenTable
from benethos_officina_server.data.storage.user_tables import users
from benethos_officina_server.data.storage.users import UserTable
from benethos_officina_server.data.storage.waiting import WaitingTable


class Transaction:
    """The tables inside one transaction."""

    def __init__(self, connection: AsyncConnection) -> None:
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
        self.chats = ChatTable(connection)
        self.thread_lists = ThreadListTable(connection)
        self.search = SearchTable(connection)
        self.runs = RunTable(connection)
        self.events = EventTable(connection)
        self.agents = AgentTable(connection)
        self.steps = StepTable(connection)
        self.tasks = TaskTable(connection)
        self.calls = CallTable(connection)
        self.person_messages = PersonMessageTable(connection)
        self.waiting = WaitingTable(connection)
        self.notices = NoticeTable(connection)
        self.answered = AnsweredTable(connection)
        self.points = PointTable(connection)
        self.archives = ArchiveTable(connection)
        self.directories = DirectoryTable(connection)
        self.conversations = ConversationTable(connection)
        self.skill_loads = SkillLoadTable(connection)
        self.users = UserTable(connection)
        self.sessions = SessionTable(connection)
        self.tokens = TokenTable(connection)
        self.factors = FactorTable(connection)
        self.sign_ins = SignInTable(connection)


class Database:
    """The open database. ``close`` ends its connections."""

    def __init__(self, url: str) -> None:
        # The text of an error would hold tasks and results without
        # hide_parameters.
        self._engine = create_async_engine(
            with_driver(url),
            hide_parameters=True,
            # In another zone the first and the last times do not fit into
            # the type of Python.
            connect_args={"options": "-c timezone=UTC"},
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

    async def look_for_users(self) -> None:
        """Raise ``StorageError`` when the table of the users cannot be reached."""
        try:
            async with self._engine.connect() as connection:
                found = await connection.run_sync(
                    lambda one: inspect(one).has_table(users.name)
                )
        except OperationalError:
            raise StorageError("The database cannot be reached.") from None
        if not found:
            raise StorageError(
                "The database has no table for users. The command migrate makes it."
            )

    @asynccontextmanager
    async def transaction(self) -> AsyncIterator[Transaction]:
        """Open a transaction. An error inside takes back what it wrote."""
        async with self._engine.begin() as connection:
            yield Transaction(connection)
