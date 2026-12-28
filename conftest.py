"""The servers that the tests of every package share.

A test that asks for a server is skipped when the variable that names it
is not set. The folders under ``containers/`` say how to set one up.
"""

from __future__ import annotations

import os
from collections.abc import Iterator
from pathlib import Path
from urllib.parse import quote
from uuid import uuid4

import psycopg
import pytest
from psycopg import sql

ROOT = Path(__file__).resolve().parent


def _connection_file(variable: str) -> dict[str, str]:
    """Read the file a variable names, or skip the test when it is not set."""
    named = os.environ.get(variable)
    if not named:
        pytest.skip(f"{variable} is not set, see containers/README.md")
    lines = (ROOT / named).read_text(encoding="utf-8").splitlines()
    return dict(line.split("=", 1) for line in lines if line)


@pytest.fixture(scope="session")
def postgres_url() -> Iterator[str]:
    """The address of a new database that is dropped after the test run."""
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
