"""A person sends files with a text. They go along with it and are found again."""

from __future__ import annotations

import asyncio
from collections.abc import Sequence
from datetime import UTC, datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from sqlalchemy import text
from sqlalchemy.exc import IntegrityError

from benethos_officina_common.messaging.files import (
    MAX_FILES_OF_TEXT,
    FilesListed,
    ListFiles,
    PartRead,
    ReadPart,
    SavePart,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import AddStep, Step
from benethos_officina_common.states import FilePlace
from benethos_officina_common.texts import (
    MAX_FILE_NAME,
    MAX_FILES_IN_WORDS,
    is_file_name,
)
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.projects import waiting_files as module
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.files import FileRefusedError
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.domain.runs import given_files
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.shared.files import GivenFile
from given_messages import given


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("yard")


class Sender:
    """What a page does with the files of a text."""

    def __init__(self, api: AsyncClient) -> None:
        self.api = api

    async def send(self, name: str, content: bytes = b"1;2") -> str:
        answer = await self.api.post(f"/api/files/{name}", content=content)
        assert answer.status_code == 201, answer.text
        taken: dict[str, Any] = answer.json()
        assert (taken["name"], taken["size"]) == (name, len(content))
        return str(taken["id"])

    async def content(self, file_id: str) -> Response:
        return await self.api.get(f"/api/files/{file_id}/content")

    async def begin(self, words: str, *files: str) -> dict[str, Any]:
        body = {"text": words, "attachments": files}
        answer = await self.api.post("/api/chats", json=body)
        assert answer.status_code == 201, answer.text
        chat: dict[str, Any] = answer.json()
        return chat

    async def thread(self, project_id: UUID) -> str:
        path = f"/api/projects/{project_id}/threads"
        return str((await self.api.post(path, json={"title": "Work"})).json()["id"])

    async def enter(self, thread_id: str, *files: str) -> Response:
        body = {"task": "Look.", "attachments": files}
        return await self.api.post(f"/api/threads/{thread_id}/runs", json=body)

    async def runs(self, thread_id: str) -> list[dict[str, Any]]:
        found: list[dict[str, Any]] = (
            await self.api.get(f"/api/threads/{thread_id}/runs")
        ).json()
        return found

    async def names(self, project_id: UUID) -> list[str]:
        path = f"/api/projects/{project_id}/attachments"
        page = (await self.api.get(path, params={"order": "name"})).json()
        return [one["name"] for one in page["files"]]


@pytest.fixture
def sender(api: AsyncClient) -> Sender:
    return Sender(api)


def _names(files: Sequence[dict[str, Any]]) -> list[tuple[str, str | None]]:
    return [(one["name"], one["named_before"]) for one in files]


async def test_a_file_waits_and_can_be_dropped(sender: Sender) -> None:
    file = await sender.send("plan.png", b"\x89PNG")
    loaded = await sender.content(file)
    assert (loaded.content, loaded.headers["content-type"]) == (b"\x89PNG", "image/png")
    assert loaded.headers["content-disposition"] == 'attachment; filename="plan.png"'
    assert loaded.headers["content-security-policy"].startswith("sandbox")
    path = f"/api/files/{file}"
    assert (await sender.api.delete(path)).status_code == 204
    assert (await sender.api.delete(path)).status_code == 404
    assert (await sender.content(file)).status_code == 404
    assert (await sender.api.post("/api/files/.hidden")).status_code == 422


async def test_an_empty_and_a_large_file_keep_their_content(sender: Sender) -> None:
    for content in (b"", bytes(range(256)) * 8_000):
        file = await sender.send("data.bin", content)
        assert (await sender.content(file)).content == content


async def test_the_files_of_a_chat_belong_to_it(
    sender: Sender, chats: Chats, work: Any, signed_in: Any
) -> None:
    first, second = await sender.send("fees.csv"), await sender.send("fees.csv", b"3")
    chat = await sender.begin("Compare them.", first, second)
    (run,) = chat["runs"]
    assert _names(run["attachments"]) == [
        ("fees.csv", None),
        ("fees-2.csv", "fees.csv"),
    ]
    assert [one["id"] for one in run["attachments"]] == [first, second]
    assert (run["task"], run["attachments"][1]["kind"]) == ("Compare them.", "text/csv")
    # One that went along is no longer a file that waits.
    assert (await sender.api.delete(f"/api/files/{first}")).status_code == 404
    family = await work(UUID(run["id"]))
    briefing = await family.briefing()
    assert briefing.task == (
        "Compare them.\n\nThese files came with it:\n- fees.csv (text/csv, 3 bytes)\n"
        "- fees-2.csv (text/csv, 1 bytes), which the person knows as fees.csv"
    )
    await family.finish(family.root, "Same.")
    third = await sender.send("fees.csv")
    await chats.write(
        UUID(chat["id"]), "And this?", [UUID(third)], by=signed_in.user_id
    )
    newest = (await chats.runs(UUID(chat["id"])))[-1]
    assert [one.name for one in newest.attachments] == ["fees-3.csv"]
    family = await work(newest.id)
    talk = (await family.briefing()).talk
    assert talk is not None
    assert "- fees.csv (text/csv, 3 bytes)" in talk.said[0].text


async def test_a_file_goes_along_once(sender: Sender) -> None:
    file = await sender.send("fees.csv")
    body = {"text": "x", "attachments": [file, file]}
    assert (await sender.api.post("/api/chats", json=body)).status_code == 422
    many = {"text": "x", "attachments": [str(uuid4()) for _ in range(11)]}
    assert (await sender.api.post("/api/chats", json=many)).status_code == 422
    await sender.begin("One", file)
    for gone in (file, str(uuid4())):
        body = {"text": "Two", "attachments": [gone]}
        refused = await sender.api.post("/api/chats", json=body)
        assert refused.status_code == 409
        assert "not at the server any more" in refused.json()["detail"]
    # The chat of the text that was refused is not there either.
    page = (await sender.api.get("/api/chats")).json()
    assert [one["title"] for one in page["chats"]] == ["One"]


async def test_a_name_in_a_chat_and_a_place_at_a_text_are_taken_once(
    sender: Sender, database: Database
) -> None:
    chat = await sender.begin("Look.", await sender.send("fees.csv"))
    chat_id, run_id = UUID(chat["id"]), UUID(chat["runs"][0]["id"])
    other = UUID(await sender.send("plan.md"))
    with pytest.raises(IntegrityError, match="files_chat_name_key"):
        async with database.transaction() as data:
            await data.given_files.give(other, "fees.csv", chat_id=chat_id)
    with pytest.raises(IntegrityError, match="given_files_run_id_place_key"):
        async with database.transaction() as data:
            await data.given_files.put_at_text(other, run_id, 1, None)


async def test_the_files_of_a_task_become_attachments(
    sender: Sender, project: Project, work: Any
) -> None:
    await sender.api.post(f"/api/projects/{project.id}/files/fees.csv", content=b"9")
    thread = await sender.thread(project.id)
    file = await sender.send("fees.csv")
    entered = await sender.enter(thread, file)
    assert entered.status_code == 201, entered.text
    assert await sender.names(project.id) == ["fees-2.csv", "fees.csv"]
    (run,) = await sender.runs(thread)
    assert _names(run["attachments"]) == [("fees-2.csv", "fees.csv")]
    assert run["task"] == "Look."
    family = await work(UUID(run["id"]))
    assert (await family.briefing()).task.endswith(
        "- fees-2.csv (text/csv, 3 bytes), which the person knows as fees.csv"
    )
    await family.finish(family.root, "Seen.")
    await sender.enter(thread)
    later = await work(UUID((await sender.runs(thread))[-1]["id"]))
    record = (await later.briefing()).record
    assert record is not None
    assert "These files came with it: fees-2.csv" in record
    # A person removed the attachment. The text does not name it any more.
    await sender.api.delete(f"/api/projects/{project.id}/files/fees-2.csv")
    assert (await sender.runs(thread))[0]["attachments"] == []
    assert (await sender.content(file)).status_code == 404


async def test_capital_letters_make_no_other_name(
    sender: Sender, project: Project
) -> None:
    await sender.api.post(f"/api/projects/{project.id}/files/fees.csv", content=b"9")
    thread = await sender.thread(project.id)
    files = await sender.send("Fees.csv"), await sender.send("FEES.csv", b"4")
    entered = await sender.enter(thread, *files)
    assert entered.status_code == 201, entered.text
    (run,) = await sender.runs(thread)
    assert _names(run["attachments"]) == [
        ("Fees-2.csv", "Fees.csv"),
        ("FEES-3.csv", "FEES.csv"),
    ]


async def test_the_console_takes_files_too(
    sender: Sender, project: Project, work: Any
) -> None:
    threads = (await sender.api.get(f"/api/projects/{project.id}/threads")).json()
    console = next(one["id"] for one in threads if one["kind"] == "console")
    assert (await sender.enter(console, await sender.send("a.csv"))).status_code == 201
    (run,) = await sender.runs(console)
    assert _names(run["attachments"]) == [("a.csv", None)]
    family = await work(UUID(run["id"]))
    assert "- a.csv (text/csv, 3 bytes)" in (await family.briefing()).task


async def test_a_message_and_an_answer_take_files(
    sender: Sender, project: Project, work: Any
) -> None:
    thread = await sender.thread(project.id)
    await sender.enter(thread)
    family = await work(UUID((await sender.runs(thread))[0]["id"]))
    path = f"/api/agents/{family.root}"
    body: dict[str, Any] = {"text": "m" * 8_000}
    body["attachments"] = [await sender.send("a.csv")]
    sent = await sender.api.post(f"{path}/messages", json=body)
    assert sent.status_code == 204, sent.text
    (message,) = (await family.briefing()).messages
    assert message.text.endswith(
        "m\n\nThese files came with it:\n- a.csv (text/csv, 3 bytes)"
    )
    await family.ask(family.root)
    await family.wait("ask")
    answer = {"answer": "This.", "attachments": [await sender.send("b.csv")]}
    assert (await sender.api.post(f"{path}/answer", json=answer)).status_code == 204
    results = (await family.briefing()).results
    assert results is not None
    assert results.results[0].text == (
        "This.\n\nThese files came with it:\n- b.csv (text/csv, 3 bytes)"
    )
    assert await sender.names(project.id) == ["a.csv", "b.csv"]


async def test_a_project_with_files_on_a_disk_takes_none(
    sender: Sender, projects: Projects, work: Any
) -> None:
    project = await projects.enter("shed", files_at=FilePlace.DISK)
    thread = await sender.thread(project.id)
    file = await sender.send("a.csv")
    refused = await sender.enter(thread, file)
    assert (refused.status_code, "disk" in refused.json()["detail"]) == (409, True)
    assert await sender.runs(thread) == []
    chat = await sender.begin("Look.", file)
    family = await work(UUID(chat["runs"][0]["id"]))
    await family.finish(family.root)
    path = f"/api/chats/{chat['id']}/move"
    refused = await sender.api.post(path, json={"project_id": str(project.id)})
    assert (refused.status_code, "disk" in refused.json()["detail"]) == (409, True)


async def test_a_moved_chat_takes_its_files_along(
    sender: Sender, project: Project, work: Any
) -> None:
    await sender.api.post(f"/api/projects/{project.id}/files/a.csv", content=b"9")
    files = await sender.send("a.csv"), await sender.send("a.csv", b"4")
    chat = await sender.begin("Look.", *files)
    family = await work(UUID(chat["runs"][0]["id"]))
    await family.finish(family.root)
    path = f"/api/chats/{chat['id']}/move"
    moved = await sender.api.post(path, json={"project_id": str(project.id)})
    assert moved.status_code == 200, moved.text
    (run,) = await sender.runs(chat["id"])
    # The text knew both by the name that they had when the person sent them.
    assert _names(run["attachments"]) == [
        ("a-3.csv", "a.csv"),
        ("a-2.csv", "a.csv"),
    ]
    assert await sender.names(project.id) == ["a-2.csv", "a-3.csv", "a.csv"]
    assert (await sender.content(files[1])).content == b"4"


async def test_the_agent_of_a_chat_reads_its_files_alone(
    sender: Sender, agent_files: AgentFiles, work: Any
) -> None:
    await sender.begin("Mine.", await sender.send("other.csv"))
    chat = await sender.begin("Look.", await sender.send("a.csv", b"abc"))
    family = await work(UUID(chat["runs"][0]["id"]))
    turn = family.turn_of(family.root)

    async def read(name: str, version: int | None = None, number: int = 1) -> Any:
        return await agent_files.read_part(
            ReadPart(
                agent_id=family.root,
                turn=turn,
                name=name,
                version=version,
                number=number,
            )
        )

    for version in (None, 1):
        found = await read("a.csv", version)
        assert isinstance(found, PartRead)
        assert (found.content, found.file.version) == (b"abc", 1)
    for wrong in (read("other.csv"), read("a.csv", 2), read("a.csv", number=2)):
        assert isinstance(await wrong, NotAllowed)
    for name, there in ((None, ["a.csv"]), ("a.csv", ["a.csv"]), ("other.csv", [])):
        asked = ListFiles(agent_id=family.root, turn=turn, name=name)
        listed = await agent_files.list_files(asked)
        assert isinstance(listed, FilesListed)
        assert [one.name for one in listed.files] == there
    # It saves nothing there.
    part = given(
        SavePart,
        agent_id=family.root,
        turn=turn,
        name="b.csv",
        size=1,
        file_id=uuid4(),
        number=1,
        content=b"1",
    )
    assert isinstance(await agent_files.save_part(part), NotAllowed)


async def test_an_agent_is_told_the_files_of_its_task_once(
    sender: Sender, project: Project, work: Any, turns: Turns
) -> None:
    thread = await sender.thread(project.id)
    await sender.enter(thread, await sender.send("a.png"), await sender.send("b.csv"))
    family = await work(UUID((await sender.runs(thread))[0]["id"]))
    told = [(one.name, one.version) for one in (await family.briefing()).files]
    assert told == [("a.png", 1), ("b.csv", 1)]
    step = given(Step, number=1, message=b"x")
    await turns.add_step(
        given(
            AddStep,
            agent_id=family.root,
            turn=family.turn_of(family.root),
            step=step,
            takes=(),
        )
    )
    assert (await family.briefing()).files == ()


async def test_what_no_text_took_is_removed_after_a_day(
    sender: Sender, database: Database
) -> None:
    old, kept = await sender.send("old.csv"), await sender.send("kept.csv")
    await sender.begin("Look.", kept)
    async with database.transaction() as data:
        await data.files._connection.execute(
            text("UPDATE files SET saved_at = saved_at - interval '25 hours'")
        )
    new = await sender.send("new.csv")
    stop = asyncio.Event()
    stop.set()
    waiting = WaitingFiles(database)
    await waiting.remove_old()
    await waiting.run(stop)
    found = [(await sender.content(one)).status_code for one in (old, kept, new)]
    assert found == [404, 200, 200]


async def test_files_that_come_at_once_do_not_pass_the_room(
    database: Database, monkeypatch: pytest.MonkeyPatch, signed_in: Any
) -> None:
    monkeypatch.setattr(module, "MOST_IN_ONE_PLACE", 5)
    waiting = WaitingFiles(database)
    answers = await asyncio.gather(
        *(waiting.take("a.csv", b"1;2", by=signed_in.user_id) for _ in range(5)),
        return_exceptions=True,
    )
    assert [isinstance(one, GivenFile) for one in answers].count(True) == 1
    assert [isinstance(one, FileRefusedError) for one in answers].count(True) == 4


async def test_the_place_for_files_has_an_end(
    sender: Sender,
    project: Project,
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
    signed_in: Any,
) -> None:
    monkeypatch.setattr(given_files, "MOST_IN_ONE_PLACE", 5)
    monkeypatch.setattr(module, "MOST_IN_ONE_PLACE", 7)
    files = await sender.send("a.csv"), await sender.send("b.csv")
    with pytest.raises(FileRefusedError, match="Too many files wait"):
        await WaitingFiles(database).take("c.csv", b"1;2", by=signed_in.user_id)
    refused = await sender.api.post("/api/files/c.csv", content=b"1;2")
    assert refused.status_code == 409
    body = {"text": "Look.", "attachments": files}
    assert (await sender.api.post("/api/chats", json=body)).status_code == 409
    thread = await sender.thread(project.id)
    assert (await sender.enter(thread, *files)).status_code == 409
    assert (await sender.enter(thread, files[0])).status_code == 201


def test_a_name_with_a_very_long_ending_gets_a_number_all_the_same() -> None:
    name = "a." + "x" * (MAX_FILE_NAME - 2)
    found = given_files._free(name, {name})
    assert is_file_name(found)
    assert found.startswith("a-2.x")


def test_the_names_of_the_files_fit_behind_the_longest_text() -> None:
    name = "a" * (MAX_FILE_NAME - 5) + ".docx"
    file = GivenFile(
        id=uuid4(),
        name=name,
        size=20_000_000,
        saved_at=datetime.now(UTC),
        named_before=name,
    )
    words = given_files.files_in_words([file] * MAX_FILES_OF_TEXT)
    # Two line ends stand between the text and them.
    assert len(words) + 2 <= MAX_FILES_IN_WORDS
