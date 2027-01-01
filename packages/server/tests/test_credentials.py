"""A credential goes in through the API and comes out for a worker alone."""

from __future__ import annotations

import asyncio
import logging
import secrets
from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import AsyncClient, Response

from benethos_officina_common.messages import TurnOver, from_bytes, to_bytes
from benethos_officina_common.messaging.credentials import (
    AskCredential,
    Credential,
    CredentialGiven,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.credentials import (
    CredentialRefusedError,
    Credentials,
    Seal,
)
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Live

ADDRESS = "https://git.example/team/parking"
OTHER_SITE = {"Origin": "https://other.example"}


@pytest.fixture
def secret() -> str:
    return secrets.token_urlsafe(24)


@pytest.fixture
def credential(secret: str) -> Credential:
    return Credential.model_validate_json(f'{{"user": "one", "secret": "{secret}"}}')


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking", "Parking", remote=ADDRESS)


@pytest.fixture
def begin(
    project: Project, threads: Threads, work: Callable[[UUID], Awaitable[Any]]
) -> Callable[..., Awaitable[AskCredential]]:
    """Begin a run of the project. Return what its worker asks for the agent."""

    async def begin(kind: str = "engineer") -> AskCredential:
        thread = await threads.open(project.id, "Count", None)
        family = await work(await threads.enter(thread.id, "a", kind))
        return AskCredential(agent_id=family.root, turn=1, address=ADDRESS, use="agent")

    return begin


async def test_no_answer_holds_the_credential(
    api: AsyncClient,
    project: Project,
    secret: str,
    tables: str,
    caplog: pytest.LogCaptureFixture,
) -> None:
    caplog.set_level(logging.DEBUG)
    url = f"/api/projects/{project.id}"
    answers: list[Response] = []

    async def ask(method: str, path: str, **sent: Any) -> Response:
        answers.append(await api.request(method, path, **sent))
        return answers[-1]

    assert (await ask("GET", url)).json()["has_credential"] is False
    stored = await ask("PUT", f"{url}/credential", json={"secret": secret})
    assert (stored.status_code, stored.json()["has_credential"]) == (200, True)
    # A second one takes its place.
    await ask("PUT", f"{url}/credential", json={"user": "one", "secret": secret})
    assert (await ask("GET", url)).json() == stored.json()
    assert (await ask("GET", "/api/projects")).json() == [stored.json()]
    for wrong in (
        {"secret": f"{secret} "},
        {"secret": f"{secret}\n"},
        {"secret": secret, "user": "a:b"},
        {"secret": [secret]},
        {"secret": secret, "more": secret},
        {"password": secret},
        secret,
    ):
        answer = await ask("PUT", f"{url}/credential", json=wrong)
        assert answer.status_code == 422
    broken = await ask("PUT", f"{url}/credential", content=f'{{"secret": "{secret}')
    assert broken.status_code == 422
    # A person who takes the wrong form gives it away to nobody either.
    assert (await ask("PATCH", url, json={"secret": secret})).status_code == 422
    assert (await ask("GET", f"{url}/credential")).status_code == 405
    for _ in range(2):
        removed = await ask("DELETE", f"{url}/credential")
        assert (removed.status_code, removed.json()["has_credential"]) == (200, False)
    assert all(secret not in answer.text for answer in answers)
    assert secret not in caplog.text


async def test_the_database_holds_it_encrypted(
    credentials: Credentials, project: Project, credential: Credential, tables: str
) -> None:
    await credentials.keep(project.id, credential)
    with psycopg.connect(tables) as connection:
        ((sealed,),) = connection.execute(
            "SELECT sealed FROM project_credentials"
        ).fetchall()
    assert credential.secret.get_secret_value().encode() not in bytes(sealed)
    assert credential.user.encode() not in bytes(sealed)


async def test_a_removal_that_waited_for_the_storing_removes_it(
    credentials: Credentials,
    database: Database,
    project: Project,
    credential: Credential,
    tables: str,
) -> None:
    async with asyncio.timeout(20), asyncio.TaskGroup() as group:
        async with database.transaction() as data:
            await data.projects.lock(project.id)
            # Both wait for the project, one behind the other.
            group.create_task(credentials.keep(project.id, credential))
            await _waiting(tables, 1)
            removal = group.create_task(credentials.remove(project.id))
            await _waiting(tables, 2)
    assert removal.result().has_credential is False
    async with database.transaction() as data:
        assert await data.credentials.of_project(project.id) is None
        steps = await data.project_steps.some(project.id, None, 2)
    assert [one.what for one in steps] == ["credential_removed", "credential_set"]


async def _waiting(tables: str, wanted: int) -> None:
    """Wait until so many connections of the database wait for a lock."""
    query = (
        "SELECT count(*) FROM pg_stat_activity"
        " WHERE datname = current_database() AND wait_event_type = 'Lock'"
    )
    with psycopg.connect(tables, autocommit=True) as connection:
        while connection.execute(query).fetchone() != (wanted,):
            await asyncio.sleep(0.02)


@pytest.mark.parametrize(
    ("changed", "address"),
    [
        # The row of another project with the same remote.
        (
            "UPDATE project_credentials SET sealed = (SELECT sealed"
            " FROM project_credentials WHERE project_id = %(other)s)"
            " WHERE project_id = %(one)s",
            ADDRESS,
        ),
        # The remote of the project is another one in the table alone.
        (
            "UPDATE projects SET remote = %(address)s WHERE id = %(one)s",
            "https://git.example/team/other",
        ),
    ],
)
async def test_a_credential_opens_for_its_project_and_remote_alone(
    changed: str,
    address: str,
    credentials: Credentials,
    projects: Projects,
    project: Project,
    begin: Callable[..., Awaitable[AskCredential]],
    credential: Credential,
    tables: str,
) -> None:
    other = await projects.enter("other", "Other", remote=ADDRESS)
    for one in (project, other):
        await credentials.keep(one.id, credential)
    asked = await begin()
    assert await credentials.ask(asked) == CredentialGiven(credential=credential)
    values = {"one": project.id, "other": other.id, "address": address}
    with psycopg.connect(tables, autocommit=True) as connection:
        connection.execute(changed, values)
    answer = await credentials.ask(asked.model_copy(update={"address": address}))
    assert isinstance(answer, NotAllowed)
    assert "cannot read the credential" in answer.reason


async def test_what_cannot_have_a_credential_is_refused(
    api: AsyncClient, projects: Projects, project: Project, secret: str
) -> None:
    bare = await projects.enter("reading")
    sent = {"secret": secret}
    answer = await api.put(f"/api/projects/{bare.id}/credential", json=sent)
    assert (answer.status_code, answer.json()["detail"]) == (
        409,
        "The project names no remote.",
    )
    unknown = f"/api/projects/{uuid4()}/credential"
    assert (await api.put(unknown, json=sent)).status_code == 404
    assert (await api.delete(unknown)).status_code == 404
    url = f"/api/projects/{project.id}/credential"
    for method in ("PUT", "DELETE"):
        answer = await api.request(method, url, json=sent, headers=OTHER_SITE)
        assert answer.status_code == 403


async def test_a_server_without_a_key_stores_none(
    database: Database, live: Live, project: Project, credential: Credential
) -> None:
    with pytest.raises(CredentialRefusedError, match="no key to encrypt"):
        await Credentials(database, live, None).keep(project.id, credential, by=uuid4())


async def test_a_worker_gets_it_while_it_has_the_turn(
    credentials: Credentials,
    project: Project,
    credential: Credential,
    begin: Callable[..., Awaitable[AskCredential]],
) -> None:
    ask = await begin()
    # A remote can be open to everyone.
    assert await credentials.ask(ask) == CredentialGiven(credential=None)
    await credentials.keep(project.id, credential)
    given = await credentials.ask(ask)
    assert given == CredentialGiven(credential=credential)
    # It survives the way over NATS, and no text of the form shows it.
    assert from_bytes(CredentialGiven, to_bytes(given)) == given
    assert credential.secret.get_secret_value() not in f"{given} {given!r}"
    for stale in ({"turn": 2}, {"agent_id": uuid4()}):
        assert await credentials.ask(ask.model_copy(update=stale)) == TurnOver()


async def test_an_agent_without_the_remote_gets_none(
    credentials: Credentials,
    project: Project,
    credential: Credential,
    begin: Callable[..., Awaitable[AskCredential]],
) -> None:
    await credentials.keep(project.id, credential)
    ask = await begin("reader")
    assert await credentials.ask(ask) == NotAllowed(
        reason="The type reader does not work with the remote."
    )
    # Its worker still fetches before the run begins.
    fetch = ask.model_copy(update={"use": "fetch"})
    assert await credentials.ask(fetch) == CredentialGiven(credential=credential)


async def test_a_credential_reaches_no_other_address(
    projects: Projects,
    credentials: Credentials,
    project: Project,
    credential: Credential,
    begin: Callable[..., Awaitable[AskCredential]],
) -> None:
    await credentials.keep(project.id, credential)
    ask = await begin()
    # A change that names the same address leaves it.
    same = await projects.change(project.id, remote=ADDRESS, description="Cars.")
    assert same.has_credential
    other = "https://git.example/team/other"
    assert not (await projects.change(project.id, remote=other)).has_credential
    gone = NotAllowed(reason="The project has no such remote any more.")
    assert await credentials.ask(ask) == gone
    asked = ask.model_copy(update={"address": other})
    assert await credentials.ask(asked) == CredentialGiven(credential=None)
    await projects.change(project.id, remote=None)
    assert await credentials.ask(ask) == gone


async def test_a_lost_key_is_said_plainly(
    database: Database,
    live: Live,
    credentials: Credentials,
    project: Project,
    credential: Credential,
    begin: Callable[..., Awaitable[AskCredential]],
) -> None:
    await credentials.keep(project.id, credential)
    ask = await begin()
    for seal in (None, Seal(secrets.token_bytes(32))):
        answer = await Credentials(database, live, seal).ask(ask)
        assert isinstance(answer, NotAllowed)
        assert "enter it again" in answer.reason
