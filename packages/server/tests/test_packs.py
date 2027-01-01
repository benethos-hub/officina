"""A person asks for the repository of a project, and a worker packs it."""

from __future__ import annotations

import asyncio
from datetime import UTC, datetime, timedelta
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZIP_DEFLATED, ZIP_STORED, ZipFile, ZipInfo

import pytest
from httpx import AsyncClient
from sqlalchemy import func, select, update

from benethos_officina_common.messages import Refused
from benethos_officina_common.messaging.files import FILE_PART, parts_of
from benethos_officina_common.messaging.packs import (
    BeginPack,
    LeftOut,
    PackFailed,
    PackNoted,
    PackNotWanted,
    SavePackPart,
)
from benethos_officina_common.messaging.turns import PackRepository, Remote
from benethos_officina_common.states import FilePlace
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.data.storage.tables.projects import (
    repository_pack_parts,
    repository_packs,
)
from benethos_officina_server.domain.projects.download import described, pack
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.packs import (
    MOST_BYTES,
    PackGoneError,
    RepositoryPacks,
)
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.unpacking import UnsafePackError
from benethos_officina_server.domain.runs.live import Live
from given_messages import given

COMMIT = "c" * 40
MADE = datetime(2026, 12, 30, 9, 30, tzinfo=UTC)
RUNS, LINK, PLAIN = 0o100755, 0o120777, 0o100644
# What a worker packs: each path with its mode and what it holds.
TREE = {
    "README.md": (PLAIN, b"# Parking\n" * 50),
    "bin/count": (RUNS, b"#!/bin/sh\n"),
    "bin/latest": (LINK, b"count"),
    # It lies in more than one part.
    "plan of the lot.bin": (PLAIN, bytes(range(250)) * 5_000),
    "src/empty.py": (PLAIN, b""),
    "src/f\u00fcr/main.py": (PLAIN, b"print()\n"),
}


def zipped(tree: dict[str, tuple[int, bytes]]) -> bytes:
    """Pack some files as a worker does, but leave the large one as it is."""
    target = BytesIO()
    with ZipFile(target, "w") as made:
        for path, (mode, content) in tree.items():
            entry = ZipInfo(path, (2026, 12, 30, 9, 30, 0))
            large = len(content) > FILE_PART
            entry.compress_type = ZIP_STORED if large else ZIP_DEFLATED
            entry.create_system, entry.external_attr = 3, mode << 16
            made.writestr(entry, content)
    return target.getvalue()


# Two whole parts and a little more.
ZIP = zipped(TREE)
NOTED, NOT_WANTED = PackNoted(), PackNotWanted()


class Worker:
    """Takes the task to pack a repository, as a worker does."""

    def __init__(
        self, packs: RepositoryPacks, to_pack: list[PackRepository], database: Database
    ) -> None:
        self._packs = packs
        self._to_pack = to_pack
        self._database = database

    async def task(self) -> PackRepository:
        """Return the task that reached the queue last."""
        await self._packs.publish()
        return self._to_pack[-1]

    async def begin(self, pack_id: UUID, attempt: int = 1) -> Any:
        return await self._packs.begin(BeginPack(pack=pack_id, attempt=attempt))

    async def save(self, pack_id: UUID, number: int, **fields: Any) -> Any:
        known = {
            "attempt": 1,
            "commit": COMMIT,
            "committed_at": MADE,
            "branch": "main",
            "size": len(ZIP),
            "content": ZIP[(number - 1) * FILE_PART :][:FILE_PART],
        }
        part = given(SavePackPart, pack=pack_id, number=number, **known | fields)
        return await self._packs.save_part(part)

    async def fail(self, pack_id: UUID, reason: Any, **fields: Any) -> Any:
        told = PackFailed(pack=pack_id, reason=reason, **{"attempt": 1} | fields)
        return await self._packs.failed(told)

    async def pack(self, **fields: Any) -> UUID:
        """Bring a pack to its end."""
        task = await self.task()
        assert await self.begin(task.id) == NOTED
        for number in (1, 2, 3):
            assert await self.save(task.id, number, **fields) == NOTED
        return task.id

    async def bring(self, content: bytes) -> Any:
        """Bring a pack with this content, and return the answer to its last part."""
        task = await self.task()
        await self.begin(task.id)
        for number in range(1, parts_of(len(content)) + 1):
            part = content[(number - 1) * FILE_PART :][:FILE_PART]
            answer = await self.save(task.id, number, size=len(content), content=part)
        return answer

    async def store_unseen(self, content: bytes) -> None:
        """Store a pack as a server did that did not look into it."""
        task = await self.task()
        await self.begin(task.id)
        async with self._database.transaction() as data:
            for number in range(1, parts_of(len(content)) + 1):
                part = given(
                    SavePackPart,
                    pack=task.id,
                    attempt=1,
                    commit=COMMIT,
                    committed_at=MADE,
                    branch="main",
                    size=len(content),
                    number=number,
                    content=content[(number - 1) * FILE_PART :][:FILE_PART],
                )
                await data.packs.describe(part)
                await data.packs.add_part(task.id, number, part.content)
            await data.packs.finish(task.id)

    async def wait(self, **hours: float) -> None:
        """Let some times of every pack be so many hours older."""
        async with self._database.transaction() as data:
            await data.packs._connection.execute(
                update(repository_packs).values(
                    {
                        name: repository_packs.c[name] - timedelta(hours=age)
                        for name, age in hours.items()
                    }
                )
            )

    async def parts(self) -> int:
        async with self._database.transaction() as data:
            count = select(func.count()).select_from(repository_pack_parts)
            return int(await data.packs._connection.scalar(count) or 0)


@pytest.fixture
def worker(
    packs: RepositoryPacks, to_pack: list[PackRepository], database: Database
) -> Worker:
    return Worker(packs, to_pack, database)


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking", repository="parking-lot", start_branch="dev")


@pytest.fixture
def url(project: Project) -> str:
    return f"/api/projects/{project.id}/repository-pack"


async def _ask(api: AsyncClient, url: str) -> dict[str, Any]:
    answer = await api.post(url)
    assert answer.status_code == 202, answer.text
    found: dict[str, Any] = answer.json()
    return found


# The files of the pack as they stand in the archive of the project.
IN_THE_ARCHIVE = {f"repository/{path}": one for path, one in TREE.items()}


async def _download(api: AsyncClient, project: Project) -> dict[str, tuple[int, bytes]]:
    """Return the mode and the content of what an archive has of the repository.

    That is its folder, and the description of the project, which tells of it.
    """
    answer = await api.get(f"/api/projects/{project.id}/download")
    with ZipFile(BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        assert len(set(archive.namelist())) == len(archive.namelist())
        return {
            one.filename: (one.external_attr >> 16, archive.read(one))
            for one in archive.infolist()
            if one.filename.startswith(("repository/", "project.md"))
        }


async def _stands(api: AsyncClient, url: str) -> Any:
    answer = await api.get(url)
    assert answer.status_code == 200, answer.text
    return answer.json()


async def test_a_person_asks_and_a_worker_packs(
    api: AsyncClient, url: str, worker: Worker
) -> None:
    assert await _stands(api, url) is None
    asked = await _ask(api, url)
    assert (asked["state"], asked["commit"], asked["gone_at"]) == (
        "waiting",
        None,
        None,
    )
    task = await worker.task()
    assert task.source.model_dump() == {
        "repository": "parking-lot",
        "branch": "dev",
        "commit": None,
        "thread_branch": None,
        "remote": None,
        "make": False,
        "largest_file": None,
        "start_branch": "dev",
    }
    assert task.most_bytes == MOST_BYTES
    assert await worker.begin(task.id) == NOTED
    left = (LeftOut(path="lib", what="repository"),)
    more = {"left_out": left, "more_left_out": 2}
    assert await worker.save(task.id, 1, **more) == NOTED
    # Nothing is told of a pack that is not whole.
    half = await _stands(api, url)
    assert (half["state"], half["commit"], half["left_out"]) == ("packing", None, [])
    # Each request is safe to repeat.
    assert await worker.begin(task.id) == NOTED
    for number in (1, 2, 2, 3, 3):
        assert await worker.save(task.id, number, **more) == NOTED
    ready = await _stands(api, url)
    made = datetime.fromisoformat(ready.pop("changed_at"))
    assert datetime.fromisoformat(ready.pop("gone_at")) == made + timedelta(hours=24)
    assert datetime.fromisoformat(ready.pop("committed_at")) == MADE
    assert ready == {
        "state": "ready",
        "asked_at": asked["asked_at"],
        "wanted": None,
        "states": None,
        "commit": COMMIT,
        "branch": "main",
        "size": len(ZIP),
        "left_out": [{"path": "lib", "what": "repository"}],
        "more_left_out": 2,
        "reason": None,
    }


async def test_the_archive_of_the_project_holds_the_pack(
    api: AsyncClient, url: str, project: Project, worker: Worker
) -> None:
    await _ask(api, url)
    before = await _download(api, project)
    assert list(before) == ["project.md"]
    assert b"It is not in this archive." in before["project.md"][1]
    await worker.pack()
    found = await _download(api, project)
    about = found.pop("project.md")[1].decode()
    assert found == IN_THE_ARCHIVE
    assert (
        f"in the folder `repository`, without their history. They are those of the"
        f" commit `{COMMIT}` of 2026-12-30 on the branch `main`."
    ) in about


async def test_the_repository_goes_along_when_the_files_lie_on_a_disk(
    api: AsyncClient, projects: Projects, worker: Worker
) -> None:
    project = await projects.enter(
        "on-a-disk", repository="parking-lot", files_at=FilePlace.DISK
    )
    await _ask(api, f"/api/projects/{project.id}/repository-pack")
    await worker.pack()
    found = await _download(api, project)
    assert b"in the folder `repository`" in found.pop("project.md")[1]
    assert found == IN_THE_ARCHIVE


async def test_a_pack_from_before_the_server_looked_into_it_is_unpacked_too(
    api: AsyncClient, url: str, project: Project, worker: Worker
) -> None:
    await _ask(api, url)
    await worker.store_unseen(ZIP)
    found = await _download(api, project)
    del found["project.md"]
    assert found == IN_THE_ARCHIVE


async def test_no_name_of_such_a_pack_leaves_the_folder(
    project: Project, files: Files, packs: RepositoryPacks, worker: Worker
) -> None:
    await packs.ask(project.id)
    await worker.store_unseen(zipped({"../outside": (PLAIN, b"")}))
    with pytest.raises(UnsafePackError):
        async for _ in pack(project, {}, files, packs, await packs.ready(project.id)):
            pass


@pytest.mark.parametrize(
    "content", [b"no archive", zipped({"src/../../outside": (PLAIN, b"")})]
)
async def test_a_pack_that_cannot_be_unpacked_safely_fails(
    content: bytes, api: AsyncClient, url: str, worker: Worker
) -> None:
    await _ask(api, url)
    task = await worker.task()
    assert await worker.bring(content) == NOT_WANTED
    failed = await _stands(api, url)
    assert (failed["state"], failed["reason"]) == (
        "failed",
        "The pack that a worker brought cannot be unpacked safely. The repository can"
        " be packed again.",
    )
    assert await worker.parts() == 0
    # The answer can get lost. Then the worker asks once more.
    assert await worker.save(task.id, 1) == NOT_WANTED
    await _ask(api, url)
    assert await worker.bring(ZIP) == NOTED


async def test_the_archive_says_what_is_missing_and_how_old_it_can_be(
    projects: Projects, packs: RepositoryPacks, worker: Worker
) -> None:
    project = await projects.enter(
        "cars", repository="cars", remote="https://git.example/cars.git"
    )
    await packs.ask(project.id)
    left = (
        LeftOut(path="lib", what="repository"),
        LeftOut(path="keys", what="link"),
    )
    await worker.pack(branch=None, left_out=left, more_left_out=3)
    told = described(project, await packs.ready(project.id))
    assert "of 2026-12-30.\n" in told
    assert "It can be older than what the remote has." in told
    assert told.endswith(
        "- `lib`: a repository inside of this one\n"
        "- `keys`: a link that leads out of it\n- 3 more\n"
    )


async def test_a_worker_is_asked_for_the_branch_of_the_remote(
    projects: Projects, packs: RepositoryPacks, worker: Worker
) -> None:
    address = "https://git.example/cars.git"
    for name, branch in (("cars", None), ("lots", "trunk")):
        project = await projects.enter(
            name, repository="cars", remote=address, start_branch=branch
        )
        await packs.ask(project.id)
        source = (await worker.task()).source
        assert source.remote == Remote(address=address, branch=branch)
        assert source.branch is None


async def test_what_cannot_be_packed(
    api: AsyncClient, projects: Projects, threads: Threads
) -> None:
    async def refused(name: str, **fields: Any) -> str:
        project = await projects.enter(name, **fields)
        answer = await api.post(f"/api/projects/{project.id}/repository-pack")
        assert answer.status_code == 409
        return str(answer.json()["detail"])

    assert await refused("bare") == "The project has no repository."
    assert "nothing to pack yet" in await refused("made", makes_repository=True)
    unknown = f"/api/projects/{uuid4()}/repository-pack"
    assert (await api.post(unknown)).status_code == 404
    assert (await api.get(unknown)).status_code == 404


async def test_one_pack_is_made_at_a_time(
    api: AsyncClient, url: str, worker: Worker, to_pack: list[PackRepository]
) -> None:
    first = await _ask(api, url)
    task = await worker.task()
    assert await _ask(api, url) == first
    await worker.begin(task.id)
    assert (await _ask(api, url))["state"] == "packing"
    await worker.task()
    assert len(to_pack) == 1
    for number in (1, 2, 3):
        await worker.save(task.id, number)
    # Once it is ready, the next one takes its place.
    assert (await _ask(api, url))["state"] == "waiting"
    assert await worker.parts() == 0
    assert await worker.begin(task.id, 2) == NOT_WANTED
    assert await worker.save(task.id, 3) == NOT_WANTED
    assert await worker.fail(task.id, "broken") == NOT_WANTED


async def test_a_later_attempt_begins_anew(
    api: AsyncClient, url: str, worker: Worker
) -> None:
    await _ask(api, url)
    task = await worker.task()
    await worker.begin(task.id)
    await worker.save(task.id, 1)
    assert await worker.begin(task.id, 2) == NOTED
    assert await worker.parts() == 0
    assert await worker.begin(task.id, 1) == NOT_WANTED
    assert await worker.save(task.id, 2) == NOT_WANTED
    assert await worker.fail(task.id, "broken") == NOT_WANTED
    for number in (1, 2, 3):
        assert await worker.save(task.id, number, attempt=2) == NOTED
    assert (await _stands(api, url))["state"] == "ready"


async def test_the_parts_have_to_fit_together(
    packs: RepositoryPacks, project: Project, worker: Worker
) -> None:
    await packs.ask(project.id)
    task = await worker.task()
    # Whoever did not say that it begins has nothing to bring.
    assert await worker.save(task.id, 1) == NOT_WANTED
    await worker.begin(task.id)
    assert isinstance(await worker.save(task.id, 2), Refused)
    await worker.save(task.id, 1)
    assert isinstance(await worker.save(task.id, 2, commit="d" * 40), Refused)
    assert isinstance(await worker.save(task.id, 1, commit="d" * 40), Refused)
    # The answer to a part can get lost. What is said of a pack stays with its content.
    assert await worker.save(task.id, 1, branch="other") == NOTED
    for number in (2, 3):
        assert await worker.save(task.id, number) == NOTED
    pack = await packs.ready(project.id)
    assert pack is not None
    assert (pack.commit, pack.branch) == (COMMIT, "main")


async def test_a_pack_that_is_too_large_is_not_taken(
    api: AsyncClient, url: str, worker: Worker
) -> None:
    await _ask(api, url)
    task = await worker.task()
    await worker.begin(task.id)
    assert await worker.save(task.id, 1, size=MOST_BYTES + 1) == NOT_WANTED
    assert (await _stands(api, url))["reason"] == (
        "The packed repository has 201 megabytes. At most 200 megabytes are taken"
        " along."
    )


@pytest.mark.parametrize(
    ("why", "words"),
    [
        ("no_repository", "have no repository parking-lot. A person puts it"),
        ("no_commit", "has no branch dev."),
        ("never_fetched", "A run of an agent that works with the repository does so."),
        ("too_large", "at most 2 gigabytes before."),
        ("broken", "The log of the worker says why."),
    ],
)
async def test_a_person_is_told_why_there_is_no_pack(
    why: str, words: str, api: AsyncClient, url: str, worker: Worker
) -> None:
    await _ask(api, url)
    task = await worker.task()
    assert await worker.fail(task.id, why) == NOT_WANTED
    await worker.begin(task.id)
    await worker.save(task.id, 1)
    assert await worker.fail(task.id, why) == NOTED
    assert await worker.fail(task.id, why) == NOTED
    failed = await _stands(api, url)
    assert (failed["state"], failed["gone_at"]) == ("failed", None)
    assert words in failed["reason"]
    assert await worker.parts() == 0
    assert (await _ask(api, url))["reason"] is None


async def test_no_person_brings_a_repository_that_the_system_makes(
    projects: Projects,
    packs: RepositoryPacks,
    threads: Threads,
    database: Database,
    worker: Worker,
) -> None:
    project = await projects.enter("cars", makes_repository=True)
    thread = await threads.open(project.id, "Count", None)
    run_id = await threads.enter(thread.id, "Count the cars.")
    async with database.transaction() as data:
        await data.runs.set_start(run_id, "main", COMMIT, None)
    await packs.ask(project.id)
    task = await worker.task()
    await worker.begin(task.id)
    await worker.fail(task.id, "no_repository")
    stands = await packs.of_project(project.id)
    assert stands is not None
    name = f"cars_{project.id}"
    assert stands.reason == f"The workers that were asked have no repository {name}."


async def test_a_repository_without_a_named_branch_can_be_empty(
    projects: Projects, packs: RepositoryPacks, worker: Worker
) -> None:
    project = await projects.enter("cars", repository="cars")
    await packs.ask(project.id)
    task = await worker.task()
    await worker.begin(task.id)
    await worker.fail(task.id, "no_commit")
    stands = await packs.of_project(project.id)
    assert stands is not None
    assert stands.reason == "The repository cars has no commit to pack."


async def test_no_pack_waits_for_ever(
    api: AsyncClient, url: str, worker: Worker, packs: RepositoryPacks
) -> None:
    await _ask(api, url)
    task = await worker.task()
    for attempt in (1, 2, 3):
        assert await worker.begin(task.id, attempt) == NOTED
    assert await worker.begin(task.id, 4) == NOT_WANTED
    failed = await _stands(api, url)
    assert (failed["state"], "three times" in failed["reason"]) == ("failed", True)

    await _ask(api, url)
    await packs.look_after()
    assert (await _stands(api, url))["state"] == "waiting"
    await worker.wait(asked_at=3)
    await packs.look_after()
    late = await _stands(api, url)
    assert (late["state"], "three hours" in late["reason"]) == ("failed", True)


async def test_a_pack_of_a_silent_worker_goes_to_the_next(
    api: AsyncClient, url: str, worker: Worker, packs: RepositoryPacks
) -> None:
    await _ask(api, url)
    lost = await worker.task()
    await worker.begin(lost.id)
    await worker.save(lost.id, 1)
    await worker.wait(changed_at=0.4)
    await packs.look_after()
    assert (await _stands(api, url))["state"] == "packing"
    await worker.wait(changed_at=0.2)
    await packs.look_after()
    assert (await _stands(api, url))["state"] == "waiting"
    assert await worker.parts() == 0
    assert await worker.save(lost.id, 2) == NOT_WANTED
    assert await worker.pack() != lost.id
    assert (await _stands(api, url))["state"] == "ready"


async def test_a_pack_is_deleted_after_a_day(
    api: AsyncClient,
    url: str,
    worker: Worker,
    packs: RepositoryPacks,
    live: Live,
    project: Project,
) -> None:
    await _ask(api, url)
    await worker.pack()
    await worker.wait(changed_at=23.9)
    await packs.look_after()
    assert (await _stands(api, url))["state"] == "ready"
    await worker.wait(changed_at=0.2)
    # Nobody gets it any more, also before the server has deleted it.
    assert await _stands(api, url) is None
    assert await worker.parts() == 3
    told: list[UUID | None] = []
    live.put = lambda change: told.append(change.project_id)  # type: ignore[method-assign]
    await packs.look_after()
    assert told == [project.id]
    assert await worker.parts() == 0


async def test_a_new_pack_ends_the_download_of_the_one_before(
    project: Project, files: Files, packs: RepositoryPacks, worker: Worker
) -> None:
    await packs.ask(project.id)
    await worker.pack()
    pieces = pack(project, {}, files, packs, await packs.ready(project.id))
    await anext(pieces)
    await anext(pieces)
    await packs.ask(project.id)
    with pytest.raises(PackGoneError):
        async for _ in pieces:
            pass


async def test_a_pack_is_published_without_waiting_for_the_interval(
    project: Project, packs: RepositoryPacks, to_pack: list[PackRepository]
) -> None:
    stop = asyncio.Event()
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        group.create_task(packs.run(stop, interval=60))
        await asyncio.sleep(0.1)
        await packs.ask(project.id)
        while not to_pack:
            await asyncio.sleep(0.01)
        stop.set()
        packs.wake()


async def test_a_pack_waits_until_the_queue_takes_it(
    project: Project, database: Database, live: Live
) -> None:
    class Queue:
        def __init__(self) -> None:
            self.asked = 0

        async def publish(self, _: Any) -> None:
            self.asked += 1
            if self.asked == 1:
                raise ConnectionError("private words")

    queue, stop = Queue(), asyncio.Event()
    packs = RepositoryPacks(database, live, queue)
    await packs.ask(project.id, by=uuid4())
    async with asyncio.timeout(10), asyncio.TaskGroup() as group:
        group.create_task(packs.run(stop, interval=0.01))
        while queue.asked < 2:
            await asyncio.sleep(0.01)
        await asyncio.sleep(0.1)
        stop.set()
        packs.wake()
    assert queue.asked == 2
