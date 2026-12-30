"""A person sees what the server read, its workers and what none of them can do."""

from __future__ import annotations

import asyncio
import time
from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient
from nats.aio.client import Client

from benethos_officina_common.descriptions.checks import Check
from benethos_officina_common.messaging.signs import (
    WORKER_SIGN_INTERVAL,
    WORKER_SIGN_LASTS,
    Below,
    WorkerSign,
)
from benethos_officina_common.states import FilePlace
from benethos_officina_server.data.storage.revisions import newest_revision
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.workers import Workers
from benethos_officina_server.intake.signs import take_worker_signs
from benethos_officina_worker.connection.opening import WorkerConnection

# What the types of the catalog below need.
EVERYTHING: dict[str, Any] = {
    "models": ("default", "judge"),
    "searches_web": True,
    "runs_commands": True,
    "reaches_disk": True,
    "repositories": Below(names=(), whole=True),
    "folders": Below(names=(), whole=True),
}
NOTHING: dict[str, Any] = {
    "models": (),
    "searches_web": False,
    "runs_commands": False,
    "reaches_disk": False,
    "repositories": None,
    "folders": None,
}


@pytest.fixture
def catalog(catalog: Catalog) -> Catalog:
    """The first type searches, and another one runs commands past a judge."""
    root, helper = catalog.root, catalog.type("helper")
    assert helper is not None
    check = Check(
        name="careful",
        description="Asks a judge.",
        allow=(),
        refuse=(),
        judge="judge",
        person=False,
        instructions="Judge.",
    )
    runs = {"tools": ("run_command",), "workplace": "own", "checks": "careful"}
    return Catalog(
        [
            root.model_copy(update={"tools": ("search_web",)}),
            helper.model_copy(update=runs),
        ],
        checks=[check],
    )


@pytest.fixture
def later(monkeypatch: pytest.MonkeyPatch) -> Any:
    """Let seconds go by for whoever asks how much time has passed."""
    now = [0.0]
    clock = time.monotonic
    monkeypatch.setattr(
        "benethos_officina_server.domain.workers.time.monotonic",
        lambda: clock() + now[0],
    )

    def pass_by(seconds: float) -> None:
        now[0] += seconds

    return pass_by


def _sign(**fields: Any) -> WorkerSign:
    return WorkerSign(**{"worker_id": uuid4()} | EVERYTHING | fields)


async def _missing(api: AsyncClient) -> dict[tuple[str, str | None], Any]:
    """Return who needs what no worker can do."""
    state = (await api.get("/api/state")).json()
    return {
        (one["ability"], one["name"]): one["types"]
        + [project["name"] for project in one["projects"]]
        for one in state["missing"]
    }


async def test_the_server_shows_what_it_read(api: AsyncClient) -> None:
    told = (await api.get("/api/config")).json()
    assert [one["name"] for one in told["agent_types"]] == ["dispatcher", "helper"]
    first = told["agent_types"][0]
    assert (first["model"], first["tools"]) == ("default", ["search_web"])
    assert first["instructions"] == "Read what the task needs."
    assert told["workflows"] == []
    assert [(one["name"], one["judge"]) for one in told["checks"]] == [
        ("careful", "judge")
    ]


async def test_the_state_of_a_server_without_nats_and_workers(api: AsyncClient) -> None:
    state = (await api.get("/api/state")).json()
    assert state["database_revision"] == state["newest_revision"] == newest_revision()
    assert state["nats_answers"] is False
    assert (state["tasks_waiting"], state["tasks_at_work"]) == (None, None)
    # A worker may not have been heard yet.
    assert (state["workers"], state["missing"]) == ([], None)


async def test_a_worker_is_there_until_it_leaves_or_is_silent(
    api: AsyncClient, workers: Workers, later: Any
) -> None:
    first, second = _sign(), _sign(**NOTHING)
    for sign in (first, second, first):
        await workers.take(sign)
    told = (await api.get("/api/state")).json()["workers"]
    assert [one["id"] for one in told] == [
        str(first.worker_id),
        str(second.worker_id),
    ]
    assert told[0]["models"] == ["default", "judge"]
    assert told[0]["can"] == ["search", "commands", "disk", "repository", "folder"]
    assert (told[1]["models"], told[1]["can"]) == ([], [])
    assert told[0]["first_seen_at"] < told[0]["last_seen_at"]

    later(WORKER_SIGN_LASTS - 5)
    await workers.take(second)
    later(10)
    assert [one.sign for one in workers.there()] == [second]
    await workers.take(second.model_copy(update={"leaves": True}))
    assert workers.there() == []


async def test_what_no_worker_can_do(
    api: AsyncClient, workers: Workers, projects: Projects, later: Any
) -> None:
    link: Any = {"repository": "lot", "folders": ("plans",)}
    await projects.enter("parking", **link, coordinator_model="strong")
    await projects.enter("on-a-disk", files_at=FilePlace.DISK)
    # Nobody works in it.
    old = await projects.enter("old", repository="old")
    await projects.archive(old.id)
    later(WORKER_SIGN_INTERVAL * 2)
    assert await _missing(api) == {
        ("model", "default"): ["dispatcher", "helper"],
        ("model", "judge"): ["helper"],
        ("model", "strong"): ["parking"],
        ("search", None): ["dispatcher"],
        ("commands", None): ["helper"],
        ("disk", None): ["on-a-disk"],
        ("repository", "lot"): ["parking"],
        ("folder", "plans"): ["parking"],
    }
    await workers.take(_sign())
    # It has a place for both, and neither is there.
    assert set(await _missing(api)) == {
        ("model", "strong"),
        ("repository", "lot"),
        ("folder", "plans"),
    }
    # What one worker lacks another one can have.
    more = NOTHING | {
        "models": ("strong",),
        "repositories": Below(names=("Lot",), whole=True),
        # The disk did not answer, so the folder may be there.
        "folders": Below(names=(), whole=False),
    }
    await workers.take(_sign(**more))
    assert await _missing(api) == {}


async def test_a_repository_that_is_made_needs_a_place_alone(
    api: AsyncClient, workers: Workers, projects: Projects, later: Any
) -> None:
    project = await projects.enter("new", makes_repository=True)
    later(WORKER_SIGN_INTERVAL * 2)
    await workers.take(_sign(repositories=None))
    assert await _missing(api) == {("repository", project.repository): ["new"]}
    await workers.take(_sign())
    assert await _missing(api) == {}


async def test_the_sign_of_a_worker_arrives(
    nats_client: Client, worker: WorkerConnection, subject_prefix: str
) -> None:
    workers = Workers()
    await take_worker_signs(nats_client, subject_prefix, workers.take)
    sign = _sign()
    await worker.send_worker_sign(sign)
    async with asyncio.timeout(5):
        while not workers.there():
            await asyncio.sleep(0.01)
    assert [one.sign for one in workers.there()] == [sign]
