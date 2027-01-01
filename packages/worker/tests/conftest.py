"""The connections of the tests. No test of the agents reaches a model."""

from __future__ import annotations

import asyncio
import json
import os
import re
import secrets
import subprocess
import sys
from base64 import b64encode
from collections.abc import AsyncIterator, Awaitable, Callable, Generator, Iterator
from concurrent.futures import ThreadPoolExecutor
from contextlib import AbstractAsyncContextManager, asynccontextmanager, suppress
from dataclasses import asdict, dataclass, field
from datetime import UTC, datetime
from functools import partial
from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
from pathlib import Path
from typing import Any, Self
from uuid import uuid4

if sys.platform == "win32":
    import _winapi

import httpx
import nats
import pytest
from nats.aio.client import Client
from nats.js.api import ConsumerConfig, RetentionPolicy
from nats.js.errors import NotFoundError
from pydantic import SecretStr
from pydantic_ai.messages import (
    BinaryImage,
    ModelMessage,
    ModelRequest,
    ModelResponse,
    TextPart,
    ToolCallPart,
    ToolReturnPart,
    UserPromptPart,
)
from pydantic_ai.models import Model, override_allow_model_requests
from pydantic_ai.models.function import AgentInfo

from answering import answer_beside
from benethos_officina_common.descriptions.agent_types import CONSOLE_TOOLS
from benethos_officina_common.messages import answer_from_bytes
from benethos_officina_common.messaging.credentials import Credential
from benethos_officina_common.messaging.event_data import ModelRequestedData
from benethos_officina_common.messaging.events import Event, ModelRequested
from benethos_officina_common.messaging.subjects import (
    TASK_CONSUMER,
    all_events,
    all_tasks,
    tasks_stream,
)
from benethos_officina_common.messaging.turns import ANY_TASK, AnyTask
from benethos_officina_server.data.storage.revisions import upgrade
from benethos_officina_server.service import serve
from benethos_officina_server.shared.settings import Settings as ServerSettings
from benethos_officina_worker.connection.opening import WorkerConnection, connect
from benethos_officina_worker.copies.copies import Copies
from benethos_officina_worker.copies.repositories import Repositories
from benethos_officina_worker.reading.program.main import prepared
from benethos_officina_worker.shared.containers import Containers
from benethos_officina_worker.shared.marks import Marks
from benethos_officina_worker.shared.settings import Settings
from benethos_officina_worker.turns.worker import Worker
from example_config import CONFIG
from given_copies import make_repository
from given_messages import given
from one_part import InOnePart
from running_git import run_git

PREFIX = "OFFICINA_WORKER_"
TURNED_OFF = ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER")
MODELS = {"default": {"way": "gateway", "name": "small-model"}}
RunWorker = Callable[..., AbstractAsyncContextManager[asyncio.Event]]


@pytest.fixture(autouse=True)
def no_model_requests() -> Iterator[None]:
    with override_allow_model_requests(False):
        yield


class OpenedHere(Containers):
    """Opens files in the process of the test. No container runs."""

    def __init__(self) -> None:
        super().__init__("no-image")
        self.opened = 0

    def ask_about(self, content: bytes, *arguments: str) -> tuple[int, bytes]:
        self.opened += 1
        # The program stands in front of the file. Its length comes behind the program,
        # and then the page that is asked for.
        length, *page = map(int, arguments[arguments.index("-c") + 2 :])
        answer, data = prepared(content[length:], *page)
        return 0, json.dumps(asdict(answer)).encode() + b"\n" + data


@pytest.fixture
def opened_here() -> OpenedHere:
    return OpenedHere()


@dataclass
class Provider:
    """A server on this machine that stands in for a gateway or a provider.

    ``requests`` holds the path, the headers and the body of each request.
    ``answers`` holds what a path answers with. ``refusals`` come before them, with the
    status ``refused_with``.
    """

    address: str
    requests: list[tuple[str, dict[str, str], Any]] = field(default_factory=list)
    answers: dict[str, Any] = field(default_factory=dict)
    refusals: list[dict[str, Any]] = field(default_factory=list)
    refused_with: int = 400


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
                status = standing.refused_with
                answer = json.dumps(standing.refusals.pop(0))
            elif asked.get("stream"):
                kind, answer = "text/event-stream", _streamed(standing.answers[path])
            else:
                answer = json.dumps(standing.answers[path])
            self.send_response(status)
            self.send_header("Content-Type", kind)
            self.send_header("Content-Length", str(len(answer.encode())))
            # The libraries of the providers would ask again by themselves.
            self.send_header("x-should-retry", "false")
            self.end_headers()
            self.wfile.write(answer.encode())

        def log_message(self, format: str, *arguments: Any) -> None:
            pass

    with ThreadingHTTPServer(("127.0.0.1", 0), Handler) as server:
        address = f"http://127.0.0.1:{server.server_port}"
        standing = Provider(address, answers=dict(ANSWERS))
        answer_beside(server)
        yield standing
        server.shutdown()


class GitRemote:
    """A Git server on this machine that asks for a credential.

    Git itself answers. This only checks who asks. ``repository`` is a bare one with
    the address ``address``. One that is ``public`` answers everybody.
    """

    def __init__(
        self, folder: Path, host: str = "127.0.0.1", public: bool = False
    ) -> None:
        self.public = public
        self.user, self.secret = "one", secrets.token_urlsafe(24)
        self.repository = folder / "parking.git"
        self.repository.mkdir()
        subprocess.run(
            [
                "git",
                "init",
                "--quiet",
                "--bare",
                "--initial-branch=main",
                "parking.git",
            ],
            cwd=folder,
            check=True,
        )
        # How many requests came with the credential and without it.
        self.signed_in = self.refused = 0
        self._folder = folder
        self._server = ThreadingHTTPServer((host, 0), self._handler())
        self.host = f"{host}:{self._server.server_port}"
        self.address = f"http://{self.host}/parking.git"

    def __enter__(self) -> Self:
        answer_beside(self._server)
        return self

    def __exit__(self, *_: object) -> None:
        self._server.shutdown()
        self._server.server_close()

    @property
    def credential(self) -> Credential:
        return Credential(user=self.user, secret=SecretStr(self.secret))

    def git(self, *arguments: str) -> str:
        """Run Git in the bare repository."""
        return run_git(self.repository, *arguments)

    def take(self, folder: Path, *branches: str) -> None:
        """Take branches from a repository of the test, as if somebody pushed them."""
        self.git("fetch", "--quiet", str(folder), *(f"+{b}:{b}" for b in branches))

    def _handler(self) -> type[BaseHTTPRequestHandler]:
        remote = self
        pair = b64encode(f"{self.user}:{self.secret}".encode()).decode()

        class Handler(BaseHTTPRequestHandler):
            def do_GET(self) -> None:
                if (
                    not remote.public
                    and self.headers["Authorization"] != f"Basic {pair}"
                ):
                    remote.refused += 1
                    self.send_response(401)
                    self.send_header("WWW-Authenticate", "Basic")
                    self.send_header("Content-Length", "0")
                    self.end_headers()
                    return
                remote.signed_in += 1
                self._ask_git()

            def do_POST(self) -> None:
                self.do_GET()

            def _ask_git(self) -> None:
                path, _, query = self.path.partition("?")
                size = int(self.headers["Content-Length"] or 0)
                done = subprocess.run(
                    ["git", "http-backend"],
                    env=os.environ
                    | {
                        "GIT_PROJECT_ROOT": str(remote._folder),
                        "GIT_HTTP_EXPORT_ALL": "1",
                        "REQUEST_METHOD": self.command,
                        "PATH_INFO": path,
                        "QUERY_STRING": query,
                        "REMOTE_USER": remote.user,
                        "CONTENT_TYPE": self.headers["Content-Type"] or "",
                        "CONTENT_LENGTH": str(size),
                        "HTTP_CONTENT_ENCODING": self.headers["Content-Encoding"] or "",
                        "GIT_PROTOCOL": self.headers["Git-Protocol"] or "",
                    },
                    input=self.rfile.read(size),
                    capture_output=True,
                    check=False,
                )
                head, _, body = done.stdout.partition(b"\r\n\r\n")
                fields = dict(
                    line.split(": ", 1) for line in head.decode().split("\r\n")
                )
                self.send_response(int(fields.pop("Status", "200").split()[0]))
                for name, value in fields.items():
                    self.send_header(name, value)
                self.send_header("Content-Length", str(len(body)))
                self.end_headers()
                self.wfile.write(body)

            def log_message(self, format: str, *arguments: Any) -> None:
                pass

        return Handler


@pytest.fixture
def git_remote(git_remote_at: Callable[[str], GitRemote]) -> Iterator[GitRemote]:
    """An empty repository at a Git server that asks for a credential."""
    with git_remote_at("127.0.0.1") as remote:
        yield remote


@pytest.fixture
def remote_for_containers(
    sandbox_image: str, git_remote_at: Callable[[str], GitRemote]
) -> Iterator[GitRemote]:
    """The same at an address that this machine and a container both reach."""
    form = "{{(index .IPAM.Config 0).Gateway}}"
    words = ["docker", "network", "inspect", "bridge", "--format", form]
    found = subprocess.run(words, check=True, capture_output=True, text=True)
    with git_remote_at(found.stdout.strip()) as remote:
        yield remote


@pytest.fixture
def git_remote_at(tmp_path: Path) -> Callable[..., GitRemote]:
    """Make such a server at another address of this machine."""

    def at(host: str, public: bool = False) -> GitRemote:
        folder = tmp_path / "remotes"
        folder.mkdir()
        return GitRemote(folder, host, public)

    return at


@pytest.fixture
def without_tls() -> list[str]:
    """The hosts whose remotes the server takes without TLS. A test can name some."""
    return []


@pytest.fixture
async def worker(
    nats_address: str, nats_worker: tuple[str, str], subject_prefix: str
) -> AsyncIterator[WorkerConnection]:
    """The connection under test. It does not ask a second time.

    The long wait only ends a test that hangs.
    """
    async with connect(
        nats_address, *nats_worker, subject_prefix, timeout=30, patience=0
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
        data=given(ModelRequestedData, request=1),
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
        # Who asks through ``api``.
        self.user: dict[str, str] | None = None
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


WORKING_TOOLS = (
    "read_file",
    "write_file",
    "change_file",
    "run_command",
    "list_project_files",
    "read_project_file",
    "fetch_project_file",
    "save_text",
    "save_result",
)


def pytest_configure(config: pytest.Config) -> None:
    for about in (
        "example_config: the server of the test reads the config of the repository",
        "confirm_within(seconds): a task goes to another worker after that time",
    ):
        config.addinivalue_line("markers", about)


@pytest.fixture
def config_folder(
    request: pytest.FixtureRequest, tmp_path_factory: pytest.TempPathFactory
) -> Path:
    """Types that may spawn others, and one workflow.

    A test with the mark ``example_config`` gets those of the repository.
    """
    if request.node.get_closest_marker("example_config"):
        return CONFIG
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
        ("chat-partner", "[]"),
    ):
        reads = ", read_project_file" if name == "chat-partner" else ""
        (folder / "agent-types" / f"{name}.md").write_text(
            f"---\nname: {name}\ndescription: Works as {name}.\nmodel: default\n"
            f"tools: [read_file{reads}]\nspawns: {spawns}\n---\nYou are the {name}."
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
            f"tools: [{', '.join(WORKING_TOOLS)}]\n"
            f"spawns: {spawns}\nworkplace: {place}\nchecks: careful\n"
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
    request: pytest.FixtureRequest,
    config_folder: Path,
    without_tls: list[str],
    tmp_path_factory: pytest.TempPathFactory,
    empty_postgres_url: str,
    nats_address: str,
    nats_server: tuple[str, str],
    subject_prefix: str,
    free_port: int,
    let_in: Any,
) -> AsyncIterator[WholeServer]:
    """The server of a test.

    A busy machine can hold the process of a test up for a second and more. Its worker
    is silent then. So a task is not soon taken from it, unless the mark
    ``confirm_within`` says so. A test needs that when it loses a worker.
    """
    mark = request.node.get_closest_marker("confirm_within")
    await asyncio.to_thread(upgrade, empty_postgres_url)
    user, password = nats_server
    signed_in = let_in(empty_postgres_url, free_port)
    key_file = tmp_path_factory.mktemp("key") / "key"
    key_file.write_text(secrets.token_hex(32))
    settings = ServerSettings.model_validate(
        {
            "database_url": empty_postgres_url,
            "nats_address": nats_address,
            "nats_user": user,
            "nats_password": password,
            "subject_prefix": subject_prefix,
            "stream_max_bytes": 1024 * 1024,
            "task_confirm_within": mark.args[0] if mark else 30,
            "config_folder": config_folder,
            "credentials_key_file": key_file,
            "remotes_without_tls": without_tls,
            "port": free_port,
        }
    )
    server = WholeServer(settings)
    server.user = signed_in.user
    server.api.headers.update(signed_in.headers)
    await server.start()
    yield server
    await server.stop()
    await server.api.aclose()
    async with _as_server(nats_address, *nats_server) as bare:
        for name in ("EVENTS", "TASKS"):
            await bare.jetstream().delete_stream(f"{name}_{subject_prefix}")


@pytest.fixture
def tasks_left(
    server: Client, subject_prefix: str
) -> Callable[[], Awaitable[list[AnyTask]]]:
    """Return the tasks that no worker has confirmed. NATS keeps no other one."""

    async def left() -> list[AnyTask]:
        jetstream, name = server.jetstream(), tasks_stream(subject_prefix)
        state = (await jetstream.stream_info(name)).state
        found = []
        for number in range(state.first_seq, state.last_seq + 1):
            with suppress(NotFoundError):
                data = (await jetstream.get_msg(name, number)).data
                found.append(answer_from_bytes(ANY_TASK, data or b""))
        return found

    return left


@pytest.fixture
def api(whole_server: WholeServer) -> httpx.AsyncClient:
    return whole_server.api


class Line:
    """A thread in a project of its own, used through the API."""

    def __init__(self, api: httpx.AsyncClient, project: str, thread_id: str) -> None:
        self._api = api
        self.url = f"/api/threads/{thread_id}"
        # The one with a lasting name, when the project gives its threads one.
        self.branch = f"officina/{project}/count_{thread_id}"

    async def enter(self, task: str, kind: str = "dispatcher") -> str:
        return await entered(self._api, f"{self.url}/runs", task=task, type=kind)

    async def runs(self) -> list[dict[str, Any]]:
        return list((await self._api.get(f"{self.url}/runs")).json())

    async def ended(self) -> list[str]:
        """Wait until every run has ended and return their states."""
        # Runs with containers take long while all the checks run at once.
        async with asyncio.timeout(240):
            while True:
                states = [str(one["state"]) for one in await self.runs()]
                if not {"waiting", "opened", "running"} & set(states):
                    return states
                await asyncio.sleep(0.02)

    async def events(self, place: int = -1) -> list[dict[str, Any]]:
        """Return the events of a run, counted as in a list."""
        run = (await self.runs())[place]
        # Without a number the server gives the first hundred.
        path, most = f"/api/runs/{run['id']}/events", {"limit": 1000}
        return list((await self._api.get(path, params=most)).json())


async def entered(api: httpx.AsyncClient, path: str, **body: Any) -> str:
    """Enter something through the API and return its id."""
    answer = await api.post(path, json=body)
    assert answer.status_code == 201, answer.text
    return str(answer.json()["id"])


# What an agent does, one answer of its model after another. It gets what its last calls
# gave back. A plain text ends its work.
Call = tuple[str, dict[str, Any]]
Play = Generator[list[Call] | str, str]


class Cast:
    """Stands in for the model of every agent. A play belongs to one task."""

    def __init__(self, coordinator: list[Callable[[str], Play]]) -> None:
        self.plays: dict[str, Callable[[str], Play]] = {}
        # One for each run of the console, in their order.
        self._coordinator = coordinator
        self._under_way: dict[str, Play] = {}
        # How many pictures the model saw with each request.
        self.pictures: list[int] = []

    def __call__(self, messages: list[ModelMessage], info: AgentInfo) -> ModelResponse:
        told = _prompt(messages[0])
        self.pictures.append(
            sum(
                isinstance(item, BinaryImage)
                for message in messages
                for part in message.parts
                if isinstance(part, ToolReturnPart)
                for item in part.content_items()
            )
        )
        if not any(isinstance(one, ModelResponse) for one in messages):
            leads = any(
                one.name in {"end_run", "end_fold"} for one in info.output_tools
            )
            play = self._coordinator.pop(0) if leads else self._play_for(told)
            self._under_way[told] = play(told)
            step = next(self._under_way[told])
        else:
            step = self._under_way[told].send(_given_back(messages[-1]))
        if isinstance(step, str):
            return ModelResponse([TextPart(step)])
        return ModelResponse([ToolCallPart(*call) for call in step])

    def _play_for(self, told: str) -> Callable[[str], Play]:
        (play,) = [play for task, play in self.plays.items() if told.endswith(task)]
        return play


def _prompt(first: ModelMessage) -> str:
    assert isinstance(first, ModelRequest)
    return "\n".join(
        str(one.content) for one in first.parts if isinstance(one, UserPromptPart)
    )


def _given_back(last: ModelMessage) -> str:
    return "\n\n".join(
        str(one.content) for one in last.parts if isinstance(one, ToolReturnPart)
    )


@pytest.fixture
def make_cast() -> type[Cast]:
    """Make a stand-in for all models, with a play for each run of the console."""
    return Cast


async def entered_on(api: httpx.AsyncClient, folder: Path, **fields: Any) -> str:
    """Enter a project that works in a folder which is there already.

    The server names the repository of a project, so the folder gets that name too, as
    a link. Without a remote the project asks for an empty repository. A worker finds
    the folder and makes none.
    """
    late = None
    if "remote" not in fields:
        # An empty repository takes no branch to start from at its entry.
        late = fields.pop("start_branch", None)
        fields = {"makes_repository": True} | fields
    project_id = await entered(api, "/api/projects", **fields)
    if late is not None:
        changed = {"start_branch": late}
        answer = await api.patch(f"/api/projects/{project_id}", json=changed)
        assert answer.status_code == 200, answer.text
    link = folder.parent / f"{fields['name']}_{project_id}"
    if sys.platform == "win32":
        # A junction needs no right that a symbolic link needs there.
        _winapi.CreateJunction(str(folder), str(link))
    else:
        link.symlink_to(folder, target_is_directory=True)
    return project_id


@pytest.fixture
def enter_on(api: httpx.AsyncClient) -> Callable[..., Awaitable[str]]:
    return partial(entered_on, api)


@pytest.fixture
def open_line(api: httpx.AsyncClient) -> Callable[..., Awaitable[Line]]:
    """Enter a project with the given fields and open a thread in it.

    ``repository`` is the folder that it works in. Its console hears of nothing unless
    the fields say so.
    """

    async def open_line(repository: Path | None = None, **project: Any) -> Line:
        fields = {"notices": False} | project
        if repository is None:
            project_id = await entered(api, "/api/projects", **fields)
        else:
            project_id = await entered_on(api, repository, **fields)
        path = f"/api/projects/{project_id}/threads"
        thread_id = await entered(api, path, title="Count")
        return Line(api, f"{fields['name']}_{project_id}", thread_id)

    return open_line


@pytest.fixture
def begin_on(api: httpx.AsyncClient) -> Callable[..., Awaitable[str]]:
    """Enter a run on what lies in a folder now, and return its id.

    The folder becomes a repository when it is none. Each run has a thread of its own.
    """

    async def begin(folder: Path, task: str, type: str = "dispatcher") -> str:
        if not (folder / ".git").exists():
            await asyncio.to_thread(make_repository, folder)
        name = re.sub("[^a-z0-9]+", "-", folder.name.lower())
        listed = (await api.get("/api/projects")).json()
        project = next((one["id"] for one in listed if one["name"] == name), None)
        if project is None:
            project = await entered_on(api, folder, name=name, notices=False)
        path = f"/api/projects/{project}/threads"
        thread = await entered(api, path, title="Count")
        return await entered(api, f"/api/threads/{thread}/runs", task=task, type=type)

    return begin


@pytest.fixture
def commit_file() -> Callable[[Path, str, str], str]:
    """Commit a file as a person would, and return the commit."""

    def commit(repository: Path, name: str, text: str) -> str:
        (repository / name).write_text(text, encoding="utf-8")
        run_git(repository, "add", name)
        author = ("-c", "user.name=A person", "-c", "user.email=person@example.org")
        message = f"Write {name}"
        run_git(repository, *author, "commit", "--quiet", "--message", message)
        return run_git(repository, "rev-parse", "HEAD")

    return commit


class _Threads:
    """The threads that the workers of a test start.

    A call that is cancelled leaves its thread behind, and that thread can still start a
    container. So the last worker of a test ends after its threads. What a test then
    removes does not come back.
    """

    def __init__(self) -> None:
        self._workers = 0

    @asynccontextmanager
    async def waited_for(self) -> AsyncIterator[None]:
        loop = asyncio.get_running_loop()
        if not self._workers:
            self._pool = ThreadPoolExecutor()
            loop.set_default_executor(self._pool)
        self._workers += 1
        try:
            yield
        finally:
            self._workers -= 1
            if not self._workers:
                loop.set_default_executor(ThreadPoolExecutor())
                await asyncio.to_thread(self._pool.shutdown)


@pytest.fixture
async def containers(
    api: httpx.AsyncClient, sandbox_image: str
) -> AsyncIterator[Containers]:
    """The sandboxes of the agents. None of them stays, however a test ends."""
    containers = Containers(sandbox_image)
    yield containers
    for run in (await api.get("/api/runs")).json():
        for agent in (await api.get(f"/api/runs/{run['id']}/agents")).json():
            containers.remove(f"officina-{agent['id'].replace('-', '')}")


@pytest.fixture
def run_worker(
    worker_of_the_tests: None, tmp_path_factory: pytest.TempPathFactory
) -> RunWorker:
    """Run a worker beside the server, with a stand-in for its model.

    A model function can wait, so that a test acts in the middle of a turn. The
    repositories are those beside ``directory``, unless a test names a folder of them.
    A ``bare`` one has neither repositories nor a folder for workplaces.
    """

    threads = _Threads()

    @asynccontextmanager
    async def run(
        answer: Any,
        directory: Path,
        copies: Path | None = None,
        containers: Containers | None = None,
        repositories: Path | None = None,
        searcher: Model | None = None,
        asked_for: list[Marks] | None = None,
        *,
        bare: bool = False,
    ) -> AsyncIterator[asyncio.Event]:
        def model_for(name: str, marks: Marks) -> Model:
            if asked_for is not None:
                asked_for.append(marks)
            return InOnePart(answer)

        settings = Settings()
        stop = asyncio.Event()
        async with (
            threads.waited_for(),
            connect(
                settings.nats_address,
                settings.nats_user,
                settings.nats_password.get_secret_value(),
                settings.subject_prefix,
            ) as connection,
            asyncio.TaskGroup() as group,
        ):
            if bare:
                places = Copies(Repositories(), None)
            else:
                below = copies or tmp_path_factory.mktemp("copies")
                found = Repositories(repositories or directory.parent)
                places = Copies(found, below, containers)
            search = None if searcher is None else lambda marks: searcher
            worker = Worker(
                connection,
                model_for,
                places,
                search,
                task_wait=0.2,
            )
            group.create_task(worker.run(stop))
            yield stop
            stop.set()

    return run
