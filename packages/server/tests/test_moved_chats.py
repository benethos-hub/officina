"""A chat goes into a project and is a thread there."""

from __future__ import annotations

import asyncio
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import (
    AskConsole,
    ConsoleAnswer,
    Done,
    ReadRun,
    SummarizeConversation,
)
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.messaging.turns import Briefing
from benethos_officina_common.states import RunState, ThreadKind
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import (
    ChatAtWorkError,
    Chats,
    ProjectForChat,
    UnknownChatError,
)
from benethos_officina_server.domain.console.conversation import SummarySizes
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.projects.opening import ProjectArchivedError
from benethos_officina_server.domain.projects.projects import (
    NameTakenError,
    Projects,
    UnknownProjectError,
)
from benethos_officina_server.domain.projects.threads import Threads

SMALL = pytest.mark.parametrize(
    "summaries", [SummarySizes(texts_of_chat=50, chat=20)], indirect=True
)


async def _say(chats: Chats, work: Any, chat: UUID | None, text: str) -> UUID:
    """Let a person say something and the agent answer it."""
    if chat is None:
        chat = (await chats.begin(text)).id
    else:
        await chats.write(chat, text)
    family = await work((await chats.runs(chat))[-1].id)
    await family.finish(family.root, f"answer to {text}")
    return chat


def _ask(agent: UUID, turn: int, request: Any) -> AskConsole:
    return AskConsole(
        agent_id=agent, turn=turn, step=2, call_id=str(uuid4()), request=request
    )


async def test_a_chat_becomes_a_thread_with_its_runs(
    chats: Chats, projects: Projects, threads: Threads, work: Any
) -> None:
    project = await projects.enter("yard")
    await threads.open(project.id, "Heat pumps", None)
    chat = await _say(chats, work, None, "Heat pumps")
    moved = await chats.move(chat, project.id)
    assert (moved.id, moved.project_id, moved.title) == (chat, project.id, "Heat pumps")
    assert (moved.kind, moved.short) == (ThreadKind.WORK, "heat-pumps-2")
    assert moved.from_chat is not None
    assert moved.from_chat.after_run == 1
    assert await threads.one(chat) == moved
    assert [one.answer for one in await threads.runs(chat)] == ["answer to Heat pumps"]
    assert (await chats.page()).chats == []
    for again in (
        chats.one(chat),
        chats.write(chat, "x"),
        chats.move(chat, project.id),
    ):
        with pytest.raises(UnknownChatError):
            await again


async def test_a_chat_goes_into_a_new_project(
    chats: Chats, projects: Projects, threads: Threads, work: Any
) -> None:
    chat = await _say(chats, work, None, "Heat pumps")
    moved = await chats.move(chat, ProjectForChat("yard", makes_repository=True))
    project = await projects.one(moved.project_id)
    assert (project.name, project.makes_repository) == ("yard", True)
    kinds = {one.kind for one in await threads.of_project(project.id)}
    assert kinds == {ThreadKind.WORK, ThreadKind.CONSOLE}


async def test_a_chat_goes_into_a_new_project_with_a_repository_of_a_git_server(
    chats: Chats, projects: Projects, work: Any
) -> None:
    chat = await _say(chats, work, None, "Heat pumps")
    remote = "https://git.example.org/team/yard.git"
    moved = await chats.move(chat, ProjectForChat("yard", remote=remote))
    project = await projects.one(moved.project_id)
    assert (project.remote, project.makes_repository) == (remote, False)
    assert project.repository == f"yard_{project.id}"


async def test_a_chat_that_cannot_go_stays(
    chats: Chats, projects: Projects, work: Any
) -> None:
    project = await projects.enter("yard")
    old = await projects.enter("old")
    await projects.archive(old.id)
    at_work = (await chats.begin("Hello")).id
    with pytest.raises(ChatAtWorkError):
        await chats.move(at_work, project.id)
    # The project was entered in the same step and is gone too.
    with pytest.raises(ChatAtWorkError):
        await chats.move(at_work, ProjectForChat("new"))
    assert [one.name for one in await projects.every()] == ["yard"]
    chat = await _say(chats, work, None, "Hello")
    for to, error in (
        (uuid4(), UnknownProjectError),
        (old.id, ProjectArchivedError),
        (ProjectForChat("yard"), NameTakenError),
    ):
        with pytest.raises(error):
            await chats.move(chat, to)
    assert (await chats.one(chat)).title == "Hello"


async def test_whoever_waits_for_a_chat_that_moves_holds_its_project(
    chats: Chats, projects: Projects, database: Database, work: Any
) -> None:
    project = await projects.enter("yard")
    chat = await _say(chats, work, None, "Hello")

    async def lock() -> Any:
        async with database.transaction() as data:
            return await data.threads.lock(chat)

    async with database.transaction() as data:
        await data.projects.lock(project.id)
        await data.chats.lock(chat)
        waits = asyncio.create_task(lock())
        await asyncio.sleep(0.3)
        assert not waits.done()
        await data.chats.move(chat, project.id, "hello", ThreadKind.WORK, 1)
    async with asyncio.timeout(20):
        thread = await waits
    assert thread.project_id == project.id


@SMALL
async def test_the_next_agent_gets_the_chat_as_its_record(
    chats: Chats,
    projects: Projects,
    threads: Threads,
    work: Any,
    console_requests: Console,
) -> None:
    project = await projects.enter("yard", instructions="Be brief.")
    chat = None
    for text in ("one", "two", "three"):
        chat = await _say(chats, work, chat, text)
    assert chat is not None
    fold = (await chats.runs(chat))[-1]
    assert fold.folds_to is not None
    family = await work(fold.id)
    briefing = await family.briefing()
    summary = SummarizeConversation(text="Some questions.")
    call = _ask(family.root, briefing.turn, summary)
    assert isinstance(await console_requests.ask(call), Done)
    await family.finish(family.root)

    await chats.move(chat, project.id)
    family = await work(await threads.enter(chat, "Build it."))
    briefing = await family.briefing()
    assert (briefing.talk, briefing.instructions) == (None, "Be brief.")
    record = briefing.record
    assert record is not None
    assert "runs 1 to 4 were that chat" in record
    assert f"up to run {fold.folds_to}, summed up:\nSome questions." in record
    assert "Its task: one" not in record
    assert "Its answer: answer to three" in record
    assert "read_run" in briefing.type.tools

    async def read(run: int, part: int = 1) -> ConsoleAnswer:
        request = ReadRun(run=run, part=part)
        return await console_requests.ask(_ask(family.root, briefing.turn, request))

    first = await read(1)
    assert isinstance(first, Done)
    assert (
        first.text == "Run 1, finished.\n\nIts task:\none\n\nIts answer:\nanswer to one"
    )
    folded = await read(4)
    assert isinstance(folded, Done)
    assert folded.text.endswith("\n\nSome questions.")
    for wrong in (await read(5), await read(1, part=2)):
        assert isinstance(wrong, NotAllowed)


async def test_an_agent_reads_an_earlier_run_of_its_thread_whole(
    threads: Threads, console: UUID, work: Any, console_requests: Console
) -> None:
    project = (await threads.one(console)).project_id
    thread = await threads.open(project, "Cars", None)
    first = await work(await threads.enter(thread.id, "Count."))
    assert "read_run" not in (await first.briefing()).type.tools
    await first.spawn("a")
    (below,) = await first.new_tasks()
    await first.begin(below)
    await first.finish(below, "Two.")
    await first.begin(first.root)
    await first.finish(first.root, "There are two.")

    second = await work(await threads.enter(thread.id, "Go on."))
    briefing = await second.briefing()
    assert "read_run" in briefing.type.tools
    call = _ask(second.root, briefing.turn, ReadRun(run=1))
    answer = await console_requests.ask(call)
    assert isinstance(answer, Done)
    assert answer.text.startswith("Run 1, finished.\n\nIts task:\nCount.")
    assert "answered:\nTwo." in answer.text
    assert answer.text.endswith("Its answer:\nThere are two.")
    # An agent below the first one has not got the tool.
    await second.spawn("b")
    (helper,) = await second.new_tasks()
    helped = await second.begin(helper)
    assert isinstance(helped, Briefing)
    call = _ask(helper, helped.turn, ReadRun(run=1))
    assert isinstance(await console_requests.ask(call), NotAllowed)


async def test_the_page_moves_a_chat(api: AsyncClient, chats: Chats, work: Any) -> None:
    chat = await _say(chats, work, None, "Heat pumps")
    path = f"/api/chats/{chat}/move"
    project = (await api.post("/api/projects", json={"name": "yard"})).json()["id"]
    both = {"project_id": project, "new_project": {"name": "new"}}
    for wrong in ({}, both, {"new_project": {"name": "a b"}}):
        assert (await api.post(path, json=wrong)).status_code == 422
    for scheme, makes, why in (
        ("http", False, "begins with https://"),
        ("https", True, "has no remote"),
    ):
        remote = f"{scheme}://git.example.org/team/new.git"
        new = {"name": "new", "remote": remote, "makes_repository": makes}
        refused = await api.post(path, json={"new_project": new})
        assert (refused.status_code, why in refused.json()["detail"]) == (422, True)
    assert [one["name"] for one in (await api.get("/api/projects")).json()] == ["yard"]
    unknown = {"project_id": str(uuid4())}
    assert (await api.post(path, json=unknown)).status_code == 404
    taken = await api.post(path, json={"new_project": {"name": "yard"}})
    assert (taken.status_code, taken.json()["detail"]) == (
        409,
        "You have a project with the name yard.",
    )
    moved = await api.post(path, json={"project_id": project})
    assert moved.status_code == 200, moved.text
    assert moved.json()["from_chat"]["after_run"] == 1
    assert (await api.get(f"/api/threads/{chat}")).json() == moved.json()
    assert (await api.get(f"/api/chats/{chat}")).status_code == 404
    assert (await api.post(path, json={"project_id": project})).status_code == 404


@pytest.mark.projects("private")
@pytest.mark.parametrize("where", ["own", "other"])
async def test_a_chat_goes_where_its_user_can_write(
    where: str, api: AsyncClient, work: Any, somebody: Any, give_access: Any
) -> None:
    bo = await somebody("Bo")
    chat = (await bo.api.post("/api/chats", json={"text": "Heat pumps"})).json()
    family = await work(UUID(chat["runs"][0]["id"]))
    await family.finish(family.root, "Loud.")

    async def project_of(page: AsyncClient) -> str:
        made = await page.post("/api/projects", json={"name": "yard"})
        return str(made.json()["id"])

    async def move_to(project_id: object) -> tuple[int, str]:
        body = {"project_id": str(project_id)}
        answer = await bo.api.post(f"/api/chats/{chat['id']}/move", json=body)
        return answer.status_code, answer.text

    other, own = await project_of(api), await project_of(bo.api)
    unknown = await move_to(uuid4())
    assert unknown[0] == 404
    assert await move_to(other) == unknown
    await give_access(UUID(other), bo.id, Access.READ)
    status, why = await move_to(other)
    assert (status, "only where you can write" in why) == (403, True)
    if where == "own":
        assert (await move_to(own))[0] == 200
        return
    await give_access(UUID(other), bo.id, Access.WRITE)
    status, moved = await move_to(other)
    assert status == 200, moved
    # It belongs to the project now, and the owner of that reads it.
    for page in (api, bo.api):
        assert (await page.get(f"/api/threads/{chat['id']}")).text == moved


async def test_the_page_hears_why_a_chat_stays(api: AsyncClient, chats: Chats) -> None:
    chat = await chats.begin("Hello")
    path = f"/api/chats/{chat.id}/move"
    refused = await api.post(path, json={"new_project": {"name": "yard"}})
    assert refused.status_code == 409
    assert "works or waits" in refused.json()["detail"]
    project = (await api.post("/api/projects", json={"name": "old"})).json()["id"]
    await api.post(f"/api/projects/{project}/archive")
    refused = await api.post(path, json={"project_id": project})
    assert (refused.status_code, "archived" in refused.json()["detail"]) == (409, True)
    assert [one.state for one in await chats.runs(chat.id)] == [RunState.OPENED]
