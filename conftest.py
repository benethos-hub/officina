"""What the tests of every package share.

A test that asks for a server or for the image of the sandbox is skipped when
the variable that names it is not set. The folders under ``containers/`` say
how to set one up. With the variable ``OFFICINA_NO_SKIPS`` a skipped test fails.

The message of a failed test shows no password and no token of these servers.
"""

from __future__ import annotations

import base64
import hashlib
import os
import secrets
import socket
import subprocess
import sys
import time
from asyncio import AbstractEventLoop, SelectorEventLoop, new_event_loop
from collections.abc import Callable, Generator, Iterator
from contextlib import contextmanager
from dataclasses import dataclass, field
from pathlib import Path
from typing import Any
from urllib.parse import quote
from uuid import UUID, uuid4

import httpx
import psycopg
import pytest
from psycopg import sql
from pydantic import SecretStr

ROOT = Path(__file__).resolve().parent

# After a commit, a merge or a fetch Git starts a maintenance that outlives the command.
# It would still write into a folder that is removed by then. The settings stand in a
# file, since the Git that takes a push drops those in other variables.
os.environ["GIT_CONFIG_GLOBAL"] = str(ROOT / "tests" / "settings-of-git")

# The passwords and tokens of the test servers that this process has read.
_SECRETS: set[str] = set()


def _without_secrets(text: str) -> str:
    # The longer one first, since it can hold a shorter one.
    for secret in sorted(_SECRETS, key=len, reverse=True):
        text = text.replace(secret, "<hidden>")
    return text


class _WithSecret(str):
    """A text that can hold a secret. Its representation is without it.

    The message of a failed test shows the values of fixtures and cuts a long one in
    the middle. So a secret is gone before that.
    """

    __slots__ = ()

    def __repr__(self) -> str:
        return repr(_without_secrets(self))


def pytest_asyncio_loop_factories() -> dict[str, Callable[[], AbstractEventLoop]]:
    """Name the event loop of the tests.

    The asynchronous side of psycopg does not work with the default loop of
    Windows.
    """
    if sys.platform == "win32":
        return {"selector": SelectorEventLoop}
    return {"default": new_event_loop}


def pytest_xdist_auto_num_workers() -> int:
    """Say how many processes share the tests, when nobody asks for a number.

    The workflow on GitHub calls pytest without options, and a runner there has four
    processors. On other machines the tests run one after another.
    """
    return 4 if "GITHUB_ACTIONS" in os.environ else 0


# A test gets a mark for what it starts, by the fixture that it asks for.
MARKS = {
    "sandbox_image": "sandbox",
    "git_server": "git_server",
    "whole_server": "whole_server",
}


def pytest_addoption(parser: pytest.Parser) -> None:
    """Add what names one part of the tests, such as ``2/3`` for the second of three.

    The other one says whether projects are private. Both are no variables, since a test
    that starts pytest itself would hand those on.
    """
    parser.addoption("--part", help="run one part of the tests, such as 2/3")
    parser.addoption(
        "--projects",
        choices=("private", "open"),
        help="let projects be private or open to everybody, where a test names neither",
    )


def pytest_configure(config: pytest.Config) -> None:
    """Turn the switch of the server for private projects, when a run names a side."""
    if side := config.getoption("projects"):
        # This file is also copied to a folder without the packages.
        from benethos_officina_server.shared import places

        pytest.MonkeyPatch().setattr(places, "_PRIVATE", side == "private")


@pytest.hookimpl(tryfirst=True)
def pytest_collection_modifyitems(
    config: pytest.Config, items: list[pytest.Item]
) -> None:
    """Mark the tests, and keep those of one part when a run is cut into parts.

    Every third test is in one of three parts, so each gets its share of a slow file.
    """
    for item in items:
        # A value that a test is given can have the name of a fixture.
        given = getattr(getattr(item, "callspec", None), "params", {})
        for name in MARKS.keys() & set(getattr(item, "fixturenames", ())) - set(given):
            item.add_marker(MARKS[name])
    if named := config.getoption("part"):
        part, parts = (int(number) for number in named.split("/"))
        if not 1 <= part <= parts:
            raise pytest.UsageError(f"--part names no part: {named}")
        kept = items[part - 1 :: parts]
        chosen = set(kept)
        config.hook.pytest_deselected(items=[one for one in items if one not in chosen])
        items[:] = kept


@pytest.hookimpl(wrapper=True)
def pytest_runtest_makereport() -> Generator[
    None, pytest.TestReport, pytest.TestReport
]:
    """Hide the secrets in a report. Let a skipped test fail, when none may be."""
    report = yield
    # What a traceback or a captured output holds as plain text.
    report.sections = [(name, _without_secrets(one)) for name, one in report.sections]
    if report.longrepr is not None and not isinstance(report.longrepr, tuple):
        told = str(report.longrepr)
        if (hidden := _without_secrets(told)) != told:
            report.longrepr = hidden
    if report.skipped and os.environ.get("OFFICINA_NO_SKIPS"):
        # A test that is expected to fail counts as skipped too.
        if not hasattr(report, "wasxfail"):
            report.outcome = "failed"
            report.longrepr = f"OFFICINA_NO_SKIPS is set. {report.longrepr}"
    return report


def _connection_file(variable: str) -> dict[str, str]:
    """Read the file a variable names, or skip the test when it is not set."""
    named = os.environ.get(variable)
    if not named:
        pytest.skip(f"{variable} is not set, see containers/README.md")
    lines = (ROOT / named).read_text(encoding="utf-8").splitlines()
    values = dict(line.split("=", 1) for line in lines if line)
    for name, value in values.items():
        if value and name.endswith(("PASSWORD", "TOKEN")):
            # An address holds a password in its quoted form.
            _SECRETS.update((value, quote(value, safe="")))
    return {name: _WithSecret(value) for name, value in values.items()}


@contextmanager
def _new_database() -> Iterator[str]:
    """Create a database with a random name and drop it at the end."""
    values = _connection_file("OFFICINA_POSTGRES_TESTS")
    user = quote(values["POSTGRES_USER"], safe="")
    password = quote(values["POSTGRES_PASSWORD"], safe="")
    server = _WithSecret(
        f"postgresql://{user}:{password}"
        f"@{values['POSTGRES_HOST']}:{values['POSTGRES_PORT']}"
    )
    name = f"tests_{uuid4().hex}"
    first = _WithSecret(f"{server}/postgres")
    with psycopg.connect(first, autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield _WithSecret(f"{server}/{name}")
        finally:
            # FORCE ends connections that a failed test left open.
            connection.execute(
                sql.SQL("DROP DATABASE {} WITH (FORCE)").format(sql.Identifier(name))
            )


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """The address of the database that the tests of one run share."""
    with _new_database() as url:
        yield url


@pytest.fixture
def empty_postgres_url() -> Iterator[str]:
    """The address of an empty database for one test."""
    with _new_database() as url:
        yield url


@pytest.fixture(scope="session")
def nats_values() -> dict[str, str]:
    """What the file of the NATS server says."""
    return _connection_file("OFFICINA_NATS_TESTS")


@pytest.fixture(scope="session")
def nats_address(nats_values: dict[str, str]) -> str:
    return nats_values["NATS_ADDRESS"]


@pytest.fixture(scope="session")
def nats_worker(nats_values: dict[str, str]) -> tuple[str, str]:
    """The name and the password of the user ``worker``."""
    return nats_values["NATS_WORKER_USER"], nats_values["NATS_WORKER_PASSWORD"]


@pytest.fixture(scope="session")
def nats_server(nats_values: dict[str, str]) -> tuple[str, str]:
    """The name and the password of the user ``server``."""
    return nats_values["NATS_SERVER_USER"], nats_values["NATS_SERVER_PASSWORD"]


@pytest.fixture
def subject_prefix() -> str:
    """The first token of the subjects of one test."""
    return f"t{uuid4().hex}"


@pytest.fixture
def trial_repository(tmp_path: Path) -> Path:
    """A small repository of its own, with one gap that a task can name."""
    path = tmp_path / "trial-repository"
    make = ROOT / "trial-repository" / "make.py"
    author = ("--name", "Trial", "--address", "trial@example.org")
    subprocess.run([sys.executable, make, path, *author], check=True)
    return path


@pytest.fixture(scope="session")
def sandbox_image(tmp_path_factory: pytest.TempPathFactory) -> str:
    """The name of the image of the sandbox.

    The first test that asks for it removes what a broken-off round left behind.
    """
    name = os.environ.get("OFFICINA_SANDBOX_TESTS")
    if not name:
        pytest.skip("OFFICINA_SANDBOX_TESTS is not set, see containers/README.md")
    # This file is also copied to a folder without the others.
    from leftover_sandboxes import remove_left_over

    remove_left_over(name, tmp_path_factory.getbasetemp())
    return name


@dataclass(frozen=True)
class GitServer:
    """The Git server of the tests, as one user of it.

    A password and a token are kept as ``SecretStr``, so that no message of a failed
    test shows them.
    """

    address: str
    user: str
    password: SecretStr
    # The repository that the set-up made, and the token that is limited to it.
    repository: str
    token: SecretStr

    def ask(
        self,
        method: str,
        path: str,
        body: dict[str, Any] | None = None,
        *,
        token: SecretStr | None = None,
    ) -> httpx.Response:
        """Ask the API with a token, or with the password when none is given."""
        # The settings of the machine for a proxy do not apply.
        with httpx.Client(trust_env=False, timeout=30) as client:
            return client.request(
                method,
                f"{self.address}/api/v1{path}",
                json=body,
                headers={"Authorization": self._credential(token or self.password)},
            )

    def get(self, method: str, path: str, *rest: Any, **more: Any) -> Any:
        """Ask the API and return the content of an answer that is no refusal."""
        answer = self.ask(method, path, *rest, **more)
        if answer.is_error:
            # The headers of the request hold a credential.
            pytest.fail(f"{method} {path} gave {answer.status_code}.", pytrace=False)
        return answer.json()

    @contextmanager
    def new_repository(self) -> Iterator[str]:
        """Make a private repository with a random name and remove it at the end.

        It is removed by the name that was given to it here. Nothing looks for
        repositories by a list or a pattern, so no other one can be hit.
        """
        name = f"t{uuid4().hex}"
        self.get("POST", "/user/repos", {"name": name, "private": True})
        try:
            yield name
        finally:
            gone = self.ask("DELETE", f"/repos/{self.user}/{name}")
            if gone.is_error:
                pytest.fail(
                    f"The repository {name} was not removed: {gone.status_code}.",
                    pytrace=False,
                )

    def new_token(self, repository: str) -> SecretStr:
        """Make a token that reads and changes one repository alone."""
        wanted = {
            "name": f"t{uuid4().hex}",
            "scopes": ["write:repository"],
            "repositories": [{"owner": self.user, "name": repository}],
        }
        made = self.get("POST", f"/users/{self.user}/tokens", wanted)
        return SecretStr(made["sha1"])

    def remote(self, repository: str) -> str:
        """The address of a repository for Git. It holds no credential."""
        return f"{self.address}/{self.user}/{repository}.git"

    def git(
        self, folder: Path, *arguments: str, token: SecretStr
    ) -> subprocess.CompletedProcess[str]:
        """Run Git with a token and with no settings of this machine."""
        environment = {
            name: value
            for name, value in os.environ.items()
            if not name.startswith("GIT_")
        }
        # Git reads the token from its environment. A command line would show it.
        environment |= {
            "GIT_CONFIG_NOSYSTEM": "1",
            "GIT_CONFIG_GLOBAL": os.environ["GIT_CONFIG_GLOBAL"],
            "GIT_TERMINAL_PROMPT": "0",
            "GIT_CONFIG_COUNT": "1",
            "GIT_CONFIG_KEY_0": "http.extraHeader",
            "GIT_CONFIG_VALUE_0": f"Authorization: {self._credential(token)}",
        }
        return subprocess.run(
            ["git", *arguments],
            cwd=folder,
            env=environment,
            capture_output=True,
            text=True,
            check=False,
            timeout=60,
        )

    def wait_for_branch(
        self, repository: str, branch: str, *, seconds: float = 5
    ) -> None:
        """Wait until the API knows a branch that was pushed.

        Git is done earlier. A request to merge the branch is refused until then.
        """
        path = f"/repos/{self.user}/{repository}/branches/{branch}"
        end = time.monotonic() + seconds
        while (status := self.ask("GET", path).status_code) != 200:
            if status != 404:
                pytest.fail(f"GET {path} gave {status}.", pytrace=False)
            if time.monotonic() > end:
                pytest.fail(
                    f"The API did not know the branch {branch} of {repository} "
                    f"after {seconds} seconds.",
                    pytrace=False,
                )
            time.sleep(0.1)

    def _credential(self, secret: SecretStr) -> str:
        pair = f"{self.user}:{secret.get_secret_value()}"
        return "Basic " + base64.b64encode(pair.encode()).decode()


@pytest.fixture(scope="session")
def git_server() -> GitServer:
    """The Git server that a test can push to."""
    values = _connection_file("OFFICINA_GIT_SERVER_TESTS")
    return GitServer(
        address=values["GIT_SERVER_ADDRESS"],
        user=values["GIT_SERVER_USER"],
        password=SecretStr(values["GIT_SERVER_PASSWORD"]),
        repository=values["GIT_SERVER_REPOSITORY"],
        token=SecretStr(values["GIT_SERVER_TOKEN"]),
    )


@dataclass(frozen=True)
class SignedIn:
    """Who asks in a test: a user as the API names one, or nobody."""

    user_id: UUID | None = None
    user: dict[str, str] | None = None
    # What the browser of the user sends with each request.
    headers: dict[str, str] = field(default_factory=dict)


@pytest.fixture
def free_port() -> Iterator[int]:
    """A port for the server that a test starts.

    On Linux the test keeps the port for itself until it ends. Its socket does not
    listen, and with this option a server can listen beside it. No other program gets
    the port in between. Elsewhere the port is let go at once, since a second socket is
    refused there.
    """
    with socket.socket() as kept:
        if sys.platform == "linux":
            kept.setsockopt(socket.SOL_SOCKET, socket.SO_REUSEADDR, 1)
        kept.bind(("127.0.0.1", 0))
        port: int = kept.getsockname()[1]
        if sys.platform != "linux":
            kept.close()
        yield port


@pytest.fixture(scope="session")
def let_in() -> Callable[..., SignedIn]:
    """Write a user and a session into the database of a test.

    It passes the sign-in by, since most tests are about something else. No password is
    hashed, so that they do not wait for it. A port belongs to a server that listens.
    With ``nobody`` it lets nobody in, for a test that signs in by itself. A second user
    of a test needs a name of their own.
    """

    def let_in(
        url: str,
        port: int | None = None,
        *,
        name: str = "Pat",
        role: str = "administrator",
        nobody: bool = False,
    ) -> SignedIn:
        if nobody:
            return SignedIn()
        secret, user = secrets.token_urlsafe(32), uuid4()
        with psycopg.connect(url) as connection:
            connection.execute(
                "INSERT INTO users (id, name, name_key, role, active, password_hash,"
                " password_set_at)"
                " VALUES (%s, %s, %s, %s, true, '', now())",
                (user, name, name.casefold(), role),
            )
            connection.execute(
                "INSERT INTO sessions (id, user_id, secret_hash, browser, begun_at,"
                " used_at) VALUES (%s, %s, %s, 'a test', now(), now())",
                (uuid4(), user, hashlib.sha256(secret.encode()).digest()),
            )
        suffix, place = ("", "") if port is None else (f"_{port}", f":{port}")
        headers = {
            "Cookie": f"officina_session{suffix}={secret}",
            "Origin": f"http://127.0.0.1{place}",
        }
        return SignedIn(user, {"id": str(user), "name": name}, headers)

    return let_in
