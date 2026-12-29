"""The connections of the tests. No test of the agents reaches a model."""

from __future__ import annotations

import asyncio
import json
import os
import socket
import subprocess
import threading
from collections.abc import AsyncIterator, Awaitable, Callable, Iterator
from contextlib import AbstractAsyncContextManager, asynccontextmanager
from dataclasses import dataclass, field
from datetime import UTC, datetime
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any
from uuid import uuid4

import httpx
import nats
import pytest
from nats.aio.client import Client
from nats.js.api import ConsumerConfig, RetentionPolicy
from pydantic_ai.models import Model, override_allow_model_requests
from pydantic_ai.models.function import FunctionModel

from agent_xt_agents.connection.opening import WorkerConnection, connect
from agent_xt_agents.copies.copies import Copies
from agent_xt_agents.copies.repositories import Repositories
from agent_xt_agents.shared.containers import Containers
from agent_xt_agents.shared.marks import Marks
from agent_xt_agents.shared.settings import Settings
from agent_xt_agents.turns.worker import Worker
from agent_xt_common.descriptions.agent_types import CONSOLE_TOOLS
from agent_xt_common.messaging.events import Event, ModelRequested, ModelRequestedData
from agent_xt_common.messaging.subjects import (
    TASK_CONSUMER,
    all_events,
    all_tasks,
    tasks_stream,
)
from agent_xt_server.data.storage.revisions import upgrade
from agent_xt_server.service import serve
from agent_xt_server.shared.settings import Settings as ServerSettings

PREFIX = "AGENT_XT_WORKER_"
TURNED_OFF = ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER")
MODELS = {"default": {"way": "gateway", "name": "small-model"}}
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]


@pytest.fixture(autouse=True)
def no_model_requests() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


class InOnePart(FunctionModel):
    def request_stream(self, *_: Any, **__: Any) -> Any:
        raise NotImplementedError


@dataclass
class Provider:
    """A server on this machine that stands in for a gateway or a provider.

    ``requests`` holds the path, the headers and the body of each request.
    ``answers`` holds what a path answers with. ``refusals`` come before them.
    """

    address: str
    requests: list[tuple[str, dict[str, str], Any]] = field(default_factory=list)
    answers: dict[str, Any] = field(default_factory=dict)
    refusals: list[dict[str, Any]] = field(default_factory=list)


SAID = {"role": "assistant", "content": "Done."}
ANSWERS: dict[str, Any] = {
    "/chat/completions": {
        "id": "1",
        "object": "chat.completion",
        "created": 1,
        "model": "stand-in",
        "choices": [{"index": 0, "finish_reason": "stop", "message": SAID}],
    },
    "/responses": {
        "id": "1",
        "object": "response",
        "created_at": 1,
        "model": "stand-in",
        "status": "completed",
        "output": [
            {
                "id": "2",
                "type": "message",
                "role": "assistant",
                "status": "completed",
                "content": [
                    {"type": "output_text", "text": "Done.", "annotations": []}
                ],
            }
        ],
        "parallel_tool_calls": False,
        "tool_choice": "auto",
        "tools": [],
    },
    "/v1/messages": {
        "id": "1",
        "type": "message",
        "role": "assistant",
        "model": "stand-in",
        "content": [{"type": "text", "text": "Done."}],
        "stop_reason": "end_turn",
        "stop_sequence": None,
        "usage": {"input_tokens": 1, "output_tokens": 1},
    },
}


def _streamed(message: dict[str, Any] | str) -> str:
    """Return an answer of Anthropic as the events of a stream."""
    if isinstance(message, str):
        return message
    begun = message | {"content": [], "stop_reason": None}
    events: list[dict[str, Any]] = [{"type": "message_start", "message": begun}]
    for index, block in enumerate(message["content"]):
        start = {"type": "content_block_start", "index": index, "content_block": block}
        events += [start, {"type": "content_block_stop", "index": index}]
    delta = {"stop_reason": message["stop_reason"], "stop_sequence": None}
    ended = {"type": "message_delta", "delta": delta, "usage": message["usage"]}
    events += [ended, {"type": "message_stop"}]
    return "".join(f"event: {e['type']}\ndata: {json.dumps(e)}\n\n" for e in events)


@pytest.fixture
def provider() -> Iterator[Provider]:
    """A stand-in for a provider. A test of it may let a model send requests."""

    class Handler(BaseHTTPRequestHandler):
        def do_POST(self) -> None:
            path = self.path.partition("?")[0]
            body = self.rfile.read(int(self.headers["Content-Length"]))
            headers = {name.lower(): value for name, value in self.headers.items()}
            asked = json.loads(body)
            standing.requests.append((self.path, headers, asked))
            status, kind = 200, "application/json"
            if standing.refusals:
                status, answer = 400, json.dumps(standing.refusals.pop(0))
            elif asked.get("stream"):
                kind, answer = "text/event-stream", _streamed(standing.answers[path])
            else:
                answer = json.dumps(standing.answers[path])
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(answer.encode())))
            self.end_headers()
            self.wfile.write(answer.encode())

        def log_message(self, format: str, *arguments: Any) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        address = f"http://127.0.0.1:{server.server_port}"
        standing = Provider(address, answers=dict(ANSWERS))
        threading.Thread(target=server.serve_forever, daemon=True).start()
        yield standing
        server.shutdown()


@pytest.fixture
async def worker(
    nats_address: str, nats_worker: tuple[str, str], subject_prefix: str
) -> AsyncIterator[WorkerConnection]:
    """The connection under test, with a short wait."""
    async with connect(
        nats_address, *nats_worker, subject_prefix, timeout=1, patience=0
    ) as connection:
        yield connection


@asynccontextmanager
async def _as_server(address: str, user: str, password: str) -> AsyncIterator[Client]:
    client = await nats.connect(
        address, user=user, password=password, inbox_prefix="_INBOX_SERVER"
    )
    yield client
    await client.close()


@pytest.fixture
async def server(
    nats_address: str, nats_server: tuple[str, str]
) -> AsyncIterator[Client]:
    """A bare connection as the user ``server``."""
    async with _as_server(nats_address, *nats_server) as client:
        yield client


@pytest.fixture
async def stream(server: Client, subject_prefix: str) -> AsyncIterator[str]:
    """The name of a stream that stores the events of the test."""
    name = f"EVENTS_{subject_prefix}"
    await server.jetstream().add_stream(
        name=name, subjects=[all_events(subject_prefix)]
    )
    yield name
    await server.jetstream().delete_stream(name)


@pytest.fixture
def event() -> Event:
    return ModelRequested(
        id=uuid4(),
        run_id=uuid4(),
        agent_id=uuid4(),
        turn=1,
        seq=1,
        time=datetime.now(UTC),
        data=ModelRequestedData(request=1),
    )


@pytest.fixture
async def tasks(server: Client, subject_prefix: str) -> AsyncIterator[str]:
    """The name of a stream of tasks with the consumer of the workers."""
    name = tasks_stream(subject_prefix)
    jetstream = server.jetstream()
    await jetstream.add_stream(
        name=name,
        subjects=[all_tasks(subject_prefix)],
        retention=RetentionPolicy.WORK_QUEUE,
    )
    await jetstream.add_consumer(name, ConsumerConfig(durable_name=TASK_CONSUMER))
    yield name
    await jetstream.delete_stream(name)


@pytest.fixture
def variables(monkeypatch: pytest.MonkeyPatch) -> None:
    """Set the variables of a worker that reaches no server."""
    for name in list(os.environ):
        if name.startswith(PREFIX):
            monkeypatch.delenv(name)
    for name in TURNED_OFF:
        # Set first, so that the end of the test removes what the command sets.
        monkeypatch.setenv(name, "")
        monkeypatch.delenv(name)
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", "nats://127.0.0.1:1")
    monkeypatch.setenv(f"{PREFIX}NATS_USER", "worker")
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", uuid4().hex)
    monkeypatch.setenv(f"{PREFIX}MODELS", json.dumps(MODELS))


@pytest.fixture
def worker_of_the_tests(
    variables: None,
    nats_address: str,
    nats_worker: tuple[str, str],
    subject_prefix: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """Point the worker at the NATS server of the tests."""
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", nats_address)
    monkeypatch.setenv(f"{PREFIX}NATS_USER", nats_worker[0])
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", nats_worker[1])
    monkeypatch.setenv(f"{PREFIX}SUBJECT_PREFIX", subject_prefix)


class WholeServer:
    """A server that runs in the test, with its API."""

    def __init__(self, settings: ServerSettings) -> None:
        self.api = httpx.AsyncClient(base_url=f"http://127.0.0.1:{settings.port}")
        self._settings = settings
        self._stop = asyncio.Event()
        self._serving: asyncio.Task[None] | None = None

    async def start(self) -> None:
        self._stop = asyncio.Event()
        self._serving = asyncio.create_task(serve(self._settings, self._stop))
        async with asyncio.timeout(15):
            while True:
                try:
                    await self.api.get("/api/runs")
                    break
                except httpx.TransportError:
                    await asyncio.sleep(0.05)

    async def stop(self) -> None:
        if self._serving is not None:
            self._stop.set()
            await self._serving
            self._serving = None


@pytest.fixture
def config_folder(tmp_path_factory: pytest.TempPathFactory) -> Path:
    """Types that may spawn others, and one workflow."""
    folder = tmp_path_factory.mktemp("config")
    (folder / "agent-types").mkdir()
    (folder / "workflows").mkdir()
    (folder / "agent-types" / "adviser.md").write_text(
        "---\nname: adviser\ndescription: Advises.\nmodel: default\n---\nAdvise."
    )
    for name, spawns in (
        ("dispatcher", "[helper, reader, adviser]"),
        ("reader", "[helper, reader]"),
        ("helper", "[]"),
        ("lead", "[reader, engineer]"),
    ):
        (folder / "agent-types" / f"{name}.md").write_text(
            f"---\nname: {name}\ndescription: Works as {name}.\nmodel: default\n"
            f"tools: [read_file]\nspawns: {spawns}\n---\nYou are the {name}."
        )
    (folder / "agent-types" / "coordinator.md").write_text(
        "---\nname: coordinator\ndescription: Leads a project.\nmodel: strong\n"
        f"tools: [read_file, list_folder, {', '.join(sorted(CONSOLE_TOOLS))}]\n"
        "---\nYou are the coordinator."
    )
    for name, spawns, place in (
        ("engineer", "[engineer, change-reviewer]", "own"),
        ("change-reviewer", "[]", "parent"),
    ):
        (folder / "agent-types" / f"{name}.md").write_text(
            f"---\nname: {name}\ndescription: Works as {name}.\nmodel: default\n"
            "tools: [read_file, write_file, change_file, run_command]\n"
            f"spawns: {spawns}\nworking_copy: {place}\nchecks: careful\n"
            f"---\nYou are the {name}."
        )
    (folder / "checks").mkdir()
    (folder / "checks" / "careful.md").write_text(
        "---\nname: careful\ndescription: For tests.\nallow: ['(cat|ls|sleep) .*']\n"
        "refuse: ['git push.*']\njudge: default\nperson: false\n---\nBe careful."
    )
    (folder / "workflows" / "read-twice.md").write_text(
        "---\nname: read-twice\ndescription: For hard questions.\nlead: reader\n"
        "---\nRead everything twice."
    )
    return folder


@pytest.fixture
async def whole_server(
    config_folder: Path,
    empty_postgres_url: str,
    nats_address: str,
    nats_server: tuple[str, str],
    subject_prefix: str,
) -> AsyncIterator[WholeServer]:
    await asyncio.to_thread(upgrade, empty_postgres_url)
    with socket.socket() as free:
        free.bind(("127.0.0.1", 0))
        port = free.getsockname()[1]
    user, password = nats_server
    settings = ServerSettings.model_validate(
        {
            "database_url": empty_postgres_url,
            "nats_address": nats_address,
            "nats_user": user,
            "nats_password": password,
            "subject_prefix": subject_prefix,
            "stream_max_bytes": 1024 * 1024,
            "task_confirm_within": 1,
            "config_folder": config_folder,
            "port": port,
        }
    )
    server = WholeServer(settings)
    await server.start()
    yield server
    await server.stop()
    await server.api.aclose()
    async with _as_server(nats_address, *nats_server) as bare:
        for name in ("EVENTS", "TASKS"):
            await bare.jetstream().delete_stream(f"{name}_{subject_prefix}")


@pytest.fixture
def api(whole_server: WholeServer) -> httpx.AsyncClient:
    return whole_server.api


class Line:
    """A thread in a project of its own, used through the API."""

    def __init__(self, api: httpx.AsyncClient, thread_id: str) -> None:
        self._api = api
        self.url = f"/api/threads/{thread_id}"

    async def enter(self, task: str, kind: str = "dispatcher") -> str:
        return await entered(self._api, f"{self.url}/runs", task=task, type=kind)

    async def runs(self) -> list[dict[str, Any]]:
        return list((await self._api.get(f"{self.url}/runs")).json())

    async def ended(self) -> list[str]:
        """Wait until every run has ended and return their states."""
        async with asyncio.timeout(20):
            while True:
                states = [str(one["state"]) for one in await self.runs()]
                if not {"waiting", "opened", "running"} & set(states):
                    return states
                await asyncio.sleep(0.02)

    async def events(self, place: int = -1) -> list[dict[str, Any]]:
        """Return the events of a run, counted as in a list."""
        run = (await self.runs())[place]
        return list((await self._api.get(f"/api/runs/{run['id']}/events")).json())


async def entered(api: httpx.AsyncClient, path: str, **body: Any) -> str:
    """Enter something through the API and return its id."""
    answer = await api.post(path, json=body)
    assert answer.status_code == 201, answer.text
    return str(answer.json()["id"])


@pytest.fixture
def open_line(api: httpx.AsyncClient) -> Callable[..., Awaitable[Line]]:
    """Enter a project with the given fields and open a thread in it.

    Its console hears of nothing unless the fields say so.
    """

    async def open_line(**project: Any) -> Line:
        fields = {"notices": False} | project
        project_id = await entered(api, "/api/projects", **fields)
        path = f"/api/projects/{project_id}/threads"
        return Line(api, await entered(api, path, title="Count"))

    return open_line


@pytest.fixture
def commit_file() -> Callable[[Path, str, str], str]:
    """Commit a file as a person would, and return the commit."""

    def commit(repository: Path, name: str, text: str) -> str:
        def git(*arguments: str) -> str:
            done = subprocess.run(
                ["git", *arguments],
                cwd=repository,
                check=True,
                capture_output=True,
                text=True,
            )
            return done.stdout.strip()

        (repository / name).write_text(text)
        git("add", name)
        author = ("-c", "user.name=A person", "-c", "user.email=person@example.org")
        git(*author, "commit", "--quiet", "--message", f"Write {name}")
        return git("rev-parse", "HEAD")

    return commit


@pytest.fixture
def run_worker(worker_of_the_tests: None) -> RunWorker:
    """Run a worker beside the server, with a stand-in for its model.

    A model function can wait, so that a test acts in the middle of a turn.
    """

    @asynccontextmanager
    async def run(
        answer: Any,
        directory: Path,
        copies: Path | None = None,
        containers: Containers | None = None,
        repositories: Path | None = None,
        searcher: Model | None = None,
        asked_for: list[Marks] | None = None,
    ) -> AsyncIterator[asyncio.Event]:
        def model_for(name: str, marks: Marks) -> Model:
            if asked_for is not None:
                asked_for.append(marks)
            return InOnePart(answer)

        settings = Settings()
        stop = asyncio.Event()
        async with (
            connect(
                settings.nats_address,
                settings.nats_user,
                settings.nats_password.get_secret_value(),
                settings.subject_prefix,
            ) as connection,
            asyncio.TaskGroup() as group,
        ):
            places = Copies(Repositories(directory, repositories), copies, containers)
            search = None if searcher is None else lambda marks: searcher
            worker = Worker(connection, model_for, places, search, task_wait=0.2)
            group.create_task(worker.run(stop))
            yield stop
            stop.set()

    return run
