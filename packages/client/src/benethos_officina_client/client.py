"""The client of the HTTP API of the server."""

from __future__ import annotations

from collections.abc import AsyncIterator
from typing import Literal
from urllib.parse import quote
from uuid import UUID

from pydantic import TypeAdapter

from benethos_officina_client.chats import ChatRequests
from benethos_officina_client.connection import body_of, sent
from benethos_officina_client.memory import MemoryRequests
from benethos_officina_client.sign_in import SignInRequests
from benethos_officina_common.api import (
    Agent,
    Answer,
    NewCompaction,
    NewMessage,
    NewRun,
    NewRunOfThread,
    NewThread,
    Run,
    RunOfThread,
    Thread,
    ThreadEnd,
    Verdict,
    WaitingCommand,
    WaitingForPerson,
)
from benethos_officina_common.lists import (
    FilePage,
    Found,
    HeldLine,
    Opener,
    ProjectList,
    ThreadPage,
)
from benethos_officina_common.messaging.files import FileGroup, FileSide
from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_common.projects import (
    NewCredential,
    NewProject,
    Project,
    ProjectChange,
    ProjectFile,
    ProjectFolder,
    ProjectReturn,
)
from benethos_officina_common.skills import SkillList
from benethos_officina_common.states import FileOrder, ProjectFilter, ThreadFilter
from benethos_officina_common.stored_events import Event, StoredEvent
from benethos_officina_common.system import Configuration, ServerState, SettingsForAll

_PROJECTS = TypeAdapter(list[Project])
_FILES = TypeAdapter(list[ProjectFile])
_THREADS = TypeAdapter(list[Thread])
_RUNS = TypeAdapter(list[Run])
_RUNS_OF_THREAD = TypeAdapter(list[RunOfThread])
_AGENTS = TypeAdapter(list[Agent])
_EVENTS = TypeAdapter(list[Event])
_WAITING = TypeAdapter(list[WaitingForPerson])
_HELD_LINES = TypeAdapter(list[HeldLine])


class Client(ChatRequests, MemoryRequests, SignInRequests):
    """Asks the server. It has a method for each request of the API.

    Every method raises ``ServerAwayError`` or ``RefusedError`` when it fails.
    Use the client with ``async with``, which closes its connections.
    """

    async def enter_project(self, new: NewProject) -> Project:
        """Enter a project. Its name must be free."""
        answer = await self._ask("POST", "/api/projects", sent(new))
        return Project.model_validate_json(answer)

    async def projects(self, *, archived: bool = False) -> list[Project]:
        """Return the projects in the order of their names.

        ``archived`` says whether those in the archive are among them.
        """
        query = {"archived": True} if archived else {}
        return _PROJECTS.validate_json(await self._ask("GET", "/api/projects", **query))

    async def list_of_projects(
        self, state: ProjectFilter | None = None, text: str = ""
    ) -> ProjectList:
        """Return projects with how each one stands, in the order of their names.

        Without a state those in the archive are left out. ``text`` is a part of the
        name or of the description.
        """
        query = {"text": text} | ({} if state is None else {"state": str(state)})
        return ProjectList.model_validate_json(
            await self._ask("GET", "/api/overview/projects", None, **query)
        )

    async def search(self, text: str, most: int = 10) -> Found:
        """Search projects by name and description, threads and chats by title.

        Each group of the answer holds at most so many hits.
        """
        query: dict[str, str | int] = {"text": text, "most": most}
        return Found.model_validate_json(
            await self._ask("GET", "/api/search", None, **query)
        )

    async def archive_project(self, project_id: UUID) -> Project:
        """Put a project into the archive. Nothing in it may work or wait."""
        path = f"/api/projects/{project_id}/archive"
        return Project.model_validate_json(await self._ask("POST", path))

    async def take_project_back(
        self, project_id: UUID, name: str | None = None
    ) -> Project:
        """Take a project out of the archive, under another name when one is given."""
        path = f"/api/projects/{project_id}/take-back"
        body = body_of(ProjectReturn, name=name)
        return Project.model_validate_json(await self._ask("POST", path, body))

    async def project(self, project_id: UUID) -> Project:
        answer = await self._ask("GET", f"/api/projects/{project_id}")
        return Project.model_validate_json(answer)

    async def change_project(self, project_id: UUID, change: ProjectChange) -> Project:
        """Change a project. A field that ``change`` was not given stays."""
        path = f"/api/projects/{project_id}"
        return Project.model_validate_json(await self._ask("PATCH", path, sent(change)))

    async def skills(self) -> SkillList:
        """Return the skills of the server, and what is wrong with others."""
        return SkillList.model_validate_json(await self._ask("GET", "/api/skills"))

    async def configuration(self) -> Configuration:
        """Return the types, the workflows and the checks of the server."""
        return Configuration.model_validate_json(await self._ask("GET", "/api/config"))

    async def state(self) -> ServerState:
        """Return how the server stands, its workers and what none of them can do."""
        return ServerState.model_validate_json(await self._ask("GET", "/api/state"))

    async def settings(self) -> SettingsForAll:
        """Return the texts for all projects and the values for a new one."""
        return SettingsForAll.model_validate_json(
            await self._ask("GET", "/api/settings")
        )

    async def set_settings(self, settings: SettingsForAll) -> SettingsForAll:
        """Set all of them. What ``settings`` was not given gets its first value."""
        return SettingsForAll.model_validate_json(
            await self._ask("PUT", "/api/settings", sent(settings))
        )

    async def set_credential(
        self, project_id: UUID, secret: str, user: str | None = None
    ) -> Project:
        """Give the server the credential for the remote of a project.

        ``user`` is the name beside it. Many Git servers take any name beside a token.
        No request returns the credential.
        """
        named = {} if user is None else {"user": user}
        body = body_of(NewCredential, secret=secret, **named)
        path = f"/api/projects/{project_id}/credential"
        return Project.model_validate_json(await self._ask("PUT", path, body))

    async def remove_credential(self, project_id: UUID) -> Project:
        path = f"/api/projects/{project_id}/credential"
        return Project.model_validate_json(await self._ask("DELETE", path))

    async def files(self, project_id: UUID) -> list[ProjectFile]:
        """Return the newest version of each file, in the order of their names."""
        path = f"/api/projects/{project_id}/files"
        return _FILES.validate_json(await self._ask("GET", path))

    async def attachments(
        self,
        project_id: UUID,
        *,
        text: str = "",
        group: FileGroup | None = None,
        order: FileOrder = FileOrder.NEWEST,
        skip: int = 0,
        most: int = 20,
    ) -> FilePage:
        """Return attachments of a project, each one in its newest version.

        Each word of ``text`` stands in the name. ``skip`` files are passed over.
        """
        path = f"/api/projects/{project_id}/attachments"
        return await self._page_of_files(path, text, group, order, skip, most)

    async def results(
        self,
        project_id: UUID,
        *,
        text: str = "",
        group: FileGroup | None = None,
        order: FileOrder = FileOrder.NEWEST,
        skip: int = 0,
        most: int = 20,
    ) -> FilePage:
        """Return results of a project, each one in its newest version.

        Each word of ``text`` stands in the name, or in the title of the thread that
        saved this version. ``skip`` files are passed over.
        """
        path = f"/api/projects/{project_id}/results"
        return await self._page_of_files(path, text, group, order, skip, most)

    async def _page_of_files(
        self,
        path: str,
        text: str,
        group: FileGroup | None,
        order: FileOrder,
        skip: int,
        most: int,
    ) -> FilePage:
        query: dict[str, str | int] = {"text": text, "order": order.value}
        query |= {"skip": skip, "most": most}
        query |= {} if group is None else {"group": group.value}
        return FilePage.model_validate_json(await self._ask("GET", path, None, **query))

    async def save_file(
        self,
        project_id: UUID,
        name: str,
        content: bytes,
        side: FileSide = FileSide.ATTACHMENTS,
    ) -> ProjectFile:
        """Save a file. A name that exists gets a new version.

        A new name is an attachment. A result of an agent gets a new version when
        ``side`` says so.
        """
        path = _file(project_id, name)
        kind = "application/octet-stream"
        return ProjectFile.model_validate_json(
            await self._send("POST", path, content, kind, {"belongs_to": side})
        )

    async def versions_of_file(self, project_id: UUID, name: str) -> list[ProjectFile]:
        """Return the versions of a file, the newest first."""
        return _FILES.validate_json(await self._ask("GET", _file(project_id, name)))

    async def load_file(
        self, project_id: UUID, name: str, version: int | None = None
    ) -> bytes:
        """Return the content of a file, of the newest version unless one is named."""
        query = {} if version is None else {"version": version}
        return await self._ask("GET", f"{_file(project_id, name)}/content", **query)

    async def remove_file(self, project_id: UUID, name: str) -> None:
        """Remove a file with all its versions."""
        await self._ask("DELETE", _file(project_id, name))

    def download_project(self, project_id: UUID) -> AsyncIterator[bytes]:
        """Return a project as a ZIP archive, in pieces.

        It can have a gigabyte. The archive is whole only when no error ends it.
        """
        return self._parts(f"/api/projects/{project_id}/download")

    async def add_folder(self, project_id: UUID, name: str) -> None:
        """Name one more folder at the workers that the agents of a project read."""
        body = body_of(ProjectFolder, name=name)
        await self._ask("POST", f"/api/projects/{project_id}/folders", body)

    async def remove_folder(self, project_id: UUID, name: str) -> None:
        """Take a folder away from the agents. It stays at the workers."""
        path = f"/api/projects/{project_id}/folders/{quote(name, safe='')}"
        await self._ask("DELETE", path)

    async def add_link(self, project_id: UUID, link: ProjectLink) -> None:
        """Name one more page that the agents of a project read."""
        await self._ask("POST", f"/api/projects/{project_id}/links", sent(link))

    async def change_link(self, project_id: UUID, name: str, link: ProjectLink) -> None:
        """Change the link of a name. Its name can be a new one."""
        await self._ask("PUT", _link(project_id, name), sent(link))

    async def remove_link(self, project_id: UUID, name: str) -> None:
        await self._ask("DELETE", _link(project_id, name))

    async def open_thread(
        self, project_id: UUID, title: str, short: str | None = None
    ) -> Thread:
        """Open a thread in a project.

        ``short`` is a plain word that no other thread of the project has. The
        server makes one from the title when it is missing.
        """
        body = body_of(NewThread, title=title, short=short)
        answer = await self._ask("POST", f"/api/projects/{project_id}/threads", body)
        return Thread.model_validate_json(answer)

    async def threads(self, project_id: UUID) -> list[Thread]:
        """Return the threads of a project, the newest first."""
        return _THREADS.validate_json(
            await self._ask("GET", f"/api/projects/{project_id}/threads")
        )

    async def page_of_threads(
        self,
        project_id: UUID,
        *,
        state: ThreadFilter | None = None,
        opened_by: Opener | None = None,
        title: str = "",
        after: UUID | None = None,
        most: int = 20,
    ) -> ThreadPage:
        """Return threads of a project without its console, the newest first.

        ``title`` is a part of the title. The threads that were opened before the
        thread ``after`` follow it.
        """
        query: dict[str, str | int] = {"title": title, "most": most}
        given = {"state": state, "opened_by": opened_by, "after": after}
        query |= {name: str(one) for name, one in given.items() if one is not None}
        path = f"/api/projects/{project_id}/threads/page"
        return ThreadPage.model_validate_json(
            await self._ask("GET", path, None, **query)
        )

    async def thread(self, thread_id: UUID) -> Thread:
        answer = await self._ask("GET", f"/api/threads/{thread_id}")
        return Thread.model_validate_json(answer)

    async def close_thread(
        self, thread_id: UUID, *, take_result: bool = False
    ) -> Thread:
        """Close a thread. The runs that wait in it still have their turn.

        With ``take_result`` its result is confirmed and brought into the branch that
        threads start from, when the project does that. No run may work or wait then.
        """
        body = body_of(ThreadEnd, take_result=take_result)
        answer = await self._ask("POST", f"/api/threads/{thread_id}/close", body)
        return Thread.model_validate_json(answer)

    async def bring_in(self, thread_id: UUID) -> Thread:
        """Bring the result of a closed thread in, also when that failed before."""
        answer = await self._ask("POST", f"/api/threads/{thread_id}/bring-in")
        return Thread.model_validate_json(answer)

    async def let_line_go_on(self, thread_id: UUID) -> Thread:
        """Let the runs go on behind one that failed or was stopped."""
        answer = await self._ask("POST", f"/api/threads/{thread_id}/go-on")
        return Thread.model_validate_json(answer)

    async def runs_of_thread(self, thread_id: UUID) -> list[RunOfThread]:
        """Return the runs of a thread with their answers, in the order of its line."""
        return _RUNS_OF_THREAD.validate_json(
            await self._ask("GET", f"/api/threads/{thread_id}/runs")
        )

    async def enter_run(
        self,
        thread_id: UUID,
        task: str,
        type: str | None = None,
        *,
        let_line_go_on: bool = False,
    ) -> Run:
        """Enter a run at the end of the line of a thread.

        It waits when another one works. It also waits when the line is held,
        unless the line goes on with it.
        """
        body = body_of(
            NewRunOfThread, task=task, type=type, let_line_go_on=let_line_go_on
        )
        answer = await self._ask("POST", f"/api/threads/{thread_id}/runs", body)
        return Run.model_validate_json(answer)

    async def take_run_out(self, run_id: UUID) -> Run:
        """Take a run that waits out of the line of its thread."""
        answer = await self._ask("POST", f"/api/runs/{run_id}/take-out")
        return Run.model_validate_json(answer)

    async def start_run(self, task: str, type: str | None = None) -> Run:
        """Start a run without a thread. ``type`` is the type of its first agent.

        Without a type the server takes its own choice.
        """
        body = body_of(NewRun, task=task, type=type)
        return Run.model_validate_json(await self._ask("POST", "/api/runs", body))

    async def runs(
        self,
        project_id: UUID | None = None,
        *,
        alone: bool = False,
        at_work: bool = False,
    ) -> list[Run]:
        """Return every run, the newest first.

        A project leaves those of the project, and ``alone`` those without one.
        ``at_work`` leaves out those that wait in a line or have ended.
        """
        query: dict[str, str | bool] = {"alone": alone, "at_work": at_work}
        if project_id is not None:
            query["project"] = str(project_id)
        return _RUNS.validate_json(await self._ask("GET", "/api/runs", None, **query))

    async def run(self, run_id: UUID) -> Run:
        return Run.model_validate_json(await self._ask("GET", f"/api/runs/{run_id}"))

    async def stop_run(self, run_id: UUID) -> Run:
        """Stop a run. One that has ended stays as it is."""
        answer = await self._ask("POST", f"/api/runs/{run_id}/stop")
        return Run.model_validate_json(answer)

    async def agents(self, run_id: UUID) -> list[Agent]:
        """Return the agents of a run, the oldest first."""
        return _AGENTS.validate_json(
            await self._ask("GET", f"/api/runs/{run_id}/agents")
        )

    async def events(
        self, run_id: UUID, *, after: int = 0, limit: int = 100
    ) -> list[StoredEvent]:
        """Return the events of a run after a position, in their order.

        ``limit`` is the most events in one answer. The position of the last
        one leads to those that follow.
        """
        answer = await self._ask(
            "GET", f"/api/runs/{run_id}/events", after=after, limit=limit
        )
        return [event.root for event in _EVENTS.validate_json(answer)]

    async def waiting(self, project_id: UUID | None = None) -> list[WaitingForPerson]:
        """Return the questions and commands that wait for a person, the oldest first.

        They come from all runs or from those of a project.
        """
        query = _in_project(project_id)
        return _WAITING.validate_json(
            await self._ask("GET", "/api/waiting", None, **query)
        )

    async def held_lines(self, project_id: UUID | None = None) -> list[HeldLine]:
        """Return the lines that are held while runs wait in them, the oldest first."""
        query = _in_project(project_id)
        return _HELD_LINES.validate_json(
            await self._ask("GET", "/api/waiting/lines", None, **query)
        )

    async def answer_agent(self, agent_id: UUID, answer: str) -> None:
        """Answer the question of the first agent of a run."""
        body = body_of(Answer, answer=answer)
        await self._ask("POST", f"/api/agents/{agent_id}/answer", body)

    async def write_to_agent(self, agent_id: UUID, text: str) -> None:
        """Give an agent a message that it takes before its next request."""
        body = body_of(NewMessage, text=text)
        await self._ask("POST", f"/api/agents/{agent_id}/messages", body)

    async def fold_console(self, project_id: UUID, keep: str | None = None) -> Run:
        """Have the conversation of a console summed up. ``keep`` says what stays."""
        body = body_of(NewCompaction, keep=keep)
        path = f"/api/projects/{project_id}/console/fold"
        return Run.model_validate_json(await self._ask("POST", path, body))

    async def compact_history(self, agent_id: UUID, keep: str | None = None) -> None:
        """Ask an agent to compact its history. ``keep`` says what has to stay."""
        body = body_of(NewCompaction, keep=keep)
        await self._ask("POST", f"/api/agents/{agent_id}/compaction", body)

    async def take_compaction_back(self, agent_id: UUID) -> None:
        """Take that wish back, as long as the agent has not begun with it."""
        await self._ask("DELETE", f"/api/agents/{agent_id}/compaction", None)

    async def decide_on_command(
        self,
        agent_id: UUID,
        command: WaitingCommand,
        verdict: Literal["allow", "refuse"],
    ) -> None:
        """Allow or refuse a command that waits for a person.

        ``command`` is one of ``commands`` of the agent.
        """
        body = body_of(
            Verdict, step=command.step, call_id=command.call_id, verdict=verdict
        )
        await self._ask("POST", f"/api/agents/{agent_id}/verdict", body)


def _file(project_id: UUID, name: str) -> str:
    return f"/api/projects/{project_id}/files/{quote(name, safe='')}"


def _link(project_id: UUID, name: str) -> str:
    return f"/api/projects/{project_id}/links/{quote(name, safe='')}"


def _in_project(project_id: UUID | None) -> dict[str, str]:
    return {} if project_id is None else {"project": str(project_id)}
