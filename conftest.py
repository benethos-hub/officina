"""What the tests of every package share.

A test that asks for a server or for the image for commands is skipped when
the variable that names it is not set. The folders under ``containers/`` say
how to set one up.
"""

from __future__ import annotations

import os
import subprocess
import sys
from asyncio import AbstractEventLoop, SelectorEventLoop, new_event_loop
from collections.abc import Callable, Iterator
from contextlib import contextmanager
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

ROOT = Path(__file__).resolve().parent


def pytest_asyncio_loop_factories() -> dict[str, Callable[[], AbstractEventLoop]]:
    """Name the event loop of the tests.

    The asynchronous side of psycopg does not work with the default loop of
    Windows.
    """
    if sys.platform == "win32":
        return {"selector": SelectorEventLoop}
    return {"default": new_event_loop}


def _connection_file(variable: str) -> dict[str, str]:
    """Read the file a variable names, or skip the test when it is not set."""
    named = os.environ.get(variable)
    if not named:
        pytest.skip(f"{variable} is not set, see containers/README.md")
    lines = (ROOT / named).read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if line)


@contextmanager
def _new_database() -> Iterator[str]:
    """Create a database with a random name and drop it at the end."""
    values = _connection_file("AGENT_XT_POSTGRES_TESTS")
    user = quote(values["POSTGRES_USER"], safe="")
    password = quote(values["POSTGRES_PASSWORD"], safe="")
    server = (
        f"postgresql://{user}:{password}"
        f"@{values['POSTGRES_HOST']}:{values['POSTGRES_PORT']}"
    )
    name = f"tests_{uuid4().hex}"
    with psycopg.connect(f"{server}/postgres", autocommit=True) as connection:
        connection.execute(sql.SQL("CREATE DATABASE {}").format(sql.Identifier(name)))
        try:
            yield f"{server}/{name}"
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
    return _connection_file("AGENT_XT_NATS_TESTS")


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
def image_for_commands() -> str:
    """The name of the image in which the commands of an agent run."""
    name = os.environ.get("AGENT_XT_CONTAINER_TESTS")
    if not name:
        pytest.skip("AGENT_XT_CONTAINER_TESTS is not set, see containers/README.md")
    return name
