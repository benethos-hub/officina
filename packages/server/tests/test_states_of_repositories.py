"""A person chooses the state of a repository that a worker packs."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from httpx import AsyncClient
from sqlalchemy import update

from benethos_officina_common.messaging.packs import (
    BeginPack,
    NamedState,
    PackFailed,
    PackNoted,
    PackNotWanted,
    SavePackPart,
    StatesToChoose,
    TellStates,
    WantedState,
)
from benethos_officina_common.messaging.turns import PackRepository
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.tables.projects import repository_packs
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.projects import Project
from given_messages import given

COMMIT, OTHER = "c" * 40, "d" * 40
MADE = datetime(2026, 12, 30, 9, 30, tzinfo=UTC)
STATES = StatesToChoose(
    branches=(
        NamedState(name="main", commit=COMMIT),
        NamedState(name="team/next", commit=OTHER),
    ),
    more_branches=3,
    tags=(NamedState(name="v1", commit=OTHER),),
    more_tags=0,
)
NOTED, NOT_WANTED = PackNoted(), PackNotWanted()


@pytest.fixture
async def project(with_repository: Callable[[str], Awaitable[Project]]) -> Project:
    return await with_repository("parking")


@pytest.fixture
def url(project: Project) -> str:
    return f"/api/projects/{project.id}/repository-pack"


def _zip() -> bytes:
    target = BytesIO()
    with ZipFile(target, "w") as made:
        made.writestr("README.md", "# Parking")
    return target.getvalue()


class Worker:
    """Takes a pack in steps, as a worker does."""

    def __init__(self, packs: RepositoryPacks, to_pack: list[PackRepository]) -> None:
        self._packs, self._to_pack = packs, to_pack

    async def begin(self) -> PackRepository:
        """Take the newest task and name what can be chosen."""
        await self._packs.publish()
        task = self._to_pack[-1]
        assert await self._packs.begin(BeginPack(pack=task.id, attempt=1)) == NOTED
        assert await self.name(task.id) == NOTED
        return task

    async def name(
        self, pack: UUID, states: StatesToChoose = STATES, attempt: int = 1
    ) -> Any:
        told = TellStates(pack=pack, attempt=attempt, states=states)
        return await self._packs.name_states(told)

    async def pack(self, commit: str = COMMIT, branch: str | None = "main") -> None:
        task, content = await self.begin(), _zip()
        part = given(
            SavePackPart,
            pack=task.id,
            attempt=1,
            commit=commit,
            committed_at=MADE,
            branch=branch,
            size=len(content),
            number=1,
            content=content,
        )
        assert await self._packs.save_part(part) == NOTED


@pytest.fixture
def worker(packs: RepositoryPacks, to_pack: list[PackRepository]) -> Worker:
    return Worker(packs, to_pack)


async def _stands(api: AsyncClient, url: str) -> Any:
    answer = await api.get(url)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def _choose(api: AsyncClient, url: str, kind: str, name: str) -> Any:
    answer = await api.post(url, json={"kind": kind, "name": name})
    assert answer.status_code == 202, answer.text
    return answer.json()


async def test_a_worker_names_what_can_be_chosen(
    api: AsyncClient, url: str, worker: Worker
) -> None:
    await api.post(url)
    task = await worker.begin()
    assert task.wanted is None
    # It is there while the worker still packs, and the request is safe to repeat.
    assert await worker.name(task.id) == NOTED
    known = (await _stands(api, url))["states"]
    told = datetime.fromisoformat(known.pop("told_at"))
    assert datetime.now(UTC) - told < timedelta(minutes=1)
    assert known == {
        "branches": [
            {"name": "main", "commit": COMMIT},
            {"name": "team/next", "commit": OTHER},
        ],
        "more_branches": 3,
        "tags": [{"name": "v1", "commit": OTHER}],
        "more_tags": 0,
    }


@pytest.mark.parametrize(
    ("kind", "name", "branch", "file"),
    [
        ("branch", "team/next", "team/next", "parking-team-next-ddddddd.zip"),
        ("tag", "v1", None, "parking-v1-ddddddd.zip"),
        ("commit", "ddddddd", None, "parking-ddddddd.zip"),
        ("commit", OTHER, None, "parking-ddddddd.zip"),
    ],
)
async def test_the_state_that_a_person_chose_is_packed(
    kind: str,
    name: str,
    branch: str | None,
    file: str,
    api: AsyncClient,
    url: str,
    worker: Worker,
    to_pack: list[PackRepository],
) -> None:
    await api.post(url)
    await worker.pack()
    asked = await _choose(api, url, kind, name)
    assert asked["wanted"] == {"kind": kind, "name": name}
    # What the pack before knew of the names stays.
    assert [one["name"] for one in asked["states"]["tags"]] == ["v1"]
    await worker.pack(OTHER, branch)
    assert to_pack[-1].wanted == WantedState.model_validate(
        {"kind": kind, "name": name}
    )
    ready = await _stands(api, url)
    assert (ready["state"], ready["commit"]) == ("ready", OTHER)
    assert ready["wanted"] == {"kind": kind, "name": name}
    answer = await api.get(f"{url}/content", params={"commit": OTHER})
    assert answer.headers["content-disposition"] == f'attachment; filename="{file}"'
    # Whoever asks without a state gets the beginning of a new thread again.
    answer = await api.post(url)
    assert answer.json()["wanted"] is None


async def test_the_archive_of_the_project_names_the_state(
    api: AsyncClient, url: str, project: Project, worker: Worker
) -> None:
    async def told() -> str:
        answer = await api.get(f"/api/projects/{project.id}/download")
        with ZipFile(BytesIO(answer.content)) as archive:
            assert "repository/README.md" in archive.namelist()
            return archive.read("project.md").decode()

    await api.post(url)
    await worker.pack()
    assert f"`{COMMIT}` of 2026-12-30 on the branch `main`." in await told()
    await _choose(api, url, "tag", "v1")
    await worker.pack(OTHER, None)
    assert f"`{OTHER}` of 2026-12-30, which has the tag `v1`." in await told()
    await _choose(api, url, "commit", OTHER)
    await worker.pack(OTHER, None)
    assert f"`{OTHER}` of 2026-12-30." in await told()


async def test_a_name_has_to_stand_in_the_list(
    api: AsyncClient, url: str, worker: Worker, to_pack: list[PackRepository]
) -> None:
    async def refused(kind: str, name: str) -> str:
        answer = await api.post(url, json={"kind": kind, "name": name})
        assert answer.status_code == 409
        return str(answer.json()["detail"])

    # No worker has looked yet.
    assert "has no branch main" in await refused("branch", "main")
    await api.post(url)
    await worker.pack()
    assert await refused("branch", "gone") == (
        "The list of the repository has no branch gone. The list is as old as the last"
        " pack. A new pack brings a new one."
    )
    # A tag is no branch.
    assert "has no branch v1" in await refused("branch", "v1")
    assert "has no tag main" in await refused("tag", "main")
    # The pack that is ready stays.
    assert (await _stands(api, url))["state"] == "ready"
    assert len(to_pack) == 1


@pytest.mark.parametrize(
    "body",
    [
        {"kind": "commit", "name": "abcdef"},
        {"kind": "commit", "name": "ABCDEF1"},
        {"kind": "commit", "name": "main..x"},
        {"kind": "commit", "name": "a" * 65},
        {"kind": "branch", "name": ""},
        {"kind": "branch", "name": "a" * 251},
        {"kind": "folder", "name": "main"},
        {"kind": "branch"},
        {"kind": "branch", "name": "main", "more": 1},
    ],
)
async def test_what_names_no_state_is_refused(
    body: dict[str, Any], api: AsyncClient, url: str
) -> None:
    assert (await api.post(url, json=body)).status_code == 422
    assert await _stands(api, url) is None


async def test_one_state_is_packed_at_a_time(
    api: AsyncClient, url: str, worker: Worker
) -> None:
    first = await _choose(api, url, "commit", OTHER)
    assert await _choose(api, url, "commit", OTHER) == first
    for body in (None, {"kind": "commit", "name": COMMIT}):
        answer = await api.post(url, json=body)
        assert answer.status_code == 409
        assert "being packed in another state" in answer.json()["detail"]
    assert (await _stands(api, url))["wanted"] == {"kind": "commit", "name": OTHER}


@pytest.mark.parametrize(
    ("kind", "name", "words"),
    [
        ("branch", "team/next", "has no branch team/next any more."),
        ("tag", "v1", "has no tag v1 any more."),
        (
            "commit",
            "abcdef0",
            "no commit with the hash abcdef0, or more than one begins",
        ),
    ],
)
async def test_a_person_hears_that_there_is_no_such_state(
    kind: str,
    name: str,
    words: str,
    api: AsyncClient,
    url: str,
    worker: Worker,
    packs: RepositoryPacks,
) -> None:
    await api.post(url)
    await worker.pack()
    await _choose(api, url, kind, name)
    task = await worker.begin()
    # The worker found other names before.
    newer = STATES.model_copy(update={"tags": (), "more_tags": 0})
    await worker.name(task.id, newer)
    told = PackFailed(pack=task.id, attempt=1, reason="no_such_state")
    assert await packs.failed(told) == NOTED
    failed = await _stands(api, url)
    assert (failed["state"], failed["states"]["tags"]) == ("failed", [])
    assert failed["reason"].startswith("The repository parking_")
    assert words in failed["reason"]


async def test_only_the_worker_that_packs_names_the_states(
    api: AsyncClient, url: str, worker: Worker, packs: RepositoryPacks
) -> None:
    await api.post(url)
    task = await worker.begin()
    assert await worker.name(uuid4()) == NOT_WANTED
    await packs.begin(BeginPack(pack=task.id, attempt=2))
    empty = StatesToChoose(branches=(), more_branches=0, tags=(), more_tags=0)
    assert await worker.name(task.id, empty, attempt=1) == NOT_WANTED
    assert await worker.name(task.id, attempt=2) == NOTED
    await packs.failed(PackFailed(pack=task.id, attempt=2, reason="broken"))
    assert await worker.name(task.id, empty, attempt=2) == NOT_WANTED
    assert len((await _stands(api, url))["states"]["branches"]) == 2


async def test_a_pack_that_begins_anew_is_of_the_same_state(
    api: AsyncClient,
    url: str,
    worker: Worker,
    packs: RepositoryPacks,
    database: Database,
    to_pack: list[PackRepository],
) -> None:
    await _choose(api, url, "commit", OTHER)
    lost = await worker.begin()
    async with database.transaction() as data:
        await data.packs._connection.execute(
            update(repository_packs).values(
                changed_at=repository_packs.c.changed_at - timedelta(hours=1)
            )
        )
    await packs.look_after()
    await packs.publish()
    assert to_pack[-1].id != lost.id
    assert to_pack[-1].wanted == WantedState(kind="commit", name=OTHER)
