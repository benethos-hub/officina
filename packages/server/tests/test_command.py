"""The command brings up the whole server and says plainly what is missing."""

from __future__ import annotations

import asyncio
import os
import re
import signal
import subprocess
import sys
from collections.abc import AsyncIterator, Awaitable, Callable
from contextlib import asynccontextmanager
from pathlib import Path
from typing import Any
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from nats.aio.client import Client

from benethos_officina_common.messages import from_bytes
from benethos_officina_common.messaging.events import Event
from benethos_officina_common.messaging.subjects import TASK_CONSUMER, tasks_stream
from benethos_officina_common.messaging.turns import Task
from benethos_officina_common.users import Happened
from benethos_officina_server import service
from benethos_officina_server.command import main
from benethos_officina_server.data.storage import revisions
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.users import sessions
from benethos_officina_server.domain.users.record import Record
from benethos_officina_server.service import serve
from benethos_officina_server.shared.settings import Settings
from benethos_officina_worker.connection.opening import WorkerConnection

PREFIX = "OFFICINA_SERVER_"


@pytest.fixture
def variables(
    tables: str,
    nats_address: str,
    nats_server: tuple[str, str],
    subject_prefix: str,
    free_port: int,
    monkeypatch: pytest.MonkeyPatch,
) -> dict[str, str]:
    """Set every variable of the server for the servers of the tests."""
    user, password = nats_server
    variables = {
        "DATABASE_URL": tables,
        "NATS_ADDRESS": nats_address,
        "NATS_USER": user,
        "NATS_PASSWORD": password,
        "SUBJECT_PREFIX": subject_prefix,
        "STREAM_MAX_BYTES": str(1024 * 1024),
        "PORT": str(free_port),
    }
    for name, value in variables.items():
        monkeypatch.setenv(PREFIX + name, value)
    return variables


@pytest.fixture
def signed_in(variables: dict[str, str], database: Database, let_in: Any) -> Any:
    """Let a user in at the server that is started."""
    return let_in(variables["DATABASE_URL"], int(variables["PORT"]))


@pytest.fixture
def headers(signed_in: Any) -> dict[str, str]:
    headers: dict[str, str] = signed_in.headers
    return headers


@asynccontextmanager
async def _api(
    port: str, headers: dict[str, str] | None = None
) -> AsyncIterator[httpx.AsyncClient]:
    """Wait until the server answers."""
    address = f"http://127.0.0.1:{port}"
    async with httpx.AsyncClient(base_url=address, headers=headers) as api:
        # It takes longer while all the checks run.
        async with asyncio.timeout(60):
            while True:
                try:
                    await api.get("/api/runs")
                    break
                except httpx.TransportError:
                    await asyncio.sleep(0.05)
        yield api


async def _state_of(api: httpx.AsyncClient, run_id: object, state: str) -> None:
    async with asyncio.timeout(5):
        while (await api.get(f"/api/runs/{run_id}")).json()["state"] != state:
            await asyncio.sleep(0.02)


async def test_a_started_server_stores_the_events_of_a_run(
    variables: dict[str, str],
    nats_client: Client,  # Removes the stream at the end.
    worker: WorkerConnection,
    working: Callable[..., Awaitable[UUID]],
    make_event: Callable[..., Event],
    headers: dict[str, str],
) -> None:
    stop = asyncio.Event()
    async with asyncio.timeout(30), asyncio.TaskGroup() as tasks:
        tasks.create_task(serve(Settings(), stop))
        async with _api(variables["PORT"], headers) as api:
            assert (await api.get("/api/runs")).json() == []
            run_id = await working()
            await worker.report(make_event(run_id, 1, "agent_started"))
            await worker.report(make_event(run_id, 2, "agent_finished"))
            await _state_of(api, run_id, "finished")
            events = (await api.get(f"/api/runs/{run_id}/events")).json()
            kinds = [event["kind"] for event in events]
            assert kinds == ["agent_started", "agent_finished"]
        stop.set()


async def test_no_setting_lets_somebody_in_who_is_not_signed_in(
    variables: dict[str, str], nats_client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    # A file of an older server can still hold it.
    monkeypatch.setenv(f"{PREFIX}SIGN_IN_REQUIRED", "false")
    stop = asyncio.Event()
    async with asyncio.timeout(30), asyncio.TaskGroup() as tasks:
        tasks.create_task(serve(Settings(), stop))
        async with _api(variables["PORT"]) as api:
            for path in ("runs", "chats", "projects", "state", "unknown"):
                assert (await api.get(f"/api/{path}")).status_code == 401
            answer = await api.get("/api/session")
            stands = (answer.status_code, answer.json()["state"])
            assert stands == (200, "nobody")
            # The page asks for it. Without a user it names the command for the first.
            assert "users_exist" in answer.json()
        stop.set()


async def test_the_pages_open_at_the_address_of_the_server(
    variables: dict[str, str],
    nats_client: Client,
    headers: dict[str, str],
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    (tmp_path / "dist" / "assets").mkdir(parents=True)
    (tmp_path / "dist" / "index.html").write_text("The page.")
    (tmp_path / "secret.txt").write_text("None of the pages.")
    monkeypatch.setenv(f"{PREFIX}PAGES_FOLDER", str(tmp_path / "dist"))
    port = variables["PORT"]
    stop = asyncio.Event()
    async with asyncio.timeout(30), asyncio.TaskGroup() as tasks:
        tasks.create_task(serve(Settings(), stop))
        async with _api(port, headers) as api:
            assert (await api.get("/")).text == "The page."
            assert (await api.head("/")).headers["content-length"] == "9"
            assert (await api.get("/api/runs")).json() == []
            # No browser sends such a path. So nothing puts it right on the way.
            reader, writer = await asyncio.open_connection("127.0.0.1", int(port))
            asked = f"GET /../secret.txt HTTP/1.1\r\nHost: 127.0.0.1:{port}\r\n"
            writer.write(f"{asked}Connection: close\r\n\r\n".encode())
            answer = (await reader.read()).decode()
            writer.close()
            assert answer.startswith("HTTP/1.1 404")
            assert answer.endswith("There is no page at this address.")
        stop.set()


async def test_nobody_chooses_the_address_that_the_brakes_count(
    variables: dict[str, str], nats_client: Client
) -> None:
    """A proxy says for whom it asks. No setting names one, so none is believed."""
    stop = asyncio.Event()
    body = {"name": "Ada", "password": "a wrong password"}
    async with asyncio.timeout(30), asyncio.TaskGroup() as tasks:
        tasks.create_task(serve(Settings(), stop))
        async with _api(variables["PORT"]) as api:
            found = []
            for number in range(11):
                # Another name each time, so that no name has to wait.
                sent = body | {"name": f"Ada {number}"}
                said = {"X-Forwarded-For": f"192.0.2.{number}"}
                answer = await api.post("/api/session", json=sent, headers=said)
                found.append(answer.status_code)
        stop.set()
    assert found == [403] * 10 + [429]


async def test_a_proxy_that_is_named_says_for_whom_it_asks(
    variables: dict[str, str], nats_client: Client, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setenv(PREFIX + "PROXIES", "127.0.0.1")
    stop = asyncio.Event()
    async with asyncio.timeout(30), asyncio.TaskGroup() as tasks:
        tasks.create_task(serve(Settings(), stop))
        async with _api(variables["PORT"]) as api:

            async def try_from(number: int, address: str) -> int:
                sent = {"name": f"Ada {number}", "password": "a wrong password"}
                # What stood there before the proxy added its part can be made up.
                said = {"X-Forwarded-For": f"203.0.113.{number}, {address}"}
                answer = await api.post("/api/session", json=sent, headers=said)
                return answer.status_code

            found = [await try_from(number, "192.0.2.1") for number in range(11)]
            other = await try_from(20, "192.0.2.2")
        stop.set()
    assert (found, other) == ([403] * 10 + [429], 403)


async def test_the_database_stays_open_until_a_refusal_is_in_the_record(
    variables: dict[str, str],
    database: Database,
    nats_client: Client,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The entry is written after the answer. Here the end of the server is faster."""
    stop, waited_for, written = asyncio.Event(), asyncio.Event(), asyncio.Event()
    note, finish, close = (
        sessions.note_refused,
        sessions.Sessions.finish_record,
        Database.close,
    )
    written_at_the_close = []

    async def late(database: Database, key: str, address: str) -> None:
        await waited_for.wait()
        await note(database, key, address)
        written.set()

    async def finishes(all_sessions: sessions.Sessions, within: float) -> None:
        waited_for.set()
        await finish(all_sessions, within)

    async def closes(database: Database) -> None:
        written_at_the_close.append(written.is_set())
        await close(database)

    monkeypatch.setattr(sessions, "note_refused", late)
    monkeypatch.setattr(sessions.Sessions, "finish_record", finishes)
    monkeypatch.setattr(Database, "close", closes)
    # The machine of the tests can be slow.
    monkeypatch.setattr(service, "_LAST_ENTRIES_SECONDS", 30)
    async with asyncio.timeout(60), asyncio.TaskGroup() as tasks:
        tasks.create_task(serve(Settings(), stop))
        async with _api(variables["PORT"]) as api:
            sent = {"name": "nobody", "password": "a wrong password"}
            assert (await api.post("/api/session", json=sent)).status_code == 403
        stop.set()
    assert written_at_the_close == [True]
    page = await Record(database).page(2)
    assert [one.kind for one in page.entries] == [Happened.REFUSED]


async def test_a_run_that_is_started_becomes_a_task_for_a_worker(
    variables: dict[str, str],
    database: Database,
    nats_client: Client,
    subject_prefix: str,
    headers: dict[str, str],
) -> None:
    stop = asyncio.Event()
    async with asyncio.timeout(30), asyncio.TaskGroup() as tasks:
        tasks.create_task(serve(Settings(), stop))
        async with _api(variables["PORT"], headers) as api:
            answer = await api.post("/api/chats", json={"text": "a text"})
            workers = await nats_client.jetstream().pull_subscribe_bind(
                TASK_CONSUMER, tasks_stream(subject_prefix)
            )
            (message,) = await workers.fetch(1, timeout=5)
        stop.set()
    assert str(from_bytes(Task, message.data).run_id) == answer.json()["runs"][0]["id"]


async def test_a_task_that_nats_lost_is_handed_out_at_the_next_start(
    variables: dict[str, str],
    database: Database,
    nats_client: Client,
    subject_prefix: str,
    headers: dict[str, str],
) -> None:
    jetstream, name = nats_client.jetstream(), tasks_stream(subject_prefix)
    found = []
    for turn in range(2):
        stop = asyncio.Event()
        async with asyncio.timeout(30), asyncio.TaskGroup() as tasks:
            tasks.create_task(serve(Settings(), stop))
            async with _api(variables["PORT"], headers) as api:
                if turn == 0:
                    await api.post("/api/chats", json={"text": "a text"})
                workers = await jetstream.pull_subscribe_bind(TASK_CONSUMER, name)
                (message,) = await workers.fetch(1, timeout=5)
                found.append(from_bytes(Task, message.data))
                await workers.unsubscribe()
            stop.set()
        await jetstream.delete_stream(name)
    assert found[0] == found[1]


async def test_the_command_stops_cleanly_on_a_signal(
    variables: dict[str, str], database: Database, nats_client: Client
) -> None:
    windows = sys.platform == "win32"
    # A process group of its own, so the signal reaches this process only.
    flags = subprocess.CREATE_NEW_PROCESS_GROUP if windows else 0
    process = subprocess.Popen(
        [
            sys.executable,
            "-c",
            "from benethos_officina_server.command import main; main()",
        ]
        + ["serve"],
        stderr=subprocess.PIPE,
        text=True,
        env=os.environ,
        creationflags=flags,
    )
    try:
        async with _api(variables["PORT"]):
            pass
        process.send_signal(signal.CTRL_BREAK_EVENT if windows else signal.SIGTERM)
        _, log = await asyncio.to_thread(process.communicate, timeout=60)
    finally:
        process.kill()
        process.communicate()
    assert process.returncode == 0, log
    assert "Traceback" not in log
    assert variables["NATS_PASSWORD"] not in log


def test_migrate_builds_the_tables(
    variables: dict[str, str],
    empty_postgres_url: str,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", empty_postgres_url)
    assert main(["migrate"]) == 0


def test_the_password_of_a_user_goes_alone_to_the_standard_output(
    variables: dict[str, str],
    database: Database,
    capsys: pytest.CaptureFixture[str],
    caplog: pytest.LogCaptureFixture,
) -> None:
    passwords = []
    for act in ("create-admin", "set-password"):
        assert main(["users", act, "Ada"]) == 0
        said = capsys.readouterr()
        password = said.out.strip()
        assert said.out == f"{password}\n"
        assert re.fullmatch("[a-z2-9]{5}(-[a-z2-9]{5}){3}", password)
        assert password not in said.err + caplog.text
        assert "Ada" in said.err
        passwords.append(password)
    assert passwords[0] != passwords[1]
    # Taking the second factor away prints none.
    assert main(["users", "reset-second-factor", "ada"]) == 0
    said = capsys.readouterr()
    assert (said.out, said.err) == ("", "Ada has no second factor any more.\n")


@pytest.mark.parametrize(
    ("act", "name", "sentence"),
    [
        ("create-admin", "ada", "There is a user with this name already."),
        ("create-admin", " ", "A user needs a name."),
        ("set-password", "Bob", "There is no user with this name."),
        ("reset-second-factor", "Bob", "There is no user with this name."),
    ],
)
def test_a_user_that_is_refused_gives_one_plain_sentence(
    act: str,
    name: str,
    sentence: str,
    variables: dict[str, str],
    database: Database,
    capsys: pytest.CaptureFixture[str],
) -> None:
    assert main(["users", "create-admin", "Ada"]) == 0
    capsys.readouterr()
    assert main(["users", act, name]) == 1
    assert capsys.readouterr() == ("", f"{sentence}\n")


USERS = ["users", "create-admin", "Ada"]


def _refused(command: list[str], capsys: pytest.CaptureFixture[str]) -> str:
    """Return the one sentence with which a command ends."""
    capsys.readouterr()
    assert main(command) == 1
    said = capsys.readouterr()
    assert (said.out, len(said.err.splitlines())) == ("", 1)
    return said.err.strip()


@pytest.mark.parametrize("command", [["serve"], USERS])
def test_a_database_without_its_tables_is_named(
    command: list[str],
    variables: dict[str, str],
    empty_postgres_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    # The tables come first. A server that forgot them ends here too and does not stay.
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", uuid4().hex)
    for address, sentence in (
        (
            empty_postgres_url,
            "The database has no tables. The command migrate makes them.",
        ),
        ("postgresql://127.0.0.1:1/x", "The database cannot be reached."),
    ):
        monkeypatch.setenv(f"{PREFIX}DATABASE_URL", address)
        assert _refused(command, capsys) == sentence


def test_tables_of_another_version_are_named(
    variables: dict[str, str],
    empty_postgres_url: str,
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", empty_postgres_url)
    monkeypatch.setenv(f"{PREFIX}NATS_PASSWORD", uuid4().hex)
    revisions.upgrade(empty_postgres_url)
    older = (
        "The tables of the database are older than this server. The command migrate"
        " brings them up to date."
    )
    # There is one revision so far. So the server is told of a later one.
    with monkeypatch.context() as later:
        later.setattr(revisions, "newest_revision", lambda: "a later one")
        for command in (["serve"], USERS):
            assert _refused(command, capsys) == older
    assert main(["migrate"]) == 0
    other = (
        "The database belongs to another version of the server. Before the alpha no"
        " data is carried over. Make a new database, and the command migrate makes its"
        " tables."
    )
    # No script leads from an earlier state of the first tables to the one of today.
    for revision in ("unknown", "1014"):
        with psycopg.connect(empty_postgres_url) as connection:
            connection.execute(
                "UPDATE alembic_version SET version_num = %s", [revision]
            )
        for command in (["serve"], USERS, ["migrate"]):
            assert _refused(command, capsys) == other


@pytest.mark.parametrize("command", ["serve", "migrate"])
def test_a_missing_variable_is_named(
    command: str, monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for name in list(os.environ):
        if name.startswith(PREFIX):
            monkeypatch.delenv(name)
    monkeypatch.setenv(f"{PREFIX}DATABASE_URL", "postgresql://db.example/x")
    monkeypatch.setenv(f"{PREFIX}NATS_ADDRESS", "nats://nats.example")
    monkeypatch.setenv(f"{PREFIX}NATS_USER", "server")
    assert main([command]) != 0
    text = capsys.readouterr().err
    assert text == f"The variable {PREFIX}NATS_PASSWORD is not set.\n"


@pytest.mark.parametrize(
    ("command", "name", "value", "sentence"),
    [
        ("serve", "PORT", "many", f"The variable {PREFIX}PORT is not valid."),
        ("serve", "HOST", "0.0.0.0", "has to name the address of the page"),
        ("serve", "NATS_PASSWORD", uuid4().hex, "cannot connect to NATS"),
        ("serve", "CONFIG_FOLDER", "no-such-folder", "There is no folder"),
        ("serve", "CREDENTIALS_KEY_FILE", "no-such-file", "key file no-such-file"),
        ("serve", "PAGES_FOLDER", "no-such-folder", "holds no built pages"),
        ("migrate", "DATABASE_URL", "nonsense", "address of the database is not"),
        (
            "migrate",
            "DATABASE_URL",
            "postgresql://127.0.0.1:1/x",
            "database cannot be reached",
        ),
    ],
    # One value is made up anew in every process, so it cannot name its case.
    ids=[
        "port",
        "host",
        "nats-password",
        "config-folder",
        "key-file",
        "pages-folder",
        "address",
        "database",
    ],
)
def test_a_wrong_variable_gives_one_plain_sentence(
    command: str,
    name: str,
    value: str,
    sentence: str,
    variables: dict[str, str],
    monkeypatch: pytest.MonkeyPatch,
    capsys: pytest.CaptureFixture[str],
) -> None:
    monkeypatch.delenv(f"{PREFIX}PUBLIC_ADDRESS", raising=False)
    monkeypatch.setenv(PREFIX + name, value)
    assert main([command]) != 0
    text = capsys.readouterr().err
    assert sentence in text
    assert len(text.splitlines()) == 1
    assert variables["NATS_PASSWORD"] not in text
