"""A person takes along what happened in the threads of a project."""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging import event_data
from benethos_officina_common.messaging import events as kinds
from benethos_officina_common.states import (
    Author,
    ProjectAct,
    RunState,
    ThreadKind,
)
from benethos_officina_common.texts import cut_text
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.projects import histories
from benethos_officina_server.domain.projects.projects import Project, Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.shared.projects import NewThread
from benethos_officina_server.shared.runs import NewRun
from given_messages import given

# What the fixture ``one_time`` says.
THEN = "2001-02-03 04:05 (UTC+00:00)"


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter("parking")


async def _archive(api: AsyncClient, project_id: UUID) -> dict[str, str]:
    answer = await api.get(f"/api/projects/{project_id}/download")
    assert answer.status_code == 200, answer.text
    with ZipFile(BytesIO(answer.content)) as archive:
        assert archive.testzip() is None
        return {one: archive.read(one).decode() for one in archive.namelist()}


async def _ask_the_coordinator(threads: Threads, project_id: UUID) -> None:
    """Begin a run of the console. It is told how the other threads ended."""
    lines = await threads.of_project(project_id)
    (console,) = [one.id for one in lines if one.kind == ThreadKind.CONSOLE]
    await threads.enter(console, "Is it done?")


def _lines(text: str) -> list[Any]:
    assert text.endswith("\n")
    return [json.loads(line) for line in text[:-1].split("\n")]


def _called(tool: str, arguments: str) -> event_data.ToolCalledData:
    text = cut_text(arguments)
    return event_data.ToolCalledData(call_id="a", tool=tool, arguments=text)


def _returned(tool: str, result: str) -> event_data.ToolReturnedData:
    return event_data.ToolReturnedData(
        call_id="a", tool=tool, succeeded=True, result=cut_text(result)
    )


@pytest.mark.usefixtures("one_time")
async def test_a_thread_and_the_console_go_along(
    api: AsyncClient,
    project: Project,
    threads: Threads,
    work: Any,
    events: Events,
    messages: Messages,
    signed_in: Any,
) -> None:
    by, name = UUID(signed_in.user["id"]), signed_in.user["name"]
    thread = await threads.open(project.id, "Count the fees", None, by=by)
    run_id = await threads.enter(thread.id, "Count them.\n\n# All", by=by)
    family = await work(run_id)
    frame = family._frame
    for kind, data in (
        (kinds.ToolCalled, _called("read_file", '{"path": "\u00c4.py"}')),
        (kinds.ToolReturned, _returned("read_file", "1: x")),
    ):
        await events.take(kind(**frame(family.root), data=data))
    await messages.write(family.root, "Faster.", by=by)
    await family.finish(family.root, "Seven.")
    await _ask_the_coordinator(threads, project.id)

    found = await _archive(api, project.id)
    at = f"threads/count-the-fees_{thread.id}"
    assert list(found) == [
        "project.md",
        "files.md",
        "project.json",
        "changes.md",
        "console/console.md",
        "console/run-1.jsonl",
        "console/run-1.md",
        f"{at}/thread.md",
        f"{at}/run-1.jsonl",
        f"{at}/run-1.md",
    ]
    assert found[f"{at}/thread.md"] == (
        "# Count the fees\n\n"
        "- Thread `count-the-fees`, open\n"
        f"- Opened by {name} on {THEN}\n\n"
        f"## Run 1\n\n- Entered by {name} on {THEN}\n- State: finished\n\n"
        "### Task\n\n> Count them.\n>\n> # All\n\n"
        "### Messages to its agents\n\n"
        f"- {THEN}, {name}. It came too late\n\n  > Faster.\n\n"
        "### Answer\n\n> Seven.\n"
    )
    assert found[f"{at}/run-1.md"] == (
        "# Run 1 of Count the fees\n\n"
        f"- State: finished\n- Entered on {THEN}\n"
        "- dispatcher: finished, 2 tokens in and 3 out\n\n"
        "## 2001-02-03\n\n"
        '- 04:05:06 **dispatcher** used read_file with `{"path": "\u00c4.py"}`.'
        " It gave `1: x`\n"
        "- 04:05:06 **dispatcher** finished:\n\n  > Seven.\n\n"
        f"- 04:05:06 **dispatcher** ended before a message from {name} came:\n\n"
        "  > Faster.\n"
    )
    # The file has the events as the API sends them.
    sent = (await api.get(f"/api/runs/{run_id}/events")).json()
    assert _lines(found[f"{at}/run-1.jsonl"]) == sent
    assert "\u00c4.py" in found[f"{at}/run-1.jsonl"]
    told = found["console/console.md"]
    assert f"- Opened by the server on {THEN}\n" in told
    notice = "run 1 of the thread `count-the-fees`: finished\n\n  > Seven.\n"
    assert f"### What the server told it\n\n- {THEN}, {notice}" in told
    # Nothing has begun there.
    assert found["console/run-1.jsonl"] == ""
    assert found["console/run-1.md"].endswith("\n\nNothing has happened in it.\n")
    assert "\n\nThe folder `threads` holds a folder for each" in found["project.md"]


@pytest.mark.usefixtures("one_time")
async def test_what_persons_did_with_the_project_goes_along(
    api: AsyncClient, signed_in: Any, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(histories, "_AT_ONCE", 2)
    made = await api.post("/api/projects", json={"name": "parking"})
    path = f"/api/projects/{made.json()['id']}"
    link = {"name": "docs", "address": "https://docs.example/a"}
    assert (await api.post(f"{path}/links", json=link)).is_success
    changed = {"description": "Counts.", "notices": False}
    assert (await api.patch(path, json=changed)).is_success
    found = await _archive(api, UUID(made.json()["id"]))
    by = f"{THEN}, {signed_in.user['name']}"
    assert found["changes.md"] == (
        "# What persons did with parking\n\n"
        f"- {by}: entered\n"
        f"- {by}: link added: docs\n"
        f"- {by}: changed: description, notices\n"
    )


@pytest.mark.usefixtures("one_time")
async def test_what_a_person_did_about_another_user_names_that_user(
    api: AsyncClient,
    project: Project,
    database: Database,
    signed_in: Any,
    another_user_id: UUID,
) -> None:
    acts: list[tuple[ProjectAct, tuple[str, ...], str]] = [
        (ProjectAct.SHARED, ("read",), "shared with Bo: read"),
        (ProjectAct.ACCESS_CHANGED, ("write",), "access changed for Bo: write"),
        (ProjectAct.SHARE_ENDED, (), "share ended with Bo"),
        (ProjectAct.HANDED_OVER, ("parking-2",), "handed over to Bo: parking-2"),
    ]
    async with database.transaction() as data:
        for act, about, _ in acts:
            await data.project_steps.add(
                project.id, act, signed_in.user_id, *about, about_user=another_user_id
            )
    told = (await _archive(api, project.id))["changes.md"].splitlines()
    by = f"- {THEN}, {signed_in.user['name']}"
    assert told[-4:] == [f"{by}: {words}" for *_, words in acts]
    # Each act about a user has its words.
    assert {act for act, *_ in acts} == histories._LINKS.keys()


async def test_what_has_the_form_of_a_secret_is_struck_in_every_file(
    api: AsyncClient,
    project: Project,
    threads: Threads,
    work: Any,
    events: Events,
    messages: Messages,
    database: Database,
) -> None:
    # The two are made up here, so that no line of this file looks like one.
    key, word = "gh" + "p_" + "a1B2" * 9, "p4ss" + "w0rd" * 3
    said = f"Use {key}, and the pass" + f"word is {word}."
    # The title is a part of the name of a folder, in small letters.
    thread = await threads.open(project.id, f"With {key}", None)
    run_id = await threads.enter(thread.id, f"The task. {said}")
    family = await work(run_id)

    async def take(kind: Any, data: Any) -> None:
        await events.take(kind(**family._frame(family.root), data=data))

    started = given(
        event_data.AgentStartedData,
        agent="reader",
        model="small",
        task=cut_text(said),
        record=cut_text(said),
        from_memory=cut_text(said),
        attachments=cut_text(said),
    )
    await take(kinds.AgentStarted, started)
    # A command stands in the arguments as a text inside of a text.
    command = json.dumps({"command": f'login "{said}"\n'})
    await take(kinds.ToolCalled, _called("run_command", command))
    await take(kinds.ToolReturned, _returned("run_command", said))
    asked = json.dumps({"question": said, "tried": said})
    await take(kinds.ToolCalled, _called("ask_above", asked))
    await messages.write(family.root, said)
    await family.finish(family.root, f"The answer. {said}")
    async with database.transaction() as data:
        await data.conversations.summarize(run_id, said)
    await _ask_the_coordinator(threads, project.id)

    found = await _archive(api, project.id)
    assert len(found) == 10
    for name, text in found.items():
        assert key not in text, name
        assert word not in text, name
    at = f"threads/{thread.short}_{thread.id}"
    mark = "[struck: "
    assert found[f"{at}/thread.md"].startswith(f"# With {mark}a token of GitHub]\n")
    counts = {name.split("/")[-1]: text.count(mark) for name, text in found.items()}
    assert counts["thread.md"] == 1 + 2 * len(("task", "message", "answer", "summary"))
    # What came with the task stands in the file with the events alone.
    assert counts["run-1.md"] == 1 + 2 * 7
    assert found[f"{at}/run-1.jsonl"].count(mark) == 2 * 10
    # The notice to the console has the answer of the run.
    assert counts["console.md"] == 2
    # A line of the events is JSON all the same.
    assert _lines(found[f"{at}/run-1.jsonl"])[0]["kind"] == "agent_started"


async def test_what_keeps_the_project_in_order_goes_along(
    api: AsyncClient, project: Project, database: Database, work: Any
) -> None:
    async with database.transaction() as data:
        kind = ThreadKind.UPKEEP
        new = NewThread(uuid4(), project.id, "Upkeep", "upkeep", kind, Author.SERVER)
        await data.threads.add(new)
        run = NewRun(
            id=uuid4(),
            task="Sort them.",
            state=RunState.STOPPED,
            entered_by=Author.SERVER,
            thread_id=new.id,
            place=1,
        )
        await data.runs.add(run)
    found = await _archive(api, project.id)
    assert [one for one in found if one.startswith("upkeep/")] == [
        "upkeep/upkeep.md",
        "upkeep/run-1.jsonl",
        "upkeep/run-1.md",
    ]
    assert "### Task\n\n> Sort them.\n" in found["upkeep/upkeep.md"]


async def test_a_chat_that_came_into_the_project_goes_along(
    api: AsyncClient, project: Project, chats: Chats, work: Any
) -> None:
    chat = await chats.begin("How many cars?")
    family = await work((await chats.runs(chat.id))[-1].id)
    await family.finish(family.root, "Nine.")
    # The chats of a user are no part of a project.
    assert "Nine." not in "".join((await _archive(api, project.id)).values())
    await chats.move(chat.id, project.id)
    found = await _archive(api, project.id)
    told = found[f"threads/how-many-cars_{chat.id}/thread.md"]
    assert "- It was a chat up to run 1 and came into the project on " in told
    assert "### Answer\n\n> Nine.\n" in told


async def test_a_run_is_read_in_parts(
    api: AsyncClient,
    project: Project,
    threads: Threads,
    work: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    monkeypatch.setattr(histories, "_AT_ONCE", 2)
    thread = await threads.open(project.id, "Count", None)
    first = await threads.enter(thread.id, "One.")
    second = await threads.enter(thread.id, "Two.")
    family = await work(first)
    for _ in range(4):
        await family.answered()
    await family.finish(family.root, "Seven.")
    # The next one works while its project is downloaded.
    await (await work(second)).requested()
    found = await _archive(api, project.id)
    at = f"threads/count_{thread.id}"
    lines = _lines(found[f"{at}/run-1.jsonl"])
    assert [one["seq"] for one in lines] == [1, 2, 3, 4, 5]
    assert found[f"{at}/run-1.md"].endswith("finished:\n\n  > Seven.\n")
    assert [one["kind"] for one in _lines(found[f"{at}/run-2.jsonl"])] == [
        "model_requested"
    ]
    assert found[f"{at}/run-2.md"].splitlines()[2] == "- State: running"
    assert found[f"{at}/thread.md"].index("> One.") < found[f"{at}/thread.md"].index(
        "> Two."
    )


async def test_a_message_stands_with_the_run_that_it_went_to(
    api: AsyncClient, project: Project, threads: Threads, work: Any, messages: Messages
) -> None:
    thread = await threads.open(project.id, "Count", None)
    for text in ("One.", "Two."):
        family = await work(await threads.enter(thread.id, text))
        await messages.write(family.root, f"To {text}")
        await family.finish(family.root)
    found = await _archive(api, project.id)
    runs = found[f"threads/count_{thread.id}/thread.md"].split("\n## Run ")[1:]
    assert [("To One." in one, "To Two." in one) for one in runs] == [
        (True, False),
        (False, True),
    ]


async def test_the_threads_of_another_project_stay_out(
    api: AsyncClient, project: Project, projects: Projects, threads: Threads
) -> None:
    other = await projects.enter("other")
    await threads.enter((await threads.open(other.id, "Secret", None)).id, "A plan.")
    found = await _archive(api, project.id)
    assert not [one for one in found if one.startswith("threads/")]
    assert "A plan." not in "".join(found.values())
