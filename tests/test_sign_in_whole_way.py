"""The whole way of a user, from the command at the server to the end of a token.

A server of its own runs as a program, and the Python client asks it over HTTP.
"""

from __future__ import annotations

import asyncio
import os
import secrets
import signal
import subprocess
import sys
import time
from base64 import b32decode
from collections.abc import AsyncIterator, Iterator
from contextlib import contextmanager, suppress
from pathlib import Path
from uuid import UUID

import pytest
from cryptography.hazmat.primitives.hashes import SHA1
from cryptography.hazmat.primitives.twofactor.totp import TOTP
from nats.js.errors import NotFoundError
from pydantic import SecretStr

from benethos_officina_client import Client, RefusedError, ServerAwayError
from benethos_officina_common.messaging.subjects import tasks_stream
from benethos_officina_common.projects import NewProject
from benethos_officina_common.users import Access, OwnAccess, Proof, Role
from benethos_officina_server.data.messaging.connection import connect
from benethos_officina_server.data.messaging.stream import stream_name

ROOT = Path(__file__).resolve().parent.parent
PROGRAM = "from benethos_officina_server.command import main; raise SystemExit(main())"
STEP = 30
BO = "another password of my own"
# How a program is started so that a signal reaches it alone, and that signal. Only an
# ``if`` keeps the check of the types from looking for names that Linux does not have.
if sys.platform == "win32":
    APART, STOP = subprocess.CREATE_NEW_PROCESS_GROUP, signal.CTRL_BREAK_EVENT
else:
    APART, STOP = 0, signal.SIGTERM


def _command(*words: str) -> str:
    """Run a command at the server and return what it prints."""
    done = subprocess.run(
        [sys.executable, "-c", PROGRAM, *words],
        capture_output=True,
        text=True,
        check=False,
        timeout=60,
    )
    # The output of ``users`` is a password. So only the other side is shown.
    assert done.returncode == 0, done.stderr
    return done.stdout.strip()


@pytest.fixture
def address(
    empty_postgres_url: str,
    nats_address: str,
    nats_server: tuple[str, str],
    subject_prefix: str,
    free_port: int,
    tmp_path: Path,
    monkeypatch: pytest.MonkeyPatch,
) -> str:
    """The address of the server. Its variables are set, and it does not run yet."""
    key = tmp_path / "key"
    key.write_text(secrets.token_hex(32), encoding="utf-8")
    key.chmod(0o600)
    for name, value in {
        "DATABASE_URL": empty_postgres_url,
        "NATS_ADDRESS": nats_address,
        "NATS_USER": nats_server[0],
        "NATS_PASSWORD": nats_server[1],
        "SUBJECT_PREFIX": subject_prefix,
        "STREAM_MAX_BYTES": str(1024 * 1024),
        "CONFIG_FOLDER": str(ROOT / "config"),
        "CREDENTIALS_KEY_FILE": str(key),
        "PORT": str(free_port),
    }.items():
        monkeypatch.setenv(f"OFFICINA_SERVER_{name}", value)
    return f"http://127.0.0.1:{free_port}"


@contextmanager
def _serving(log: Path) -> Iterator[None]:
    """Run the server as a program of its own, and stop it as a person does."""
    with log.open("w", encoding="utf-8") as written:
        server = subprocess.Popen(
            [sys.executable, "-c", PROGRAM, "serve"],
            stderr=written,
            env=os.environ,
            creationflags=APART,
        )
        try:
            yield
            server.send_signal(STOP)
            assert server.wait(60) == 0
        finally:
            server.kill()
            server.wait()


@pytest.fixture
async def log(
    address: str,
    nats_address: str,
    nats_server: tuple[str, str],
    subject_prefix: str,
    tmp_path: Path,
) -> AsyncIterator[Path]:
    """The log of the server, which runs. Its streams go at the end."""
    file = tmp_path / "log"
    _command("migrate")
    with _serving(file):
        async with Client(address) as client, asyncio.timeout(60):
            while True:
                with suppress(ServerAwayError):
                    await client.session()
                    break
                await asyncio.sleep(0.1)
        yield file
    async with connect(nats_address, *nats_server) as nats:
        for name in (stream_name(subject_prefix), tasks_stream(subject_prefix)):
            with suppress(NotFoundError):
                await nats.jetstream().delete_stream(name)


class App:
    """An app that shows codes. It gives each one once, as the server takes it."""

    def __init__(self, secret: str) -> None:
        self._maker = TOTP(b32decode(secret), 6, SHA1(), STEP)
        # The server takes the code before the current one, and the one after it.
        self._next = int(time.time()) // STEP - 1

    async def code(self) -> str:
        while self._next > int(time.time()) // STEP + 1:
            await asyncio.sleep(0.2)
        self._next += 1
        return self._maker.generate((self._next - 1) * STEP).decode()


async def _refused(client: Client, what: str = "projects") -> int:
    """Return how the server refuses to list something."""
    with pytest.raises(RefusedError) as refused:
        await getattr(client, what)()
    return refused.value.status


class Ada:
    """The first user, who is an administrator, with what a person keeps."""

    password = "a password of my own"

    def __init__(self, client: Client) -> None:
        self.client = client
        self.secrets: list[str] = [self.password]
        self._codes: list[str] = []

    async def come_in(self) -> None:
        """The command makes the first user, who chooses a password."""
        first = _command("users", "create-admin", "Ada")
        self.secrets.append(first)
        assert (await self.client.sign_in("Ada", first)).state == "password_due"
        assert await _refused(self.client) == 403
        done = await self.client.change_password(self.password)
        assert done.state == "signed_in"

    async def add_a_second_factor(self) -> None:
        """Add an app, and sign in with it."""
        proof = Proof(password=SecretStr(self.password))
        begun = await self.client.begin_app(proof)
        app = App(begun.secret)
        codes = (await self.client.add_app("a phone", await app.code())).codes
        assert codes is not None
        self._codes = codes
        self.secrets += [begun.secret, *codes]
        await self.client.sign_out()
        waits = await self.client.sign_in("Ada", self.password)
        assert waits.state == "second_factor_due"
        assert waits.ways == ["code", "recovery_code"]
        assert await _refused(self.client) == 401
        done = await self.client.show_second_factor(code=await app.code())
        assert done.state == "signed_in"

    def proof(self) -> Proof:
        """A recovery code each time, so that nothing waits for the next one."""
        code = SecretStr(self._codes.pop())
        return Proof(password=SecretStr(self.password), recovery_code=code)

    async def come_back(self) -> None:
        """The way back in for one who lost everything."""
        again = _command("users", "set-password", "ada")
        self.secrets.append(again)
        assert _command("users", "reset-second-factor", "ada") == ""
        assert await _refused(self.client) == 401
        assert (await self.client.sign_in("Ada", again)).state == "password_due"
        await self.client.change_password(self.password)
        kinds = [one.kind for one in (await self.client.own_sign_ins()).entries]
        assert kinds[:4] == [
            "password_changed",
            "signed_in",
            "factors_taken_away",
            "one_time_password_given",
        ]


async def _make_bo(ada: Ada, bo: Client) -> UUID:
    """Make another user, who is an administrator for a while."""
    made = await ada.client.make_user("Bo", ada.proof())
    ada.secrets.append(made.password)
    await bo.sign_in("Bo", made.password)
    await bo.change_password(BO)
    assert await _refused(bo, "users") == 403
    user_id = made.user.id
    await ada.client.give_role(user_id, Role.ADMINISTRATOR, ada.proof())
    assert [one.name for one in (await bo.users()).users] == ["Ada", "Bo"]
    await ada.client.give_role(user_id, Role.USER, ada.proof())
    assert await _refused(bo, "users") == 403
    return user_id


async def test_the_whole_way_of_two_users(address: str, log: Path) -> None:
    async with Client(address) as client, Client(address) as bo:
        assert not (await client.session()).users_exist
        assert await _refused(client) == 401
        ada = Ada(client)
        await ada.come_in()
        project = await client.enter_project(NewProject(name="parking"))
        await ada.add_a_second_factor()
        user_id = await _make_bo(ada, bo)

        # A program with a token, until its user is switched off.
        made = await bo.make_token("a trial", 1, Proof(password=SecretStr(BO)))
        async with Client(address, token=made.value) as program:
            # A project is for its owner, until the owner gives an access.
            assert await program.projects() == []
            await client.give_access_to_project(project.id, user_id, Access.READ)
            [shared] = await program.projects()
            assert (shared.id, shared.access) == (project.id, OwnAccess.READ)
            assert (await program.own_user()).name == "Bo"
            assert await _refused(program, "tokens") == 403
            off = await client.switch_user_off(user_id)
            assert (off.state, off.sessions, off.tokens) == ("switched_off", 0, [])
            assert await _refused(program) == 401
        assert await _refused(bo) == 401
        with pytest.raises(RefusedError):
            await bo.sign_in("Bo", BO)
        await ada.come_back()
    said = log.read_text(encoding="utf-8")
    assert "Traceback" not in said
    for secret in (*ada.secrets, BO, made.value):
        assert secret not in said
