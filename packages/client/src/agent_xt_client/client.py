"""The client of the HTTP API of the server."""

from __future__ import annotations

from collections.abc import Mapping
from types import TracebackType
from typing import Literal, Self
from urllib.parse import quote
from uuid import UUID

import httpx
from pydantic import BaseModel, TypeAdapter, ValidationError

from agent_xt_common.api import (
    Agent,
    Answer,
    NewCredential,
    NewMessage,
    NewProject,
    NewRun,
    NewRunOfThread,
    NewThread,
    Note,
    NoteText,
    Project,
    ProjectChange,
    ProjectFile,
    ProjectReturn,
    Run,
    RunOfThread,
    Thread,
    ThreadEnd,
    Verdict,
    WaitingCommand,
    WaitingForPerson,
)
from agent_xt_common.lists import Found, HeldLine, Opener, ProjectList, ThreadPage
from agent_xt_common.points import Point, PointWithOriginals
from agent_xt_common.states import ProjectFilter, ThreadFilter
from agent_xt_common.stored_events import Event, StoredEvent

_PROJECTS = TypeAdapter(list[Project])
_FILES = TypeAdapter(list[ProjectFile])
_NOTES = TypeAdapter(list[Note])
_THREADS = TypeAdapter(list[Thread])
_RUNS = TypeAdapter(list[Run])
_RUNS_OF_THREAD = TypeAdapter(list[RunOfThread])
_AGENTS = TypeAdapter(list[Agent])
_EVENTS = TypeAdapter(list[Event])
_POINTS = TypeAdapter(list[Point])
_WAITING = TypeAdapter(list[WaitingForPerson])
_HELD_LINES = TypeAdapter(list[HeldLine])


class ServerError(Exception):
    """The server could not be asked or did not do what it was asked."""


class ServerAwayError(ServerError):
    """The server cannot be reached or does not answer in time."""


class RefusedError(ServerError):
    """The server refused a request. ``status`` is the code of HTTP."""

    def __init__(self, status: int, reason: str) -> None:
        super().__init__(reason)
        self.status = status


class Client:
    """Asks the server. It has a method for each request of the API.

    Every method raises ``ServerAwayError`` or ``RefusedError`` when it fails.
    Use the client with ``async with``, which closes its connections.
    """

    def __init__(
        self,
        address: str = "http://127.0.0.1:8400",
        *,
        timeout: float = 10.0,
        transport: httpx.AsyncBaseTransport | None = None,
    ) -> None:
        self._http = httpx.AsyncClient(
            base_url=address, timeout=timeout, transport=transport
        )

    async def __aenter__(self) -> Self:
        return self

    async def __aexit__(
        self,
        kind: type[BaseException] | None,
        error: BaseException | None,
        trace: TracebackType | None,
    ) -> None:
        await self._http.aclose()

    async def enter_project(self, new: NewProject) -> Project:
        """Enter a project. Its name must be free."""
        answer = await self._ask("POST", "/api/projects", _sent(new))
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
        """Search projects by name and description, and threads by title.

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
        body = _body(ProjectReturn, name=name)
        return Project.model_validate_json(await self._ask("POST", path, body))

    async def project(self, project_id: UUID) -> Project:
        answer = await self._ask("GET", f"/api/projects/{project_id}")
        return Project.model_validate_json(answer)

    async def change_project(self, project_id: UUID, change: ProjectChange) -> Project:
        """Change a project. A field that ``change`` was not given stays."""
        path = f"/api/projects/{project_id}"
        return Project.model_validate_json(
            await self._ask("PATCH", path, _sent(change))
        )

    async def set_credential(
        self, project_id: UUID, secret: str, user: str | None = None
    ) -> Project:
        """Give the server the credential for the remote of a project.

        ``user`` is the name beside it. Many Git servers take any name beside a token.
        No request returns the credential.
        """
        named = {} if user is None else {"user": user}
        body = _body(NewCredential, secret=secret, **named)
        path = f"/api/projects/{project_id}/credential"
        return Project.model_validate_json(await self._ask("PUT", path, body))

    async def remove_credential(self, project_id: UUID) -> Project:
        path = f"/api/projects/{project_id}/credential"
        return Project.model_validate_json(await self._ask("DELETE", path))

    async def files(self, project_id: UUID) -> list[ProjectFile]:
        """Return the newest version of each file, in the order of their names."""
        path = f"/api/projects/{project_id}/files"
        return _FILES.validate_json(await self._ask("GET", path))

    async def save_file(
        self, project_id: UUID, name: str, content: bytes
    ) -> ProjectFile:
        """Save a file. A name that exists gets a new version."""
        path = _file(project_id, name)
        kind = "application/octet-stream"
        return ProjectFile.model_validate_json(
            await self._send("POST", path, content, kind, {})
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

    async def notes(self, project_id: UUID) -> list[Note]:
        """Return the notes of the coordinator in the order of their names."""
        return _NOTES.validate_json(
            await self._ask("GET", f"/api/projects/{project_id}/notes")
        )

    async def write_note(self, project_id: UUID, name: str, text: str) -> Note:
        """Write a note of the coordinator, in place of one with the same name."""
        body = _body(NoteText, text=text)
        path = f"/api/projects/{project_id}/notes/{quote(name, safe='')}"
        return Note.model_validate_json(await self._ask("PUT", path, body))

    async def remove_note(self, project_id: UUID, name: str) -> None:
        path = f"/api/projects/{project_id}/notes/{quote(name, safe='')}"
        await self._ask("DELETE", path)

    async def open_thread(
        self, project_id: UUID, title: str, short: str | None = None
    ) -> Thread:
        """Open a thread in a project.

        ``short`` is a plain word that no other thread of the project has. The
        server makes one from the title when it is missing.
        """
        body = _body(NewThread, title=title, short=short)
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
        body = _body(ThreadEnd, take_result=take_result)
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
        body = _body(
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
        body = _body(NewRun, task=task, type=type)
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

    async def points(self, run_id: UUID) -> list[Point]:
        """Return the points that the agents of a run kept, the oldest first."""
        return _POINTS.validate_json(
            await self._ask("GET", f"/api/runs/{run_id}/points")
        )

    async def points_of_thread(self, thread_id: UUID) -> list[Point]:
        """Return the points that the runs of a thread left, the oldest first."""
        return _POINTS.validate_json(
            await self._ask("GET", f"/api/threads/{thread_id}/points")
        )

    async def point(self, number: int) -> PointWithOriginals:
        """Return one point of the memory and what it was made from."""
        return PointWithOriginals.model_validate_json(
            await self._ask("GET", f"/api/points/{number}")
        )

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
        body = _body(Answer, answer=answer)
        await self._ask("POST", f"/api/agents/{agent_id}/answer", body)

    async def write_to_agent(self, agent_id: UUID, text: str) -> None:
        """Give an agent a message that it takes before its next request."""
        body = _body(NewMessage, text=text)
        await self._ask("POST", f"/api/agents/{agent_id}/messages", body)

    async def decide_on_command(
        self,
        agent_id: UUID,
        command: WaitingCommand,
        verdict: Literal["allow", "refuse"],
    ) -> None:
        """Allow or refuse a command that waits for a person.

        ``command`` is one of ``commands`` of the agent.
        """
        body = _body(
            Verdict, step=command.step, call_id=command.call_id, verdict=verdict
        )
        await self._ask("POST", f"/api/agents/{agent_id}/verdict", body)

    async def _ask(
        self, method: str, path: str, body: bytes | None = None, /, **query: str | int
    ) -> bytes:
        return await self._send(method, path, body, "application/json", query)

    async def _send(
        self,
        method: str,
        path: str,
        body: bytes | None,
        kind: str,
        query: Mapping[str, str | int],
    ) -> bytes:
        try:
            answer = await self._http.request(
                method,
                path,
                params=query,
                content=body,
                headers=None if body is None else {"Content-Type": kind},
            )
        except httpx.TransportError as error:
            raise ServerAwayError(
                f"The server cannot be reached: {type(error).__name__}."
            ) from None
        if not answer.is_success:
            raise RefusedError(answer.status_code, _reason(answer))
        return answer.content


def _file(project_id: UUID, name: str) -> str:
    return f"/api/projects/{project_id}/files/{quote(name, safe='')}"


def _sent(form: BaseModel) -> bytes:
    """Write a form. A field that it was not given is left out."""
    return form.model_dump_json(exclude_unset=True).encode()


def _in_project(project_id: UUID | None) -> dict[str, str]:
    return {} if project_id is None else {"project": str(project_id)}


def _body(form: type[BaseModel], **fields: str | int | None) -> bytes:
    """Build the body of a request. What the API refuses is not sent."""
    try:
        return _sent(form.model_validate(fields))
    except ValidationError as error:
        first = error.errors(include_input=False, include_url=False)[0]
        reason = f"The field {first['loc'][0]} is not valid: {first['msg']}."
        raise RefusedError(422, reason) from None


def _reason(answer: httpx.Response) -> str:
    """Return the sentence of the server, when it gave one."""
    try:
        detail = answer.json()["detail"]
    except (ValueError, KeyError, TypeError):
        detail = None
    if isinstance(detail, str):
        return detail
    return f"The server answered with the status {answer.status_code}."
