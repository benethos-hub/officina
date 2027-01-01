"""The files of a project go in and come out, for persons and for workers."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import AsyncClient
from pydantic import ValidationError

from benethos_officina_common.descriptions.agent_types import Tool
from benethos_officina_common.messages import TurnOver, from_bytes, to_bytes
from benethos_officina_common.messaging.files import (
    FILE_PART,
    MAX_FILE,
    FileSaved,
    FileSide,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    PartRead,
    ReadPart,
    ReportFile,
    SavePart,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.states import FilePlace
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.projects import (
    FilesStayError,
    Project,
    Projects,
)
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Change, Live
from given_messages import given

Work = Callable[[UUID], Awaitable[Any]]
# Two whole parts and a little more. Each part looks different.
LARGE = b"a" * FILE_PART + b"b" * FILE_PART + b"end"


@pytest.fixture
def catalog(catalog: Catalog, request: pytest.FixtureRequest) -> Catalog:
    """The same types. The first agent of a run saves and reads files.

    A test can name other tools for it.
    """
    tools: tuple[Tool, ...] = getattr(
        request, "param", ("save_text", "read_project_file")
    )
    helper = catalog.type("helper")
    assert helper is not None
    root = catalog.root.model_copy(update={"tools": tools})
    return Catalog([root, helper, catalog.type("chat-partner")])


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking")


@pytest.fixture
async def agent_id(project: Project, threads: Threads, work: Work) -> UUID:
    """The first agent of a run in the thread ``Count``, whose turn began."""
    thread = await threads.open(project.id, "Count", None)
    root: UUID = (await work(await threads.enter(thread.id, "a"))).root
    return root


def _parts(agent_id: UUID, name: str, content: bytes) -> list[SavePart]:
    file_id = uuid4()
    return [
        given(
            SavePart,
            agent_id=agent_id,
            turn=1,
            file_id=file_id,
            name=name,
            size=len(content),
            number=start // FILE_PART + 1,
            content=content[start : start + FILE_PART],
        )
        for start in range(0, len(content) or 1, FILE_PART)
    ]


def _read(agent_id: UUID, name: str, number: int = 1, **more: Any) -> ReadPart:
    fields = {"turn": 1, "version": None} | more
    return ReadPart(agent_id=agent_id, name=name, number=number, **fields)


async def test_a_person_saves_loads_and_removes_a_file(
    api: AsyncClient, project: Project
) -> None:
    url = f"/api/projects/{project.id}/files"
    assert (await api.get(url)).json() == []
    for content in (b"one", LARGE):
        answer = await api.post(f"{url}/fees.csv", content=content)
        assert answer.status_code == 201, answer.text
    await api.post(f"{url}/Notes.md", content=b"")
    newest = answer.json()
    assert (newest["version"], newest["size"]) == (2, len(LARGE))
    assert newest["kind"] == "text/csv"
    assert (newest["run_id"], newest["thread_id"], newest["thread"]) == (None,) * 3
    listed = (await api.get(url)).json()
    assert [one["name"] for one in listed] == ["fees.csv", "Notes.md"]
    assert listed[0] == newest
    versions = (await api.get(f"{url}/fees.csv")).json()
    assert [one["version"] for one in versions] == [2, 1]
    assert (await api.get(f"{url}/fees.csv/content")).content == LARGE
    first = await api.get(f"{url}/fees.csv/content", params={"version": 1})
    assert first.content == b"one"
    assert (await api.get(f"{url}/Notes.md/content")).content == b""

    assert (await api.delete(f"{url}/fees.csv")).status_code == 204
    assert [one["name"] for one in (await api.get(url)).json()] == ["Notes.md"]
    for path in ("fees.csv", "fees.csv/content", "Notes.md/content?version=2"):
        assert (await api.get(f"{url}/{path}")).status_code == 404
    assert (await api.delete(f"{url}/fees.csv")).status_code == 404


async def test_a_browser_runs_no_file_as_a_page(
    api: AsyncClient, project: Project
) -> None:
    url = f"/api/projects/{project.id}/files/page.html"
    await api.post(url, content=b"<script>alert(1)</script>")
    told = (await api.get(f"{url}/content")).headers
    assert told["content-type"] == "application/octet-stream"
    assert told["content-disposition"] == 'attachment; filename="page.html"'
    assert told["x-content-type-options"] == "nosniff"
    assert told["content-security-policy"].startswith("sandbox;")


@pytest.mark.parametrize(
    ("name", "kind", "media_type"),
    [
        ("chart.png", "image/png", "image/png"),
        ("photo.JPG", "image/jpeg", "image/jpeg"),
        ("photo.jpeg", "image/jpeg", "image/jpeg"),
        ("steps.gif", "image/gif", "image/gif"),
        ("photo.webp", "image/webp", "image/webp"),
        ("plan.svg", "image/svg+xml", "image/svg+xml"),
        ("report.pdf", "application/pdf", None),
        ("report.md", "text/markdown", None),
        ("count.py", "text/plain", None),
        ("settings.toml", "text/plain", None),
        ("page.html", "text/html", None),
        ("a.unknown", "application/octet-stream", None),
    ],
)
async def test_a_picture_alone_has_its_media_type(
    name: str, kind: str, media_type: str | None, api: AsyncClient, project: Project
) -> None:
    url = f"/api/projects/{project.id}/files"
    # Nobody looks inside. This one is a page that calls itself something else.
    page = b"<script>alert(1)</script>"
    assert (await api.post(f"{url}/{name}", content=page)).json()["kind"] == kind
    await api.post(f"{url}/other.bin", content=page)
    told, others = [
        dict((await api.get(f"{url}/{one}/content")).headers)
        for one in (name, "other.bin")
    ]
    plain = "application/octet-stream"
    assert told.pop("content-type") == (media_type or plain)
    assert others.pop("content-type") == plain
    # The rest is the same for every file, so a browser runs none of them.
    disposition = told["content-disposition"]
    assert disposition == f'attachment; filename="{name}"'
    assert told == others | {"content-disposition": disposition}


@pytest.mark.parametrize(
    "name",
    ["fees", ".fees", "fees.", "two words.txt", "a..b", "-a.txt", "ä.txt"]
    + ["..%2Fa.txt", "a%5Cb.txt", "c:a.txt", "a.txt%0A", "nul.txt", "Com1.tar.gz"]
    + ["a" * 97 + ".txt"],
)
async def test_a_name_that_is_not_one_word_with_an_ending_is_refused(
    name: str, api: AsyncClient, project: Project
) -> None:
    url = f"/api/projects/{project.id}/files"
    assert (await api.post(f"{url}/{name}", content=b"a")).status_code in (
        404,
        405,
        422,
    )
    assert (await api.get(url)).json() == []


async def test_what_the_api_does_not_take(api: AsyncClient, project: Project) -> None:
    url = f"/api/projects/{project.id}/files"
    largest = await api.post(f"{url}/a.bin", content=bytes(MAX_FILE))
    assert largest.status_code == 201
    too_large = await api.post(f"{url}/b.bin", content=bytes(MAX_FILE + 1))
    assert too_large.status_code == 413
    assert too_large.json()["detail"] == "A file has at most 20 megabytes."
    much_too_large = await api.post(f"{url}/b.bin", content=bytes(2 * MAX_FILE))
    assert much_too_large.text == too_large.text
    other = {"Origin": "https://other.example"}
    for method in ("POST", "DELETE"):
        refused = await api.request(method, f"{url}/a.bin", headers=other)
        assert refused.status_code == 403
    assert [one["name"] for one in (await api.get(url)).json()] == ["a.bin"]
    unknown = f"/api/projects/{uuid4()}/files"
    assert (await api.get(unknown)).status_code == 404
    assert (await api.post(f"{unknown}/a.txt", content=b"a")).status_code == 404


async def test_the_files_of_a_project_have_a_limit_together(
    api: AsyncClient,
    project: Project,
    files: Files,
    agent_files: AgentFiles,
    agent_id: UUID,
    removed_files: RemovedFiles,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "benethos_officina_server.domain.projects.files.MOST_IN_ONE_PLACE", 1_000_000
    )
    url = f"/api/projects/{project.id}/files"
    for _ in "ab":
        await api.post(f"{url}/a.bin", content=bytes(500_000))
    # Every version counts.
    refused = await api.post(f"{url}/a.bin", content=b"a")
    assert refused.status_code == 409
    assert "more than 1 megabytes" in refused.json()["detail"]
    assert "Removed files count" in refused.json()["detail"]
    answer = await agent_files.save_part(_parts(agent_id, "b.txt", b"b")[0])
    assert isinstance(answer, NotAllowed)
    assert answer.reason == refused.json()["detail"]
    # A removed file makes no room until it is deleted for good.
    await api.delete(f"{url}/a.bin")
    assert (await api.post(f"{url}/a.bin", content=b"a")).status_code == 409
    [gone] = (await removed_files.page(project.id)).files
    await removed_files.delete(project.id, gone.id)
    assert (await api.post(f"{url}/a.bin", content=b"a")).status_code == 201


async def test_the_files_of_an_archived_project_can_still_be_changed(
    api: AsyncClient, project: Project
) -> None:
    url = f"/api/projects/{project.id}"
    assert (await api.post(f"{url}/archive")).status_code == 200
    saved = await api.post(f"{url}/files/a.txt", content=b"a")
    assert (saved.status_code, saved.json()["version"]) == (201, 1)
    assert (await api.get(f"{url}/files/a.txt/content")).content == b"a"
    assert (await api.delete(f"{url}/files/a.txt")).status_code == 204


async def test_an_agent_saves_a_file_in_parts(
    files: Files, agent_files: AgentFiles, project: Project, agent_id: UUID, live: Live
) -> None:
    first, second, last = _parts(agent_id, "report.pdf", LARGE)
    assert await agent_files.save_part(first) == PartKept()
    # A request whose answer was lost comes again.
    for part in (first, second, second):
        assert await agent_files.save_part(part) == PartKept()
    # Nobody sees a file that is not whole.
    assert await files.of_project(project.id) == []
    with live.changes() as changes:
        assert await agent_files.save_part(last) == FileSaved(version=1)
        assert await changes.next() == Change("project", project_id=project.id)
    assert await agent_files.save_part(last) == FileSaved(version=1)
    (file,) = await files.of_project(project.id)
    assert (file.name, file.size, file.thread) == ("report.pdf", len(LARGE), "Count")

    listed = await agent_files.list_files(ListFiles(agent_id=agent_id, turn=1))
    assert isinstance(listed, FilesListed)
    assert (listed.files[0].name, listed.results_left_out) == ("report.pdf", 0)
    read = [
        await agent_files.read_part(_read(agent_id, "report.pdf", n)) for n in (1, 2, 3)
    ]
    assert b"".join(one.content for one in read if isinstance(one, PartRead)) == LARGE


async def test_a_reader_gets_the_version_that_it_names(
    agent_files: AgentFiles, agent_id: UUID
) -> None:
    for content in (b"old", b"new"):
        await agent_files.save_part(_parts(agent_id, "a.txt", content)[0])
    for version, content in ((None, b"new"), (1, b"old"), (2, b"new")):
        read = await agent_files.read_part(_read(agent_id, "a.txt", version=version))
        assert isinstance(read, PartRead)
        assert read.content == content
    for asked, reason in (
        (_read(agent_id, "b.txt"), "The project has no file b.txt."),
        (
            _read(agent_id, "a.txt", version=3),
            "The project has no version 3 of file a.txt.",
        ),
        (_read(agent_id, "a.txt", 2), "The file a.txt has no such part."),
    ):
        assert await agent_files.read_part(asked) == NotAllowed(reason=reason)


async def test_a_part_of_another_file_is_not_taken(
    files: Files, agent_files: AgentFiles, project: Project, agent_id: UUID
) -> None:
    first, second, _ = _parts(agent_id, "a.bin", LARGE)
    unknown = NotAllowed(reason="The server does not know this file.")
    # The first part is missing.
    assert await agent_files.save_part(second) == unknown
    await agent_files.save_part(first)
    for changed in ({"name": "b.bin"}, {"size": len(LARGE) + 1}):
        assert await agent_files.save_part(second.model_copy(update=changed)) == unknown
    assert await files.of_project(project.id) == []


async def test_a_file_whose_parts_stopped_to_come_is_removed(
    files: Files, agent_files: AgentFiles, project: Project, agent_id: UUID, tables: str
) -> None:
    first, second, _ = _parts(agent_id, "a.bin", LARGE)
    await agent_files.save_part(first)
    await files.save(project.id, "b.txt", b"b")
    # It may still go on.
    assert await agent_files.save_part(second) == PartKept()
    with psycopg.connect(tables) as connection:
        connection.execute("UPDATE files SET saved_at = saved_at - interval '2 hours'")
    await files.save(project.id, "c.txt", b"c")
    assert isinstance(await agent_files.save_part(second), NotAllowed)
    assert [one.name for one in await files.of_project(project.id)] == [
        "b.txt",
        "c.txt",
    ]


async def test_only_the_worker_that_has_the_turn_is_answered(
    files: Files,
    agent_files: AgentFiles,
    project: Project,
    agent_id: UUID,
    chats: Chats,
    work: Work,
) -> None:
    await files.save(project.id, "a.txt", b"a")
    part = _parts(agent_id, "b.txt", b"b")[0]
    asked = ListFiles(agent_id=agent_id, turn=1), _read(agent_id, "a.txt")
    for changed in ({"turn": 2}, {"agent_id": uuid4()}):
        assert (
            await agent_files.save_part(part.model_copy(update=changed)) == TurnOver()
        )
        assert (
            await agent_files.list_files(asked[0].model_copy(update=changed))
            == TurnOver()
        )
        assert (
            await agent_files.read_part(asked[1].model_copy(update=changed))
            == TurnOver()
        )
    # A chat has no project, so it sees no file of one.
    (run,) = await chats.runs((await chats.begin("a")).id)
    alone = (await work(run.id)).root
    answer = await agent_files.list_files(ListFiles(agent_id=alone, turn=1))
    assert isinstance(answer, FilesListed)
    assert answer.files == ()


async def test_an_agent_whose_type_names_no_tool_for_it_is_refused(
    files: Files,
    agent_files: AgentFiles,
    project: Project,
    threads: Threads,
    work: Work,
) -> None:
    await files.save(project.id, "a.txt", b"a")
    thread = await threads.open(project.id, "Count", None)
    family = await work(await threads.enter(thread.id, "a"))
    await family.spawn("one")
    await family.wait("one")
    (child,) = await family.children()
    await family.begin(child)
    refused = NotAllowed(reason="The type of this agent names no tool for that.")
    assert await agent_files.save_part(_parts(child, "b.txt", b"b")[0]) == refused
    assert await agent_files.read_part(_read(child, "a.txt")) == refused
    # It hears of the files, since an agent that it spawns can open them.
    listed = await agent_files.list_files(ListFiles(agent_id=child, turn=1))
    assert [one.name for one in listed.files] == ["a.txt"]


async def test_a_file_that_is_made_from_an_older_version_is_not_saved(
    files: Files, agent_files: AgentFiles, project: Project, agent_id: UUID
) -> None:
    async def save(content: bytes, made_from: int) -> list[Any]:
        parts = _parts(agent_id, "a.txt", content)
        made = [one.model_copy(update={"made_from": made_from}) for one in parts]
        return [await agent_files.save_part(one) for one in made + made[-1:]]

    # It was removed meanwhile, or was never there.
    assert await save(b"a", 1) == [Outdated(), Outdated()]
    await agent_files.save_part(_parts(agent_id, "a.txt", b"one")[0])
    # An answer that was lost comes again, although the version is the older one then.
    assert await save(b"two", 1) == [FileSaved(version=2)] * 2
    assert await save(b"three", 1) == [Outdated(), Outdated()]
    # Somebody can save it while the parts travel.
    first, second, last = (
        one.model_copy(update={"made_from": 2})
        for one in _parts(agent_id, "a.txt", LARGE)
    )
    assert await agent_files.save_part(first) == PartKept()
    assert await agent_files.save_part(second) == PartKept()
    await files.save(project.id, "a.txt", b"three", FileSide.RESULTS)
    assert await agent_files.save_part(last) == Outdated()
    assert len(await files.versions(project.id, "a.txt")) == 3


@pytest.mark.parametrize(
    ("catalog", "saves", "reads"),
    [
        (("save_text",), True, False),
        (("change_project_file",), True, True),
        (("read_project_file",), False, True),
    ],
    indirect=["catalog"],
)
async def test_an_agent_does_what_its_tools_allow(
    saves: bool, reads: bool, agent_files: AgentFiles, agent_id: UUID
) -> None:
    refused = NotAllowed(reason="The type of this agent names no tool for that.")
    saved = await agent_files.save_part(_parts(agent_id, "b.txt", b"b")[0])
    assert (saved == FileSaved(version=1)) == saves
    assert (saved == refused) != saves
    assert (await agent_files.read_part(_read(agent_id, "b.txt")) == refused) != reads


@pytest.mark.parametrize(
    "changed",
    [
        {"content": b""},
        {"content": b"abcd"},
        {"number": 2},
        {"size": MAX_FILE + 1},
        {"name": "../a.txt"},
    ],
    ids=repr,
)
def test_a_part_that_does_not_fit_its_file_is_no_message(
    changed: dict[str, Any],
) -> None:
    part = _parts(uuid4(), "a.txt", b"abc")[0]
    with pytest.raises(ValidationError):
        given(SavePart, **part.model_dump() | changed)


def test_the_largest_part_fits_into_a_message() -> None:
    part = _parts(uuid4(), "a.bin", bytes(MAX_FILE))[-1]
    sent = to_bytes(part)
    # NATS carries messages of up to 1 MiB.
    assert len(sent) < 1_000_000
    assert from_bytes(SavePart, sent) == part


async def test_a_name_in_other_capital_letters_is_refused(
    api: AsyncClient,
    files: Files,
    agent_files: AgentFiles,
    project: Project,
    agent_id: UUID,
) -> None:
    url = f"/api/projects/{project.id}/files"
    assert (await api.post(f"{url}/Fees.csv", content=b"1")).status_code == 201
    refused = await api.post(f"{url}/fees.csv", content=b"2")
    assert refused.status_code == 409
    assert refused.json()["detail"].startswith("The project has a file Fees.csv")
    # The next version of the same name is not in the way of itself.
    assert (await api.post(f"{url}/Fees.csv", content=b"3")).status_code == 201
    answer = await agent_files.save_part(_parts(agent_id, "FEES.csv", b"4")[0])
    assert isinstance(answer, NotAllowed)
    assert "capital letters" in answer.reason
    # A person can save one of the other letters while the parts travel.
    first, second, last = _parts(agent_id, "Report.csv", LARGE)
    assert await agent_files.save_part(first) == PartKept()
    assert await agent_files.save_part(second) == PartKept()
    await files.save(project.id, "report.csv", b"5")
    assert isinstance(await agent_files.save_part(last), NotAllowed)
    listed = (await api.get(url)).json()
    assert sorted(one["name"] for one in listed) == ["Fees.csv", "report.csv"]


@pytest.fixture
async def on_disk(projects: Projects, project: Project) -> Project:
    return await projects.change(project.id, files_at=FilePlace.DISK)


def _report(agent_id: UUID, name: str, version: int, size: int = 5) -> ReportFile:
    return ReportFile(agent_id=agent_id, turn=1, name=name, version=version, size=size)


async def test_the_server_lists_what_agents_saved_on_a_disk(
    api: AsyncClient,
    files: Files,
    agent_files: AgentFiles,
    on_disk: Project,
    agent_id: UUID,
) -> None:
    for version in (1, 2):
        answer = await agent_files.report_file(_report(agent_id, "fees.csv", version))
        assert answer == FileSaved(version=version)
    # A report that comes again changes nothing.
    await agent_files.report_file(_report(agent_id, "fees.csv", 1))
    url = f"/api/projects/{on_disk.id}/files"
    (listed,) = (await api.get(url)).json()
    assert (listed["name"], listed["version"], listed["size"]) == ("fees.csv", 2, 5)
    assert listed["thread"] == "Count"
    versions = (await api.get(f"{url}/fees.csv")).json()
    assert [one["version"] for one in versions] == [2, 1]
    told = await agent_files.list_files(ListFiles(agent_id=agent_id, turn=1))
    assert isinstance(told, FilesListed)
    assert [one.name for one in told.files] == ["fees.csv"]

    said = "The files of this project lie on a disk of the workers."
    refused = [
        await api.post(f"{url}/fees.csv", content=b"a"),
        await api.get(f"{url}/fees.csv/content"),
    ]
    for one in refused:
        assert one.status_code == 409
        assert one.json()["detail"].startswith(said)
    part = _parts(agent_id, "a.txt", b"a")[0]
    read = ReadPart(agent_id=agent_id, turn=1, name="fees.csv", version=None, number=1)
    for answer in (
        await agent_files.save_part(part),
        await agent_files.read_part(read),
    ):
        assert isinstance(answer, NotAllowed)
        assert answer.reason.startswith(said)
    # It leaves the list. The disk is the matter of a person.
    assert (await api.delete(f"{url}/fees.csv")).status_code == 204
    assert (await api.get(url)).json() == []


async def test_a_report_that_comes_again_counts_its_size_once(
    agent_files: AgentFiles,
    on_disk: Project,
    agent_id: UUID,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(
        "benethos_officina_server.domain.projects.files.MOST_IN_ONE_PLACE", 10
    )
    report = _report(agent_id, "fees.csv", 1, size=10)
    for _ in range(2):
        assert await agent_files.report_file(report) == FileSaved(version=1)
    # The limit holds as before.
    more = await agent_files.report_file(_report(agent_id, "fees.csv", 2, size=1))
    assert isinstance(more, NotAllowed)


async def test_the_name_of_a_removed_result_on_a_disk_is_free(
    files: Files,
    agent_files: AgentFiles,
    on_disk: Project,
    agent_id: UUID,
    removed_files: RemovedFiles,
) -> None:
    await agent_files.report_file(_report(agent_id, "fees.csv", 1))
    await files.remove(on_disk.id, "fees.csv")
    # The worker hears that the file on the disk is a removed result.
    for name in (None, "fees.csv"):
        said = await agent_files.list_files(
            ListFiles(agent_id=agent_id, turn=1, name=name)
        )
        assert isinstance(said, FilesListed)
        assert said.files == ()
        assert [(one.name, one.version) for one in said.removed] == [("fees.csv", 1)]
    # The disk has the first one still, so the worker counts on.
    answer = await agent_files.report_file(_report(agent_id, "fees.csv", 2))
    assert answer == FileSaved(version=2)
    await files.remove(on_disk.id, "fees.csv")
    for gone in (await removed_files.page(on_disk.id)).files:
        await removed_files.delete(on_disk.id, gone.id)
    refused = await agent_files.report_file(_report(agent_id, "fees.csv", 3))
    assert isinstance(refused, NotAllowed)
    assert "lies on the disk" in refused.reason


async def test_a_disk_takes_no_name_in_other_capital_letters(
    agent_files: AgentFiles, on_disk: Project, agent_id: UUID
) -> None:
    await agent_files.report_file(_report(agent_id, "Fees.csv", 1))
    answer = await agent_files.report_file(_report(agent_id, "fees.csv", 1))
    assert isinstance(answer, NotAllowed)
    assert "capital letters" in answer.reason


async def test_a_report_is_refused_where_it_does_not_belong(
    files: Files,
    agent_files: AgentFiles,
    on_disk: Project,
    agent_id: UUID,
    projects: Projects,
    removed_files: RemovedFiles,
) -> None:
    late = _report(agent_id, "a.txt", 1).model_copy(update={"turn": 2})
    assert isinstance(await agent_files.report_file(late), TurnOver)
    # 50 files of the largest size are all that a project has room for.
    for version in range(1, 51):
        report = _report(agent_id, "a.bin", version, MAX_FILE)
        assert isinstance(await agent_files.report_file(report), FileSaved)
    answer = await agent_files.report_file(_report(agent_id, "a.txt", 1))
    assert isinstance(answer, NotAllowed)
    assert "1000 megabytes" in answer.reason
    await files.remove(on_disk.id, "a.bin")
    # It can still come back, and only in the place where it was.
    with pytest.raises(FilesStayError):
        await projects.change(on_disk.id, files_at=FilePlace.SERVER)
    [gone] = (await removed_files.page(on_disk.id)).files
    await removed_files.delete(on_disk.id, gone.id)
    await projects.change(on_disk.id, files_at=FilePlace.SERVER)
    answer = await agent_files.report_file(_report(agent_id, "a.txt", 1))
    assert answer == NotAllowed(reason="The server keeps the files of this project.")


async def test_the_place_changes_only_while_there_are_no_files(
    api: AsyncClient, project: Project, removed_files: RemovedFiles
) -> None:
    url = f"/api/projects/{project.id}"
    assert (await api.get(url)).json()["files_at"] == "server"
    assert (await api.post(f"{url}/files/a.txt", content=b"a")).status_code == 201
    refused = await api.patch(url, json={"files_at": "disk"})
    assert refused.status_code == 409
    assert "has files already" in refused.json()["detail"]
    assert (await api.patch(url, json={"files_at": "server"})).status_code == 200
    await api.delete(f"{url}/files/a.txt")
    refused = await api.patch(url, json={"files_at": "disk"})
    assert "Removed ones count" in refused.json()["detail"]
    [gone] = (await removed_files.page(project.id)).files
    await removed_files.delete(project.id, gone.id)
    changed = await api.patch(url, json={"files_at": "disk"})
    assert changed.json()["files_at"] == "disk"
    assert (await api.patch(url, json={"files_at": "attic"})).status_code == 422
    new = {"name": "lots", "files_at": "disk"}
    assert (await api.post("/api/projects", json=new)).json()["files_at"] == "disk"


async def test_a_worker_learns_the_folder_of_the_files(
    projects: Projects, threads: Threads, work: Work
) -> None:
    for place, ends in ((FilePlace.SERVER, None), (FilePlace.DISK, "lots_")):
        project = await projects.enter(f"{place}-lots", files_at=place)
        thread = await threads.open(project.id, "Count", None)
        family = await work(await threads.enter(thread.id, "a"))
        await family.spawn("one")
        await family.wait("one")
        (child,) = await family.children()
        briefing = await family.begin(child)
        whole = None if ends is None else f"{place}-{ends}{project.id}"
        assert briefing.files_folder == whole
