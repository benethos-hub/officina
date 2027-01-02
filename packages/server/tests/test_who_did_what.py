"""Every act of a person is done once, and each says afterwards who did it.

A new path that changes something fails the test at the end until it is done here, or
stands in the list of those that leave no trace.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from pathlib import Path
from typing import Any
from uuid import UUID

import pytest
from fastapi.routing import APIRoute
from httpx import AsyncClient

from benethos_officina_common.messaging.console import (
    AskConsole,
    Done,
    ListThreads,
    ReadThread,
)
from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.tree import AskVerdict
from benethos_officina_common.messaging.turns import (
    AddStep,
    CloseCopy,
    CopyClosed,
    Step,
)
from benethos_officina_common.states import ResultState
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog, read_catalog
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.domain.users.entrance import Entrance
from given_browsers import PASSWORD, first_sign_in
from given_messages import given

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
# This name occurs nowhere else.
NAME = "Zerafine"
Work = Callable[[UUID], Awaitable[Any]]

# Agreed on: nobody has to know who did these.
NO_TRACE = {
    "PATCH /api/chats/{chat_id}",
    "POST /api/threads/{thread_id}/go-on",
    # The wish goes, and so does the user at it.
    "DELETE /api/agents/{agent_id}/compaction",
    # The file goes.
    "DELETE /api/files/{file_id}",
    # Nobody but the owner of the chat can do these.
    "PUT /api/chats/{chat_id}/members/{user_id}",
    "DELETE /api/chats/{chat_id}/members/{user_id}",
}


@pytest.fixture
def catalog() -> Catalog:
    """The types of the repository, so that agents are told their real texts."""
    return read_catalog(Path(__file__).resolve().parents[3] / "config")


class Person:
    """The page of a user who signed in. It keeps which acts were done."""

    def __init__(self, api: AsyncClient) -> None:
        self._api = api
        self.user: dict[str, str] = {}
        self.done: set[str] = set()
        self._other: str | None = None

    async def enter(self, password: str) -> None:
        await first_sign_in(self._api, NAME, password, OWN)
        found = (await self.read("/api/session"))["user"]
        self.user = {"id": found["id"], "name": NAME}

    async def do(self, act: str, body: Any = None, /, **names: Any) -> Any:
        """Do an act and return the answer. ``names`` go into the path."""
        method, path = act.split()
        content = {"content": body} if isinstance(body, bytes) else {"json": body}
        answer = await self._api.request(
            method, path.format(**names), headers=OWN, **content
        )
        assert answer.is_success, (act, answer.text)
        self.done.add(act)
        return answer.json() if answer.content else None

    async def read(self, path: str, **query: Any) -> Any:
        answer = await self._api.get(path, params=query)
        assert answer.is_success, (path, answer.text)
        return answer.json()

    async def another_user(self) -> str:
        """Return the id of another user, made once. It is no act of this test."""
        if self._other is None:
            new = {"name": "Bo", "proof": {"password": PASSWORD}}
            answer = await self._api.post("/api/users", json=new, headers=OWN)
            self._other = str(answer.json()["user"]["id"])
        return self._other

    async def newest_change(self, project_id: str) -> tuple[str, list[str]]:
        """Return the newest act at a project, which this user has to have done."""
        page = await self.read(f"/api/projects/{project_id}/changes", most=1)
        (step,) = page["steps"]
        assert step["by_user"] == self.user
        return step["what"], step["about"]


@pytest.fixture
async def person(api: AsyncClient, entrance: Entrance) -> Person:
    person = Person(api)
    await person.enter((await entrance.users.create_administrator(NAME)).password)
    return person


@pytest.fixture
async def project(person: Person) -> str:
    body = {"name": "parking", "makes_repository": True}
    entered = await person.do("POST /api/projects", body)
    assert await person.newest_change(entered["id"]) == ("entered", [])
    return str(entered["id"])


async def _change_the_remote(person: Person) -> None:
    """Do every act at the remote, in a project that has one from its start."""
    body = {"name": "cars", "remote": "https://git.example.org/cars.git"}
    project = (await person.do("POST /api/projects", body))["id"]
    at = {"project_id": project}

    async def does(act: str, body: Any = None) -> Any:
        await person.do(act, body, **at)
        return await person.newest_change(project)

    path = "/api/projects/{project_id}"
    other = {"remote": "https://git.example.org/lorries.git", "description": "Cars."}
    assert await does(f"PATCH {path}", other) == ("changed", ["description", "remote"])
    product = {"git_server": "gitea"}
    assert await does(f"PATCH {path}", product) == ("changed", ["git_server"])
    secret = {"secret": "made-up-one", "user": "git"}
    assert await does(f"PUT {path}/credential", secret) == ("credential_set", [])
    kept = await person.read(f"/api/projects/{project}")
    assert kept["credential_by_user"] == person.user
    assert await does(f"DELETE {path}/credential") == ("credential_removed", [])
    other_user = await person.another_user()
    assert await does(f"PUT {path}/owner", {"user_id": other_user}) == (
        "handed_over",
        [],
    )


async def _change_the_project(person: Person, project: str) -> None:
    at = {"project_id": project}

    async def does(act: str, body: Any = None, /, **names: Any) -> Any:
        await person.do(act, body, **at, **names)
        return await person.newest_change(project)

    path = "/api/projects/{project_id}"
    described = await does(f"PATCH {path}", {"description": "Cars."})
    assert described == ("changed", ["description"])
    link = {"name": "docs", "address": "https://docs.example/parking"}
    assert await does(f"POST {path}/links", link) == ("link_added", ["docs"])
    link["name"] = "guide"
    changed = await does(f"PUT {path}/links/{{name}}", link, name="docs")
    assert changed == ("link_changed", ["docs"])
    gone = await does(f"DELETE {path}/links/{{name}}", name="guide")
    assert gone == ("link_removed", ["guide"])
    other = await person.another_user()
    member = f"{path}/members/{{user_id}}"
    shared = await does(f"PUT {member}", {"access": "read"}, user_id=other)
    assert shared == ("shared", ["read"])
    ended = await does(f"DELETE {member}", user_id=other)
    assert ended == ("share_ended", [])
    assert await does(f"POST {path}/archive") == ("archived", [])
    assert await does(f"POST {path}/take-back") == ("taken_back", [])


async def _change_files(person: Person, project: str) -> None:
    at = {"project_id": project, "name": "plan.csv"}
    path = "/api/projects/{project_id}"
    saved = await person.do(f"POST {path}/files/{{name}}", b"1;2", **at)
    assert saved["by_user"] == person.user
    await person.do(f"DELETE {path}/files/{{name}}", **at)
    assert await person.newest_change(project) == ("file_removed", ["plan.csv"])
    page = await person.read(f"/api/projects/{project}/removed-files")
    (removed,) = page["files"]
    assert removed["removed_by_user"] == person.user
    back = f"{path}/removed-files/{{removed_id}}"
    await person.do(f"POST {back}/bring-back", **at, removed_id=removed["id"])
    assert await person.newest_change(project) == ("file_brought_back", ["plan.csv"])
    await person.do(f"DELETE {path}/files/{{name}}", **at)
    page = await person.read(f"/api/projects/{project}/removed-files")
    await person.do(f"DELETE {back}", **at, removed_id=page["files"][0]["id"])
    assert await person.newest_change(project) == ("file_deleted", ["plan.csv"])


async def _reach_an_agent(
    person: Person, family: Any, verdicts: Verdicts, turns: Turns
) -> Any:
    """Write to an agent, answer it and judge its command. Return what it gets.

    Who answered and who judged stands in the events. ``test_users_of_acts`` reads it.
    """
    at = {"agent_id": family.root}
    path = "/api/agents/{agent_id}"

    async def agent() -> Any:
        (found, *_) = await person.read(f"/api/runs/{family.run_id}/agents")
        return found

    await person.do(f"POST {path}/messages", {"text": "Use euros."}, **at)
    (waits,) = (await agent())["messages"]
    assert waits["by_user"] == person.user
    told = []
    for number in (1, 2):
        add = given(
            AddStep,
            agent_id=family.root,
            turn=family.turn_of(family.root),
            step=given(Step, number=number, message=b"text"),
            takes=(),
        )
        told.append(await turns.add_step(add))
    await person.do(f"POST {path}/compaction", {"keep": "The prices."}, **at)
    assert (await agent())["compaction_wish"]["by_user"] == person.user
    await person.do(f"DELETE {path}/compaction", **at)
    assert (await agent())["compaction_wish"] is None
    await family.ask(family.root)
    command = AskVerdict(
        agent_id=family.root,
        turn=family.turn_of(family.root),
        step=2,
        call_id="b",
        command="make",
        reason="Who knows?",
    )
    await verdicts.ask(command)
    await family.wait("ask", "b")
    await person.do(f"POST {path}/answer", {"answer": "So."}, **at)
    judged = {"step": 2, "call_id": "b", "verdict": "allow"}
    await person.do(f"POST {path}/verdict", judged, **at)
    told.append(await family.begin(family.root))
    await family.pause()
    await person.do(f"POST {path}/go-on", **at)
    assert (await agent())["went_on_by_user"] == person.user
    told.append(await family.begin(family.root))
    await family.pause(reason="money")
    await person.do("POST /api/agents/go-on", {"reason": "money"})
    now = await agent()
    assert (now["state"], now["went_on_by_user"]) == ("ready", person.user)
    return told, await family.begin(family.root)


class Yard:
    """What the acts at threads need beside the page."""

    def __init__(
        self,
        person: Person,
        project: str,
        work: Work,
        closing: Closing,
        to_close: list[CloseCopy],
    ) -> None:
        self.person = person
        self.project = project
        self.told: list[Any] = []
        self._work = work
        self._closing = closing
        self._to_close = to_close

    async def thread(self, title: str) -> str:
        body = {"title": title}
        path = "POST /api/projects/{project_id}/threads"
        thread = await self.person.do(path, body, project_id=self.project)
        assert thread["opened_by_user"] == self.person.user
        return str(thread["id"])

    async def enter(self, thread: str, task: str, kind: str | None = None) -> str:
        body = {"task": task, "type": kind}
        path = "POST /api/threads/{thread_id}/runs"
        run = await self.person.do(path, body, thread_id=thread)
        assert run["entered_by_user"] == self.person.user
        return str(run["id"])

    async def begin(self, run: str) -> Any:
        """Begin a run and keep what its agent is told."""
        family = await self._work(UUID(run))
        self.told.append(await family.begin(family.root))
        return family

    async def finish(self, family: Any, answer: str = "done") -> None:
        await family.finish(family.root, answer)
        await self.close_copies(family)

    async def close_copies(self, family: Any) -> None:
        """Answer as the worker that closes the copies. The next run waits for it."""
        await family.new_tasks()
        for task in self._to_close:
            closed = given(
                CopyClosed,
                task=task.id,
                owner=task.workplace.owner,
                branch=None,
                kept=None,
            )
            await self._closing.closed(closed)


@pytest.fixture
def yard(
    person: Person,
    project: str,
    work: Work,
    closing: Closing,
    to_close: list[CloseCopy],
) -> Yard:
    return Yard(person, project, work, closing, to_close)


async def _work_in_threads(yard: Yard, verdicts: Verdicts, turns: Turns) -> str:
    """Do every act at a thread and at its runs. Return the thread."""
    person, thread = yard.person, await yard.thread("Count cars")
    family = await yard.begin(await yard.enter(thread, "Count them.", "engineer"))
    yard.told.append(await _reach_an_agent(person, family, verdicts, turns))
    second = await yard.enter(thread, "Count bicycles.")
    out = await person.do("POST /api/runs/{run_id}/take-out", run_id=second)
    assert out["stopped_by_user"] == person.user
    await yard.finish(family, "There are nine cars.")
    third = await yard.enter(thread, "Count again.", "engineer")
    family = await yard.begin(third)
    stopped = await person.do("POST /api/runs/{run_id}/stop", run_id=third)
    assert stopped["stopped_by_user"] == person.user
    await yard.close_copies(family)
    await person.do("POST /api/threads/{thread_id}/go-on", thread_id=thread)
    return thread


async def _close_threads(yard: Yard, database: Database, thread: str) -> None:
    person = yard.person
    path = "POST /api/threads/{thread_id}/"
    body = {"take_result": True}
    closed = await person.do(f"{path}close", body, thread_id=thread)
    assert closed["closed_by_user"] == person.user
    assert closed["result"]["confirmed_by_user"] == person.user
    # The coordinator took the result, and it stayed out. So the thread is open again.
    async with database.transaction() as data:
        await data.results.ask(UUID(thread), ResultState.BESIDE)
        await data.threads.reopen(UUID(thread))
    assert (await person.read(f"/api/threads/{thread}"))["closed_by_user"] is None
    asked = await person.do(f"{path}bring-in", thread_id=thread)
    assert asked["closed_by_user"] == person.user
    assert asked["result"]["confirmed_by_user"] is None
    asked_for = ("result_asked_for", ["Count cars"])
    assert await person.newest_change(yard.project) == asked_for
    async with database.transaction() as data:
        await data.results.set_state(UUID(thread), ResultState.FAILED)
    left = await person.do(f"{path}leave-result", thread_id=thread)
    assert left["result"]["confirmed_by_user"] is None
    assert await person.newest_change(yard.project) == ("result_left", ["Count cars"])
    opened = await person.do(f"{path}reopen", thread_id=thread)
    assert opened["closed_by_user"] is None
    opened_again = ("thread_opened_again", ["Count cars"])
    assert await person.newest_change(yard.project) == opened_again


async def _ask_for_a_request(yard: Yard, database: Database) -> None:
    """Take a result in a project that names its Git server, and ask once more."""
    person, own = yard.person, yard.project
    body = {
        "name": "fees",
        "remote": "https://git.example.org/fees.git",
        "git_server": "gitea",
    }
    yard.project = (await person.do("POST /api/projects", body))["id"]
    thread = await yard.thread("Count fees")
    run = await yard.enter(thread, "Count them.", "engineer")
    family = await yard.begin(run)
    async with database.transaction() as data:
        await data.runs._connection.exec_driver_sql(
            "UPDATE runs SET branch = 'fees', commit = %(commit)s WHERE id = %(run)s",
            {"commit": "0a" * 20, "run": UUID(run)},
        )
    await yard.finish(family)
    path = "POST /api/threads/{thread_id}/"
    body = {"take_result": True}
    result = (await person.do(f"{path}close", body, thread_id=thread))["result"]
    assert result["state"] == "requesting"
    assert result["confirmed_by_user"] == person.user
    # Its agent ends without a request.
    asks = await _next_run(person, thread)
    assert asks is not None
    await yard.finish(await yard.begin(asks))
    result = (await person.do(f"{path}bring-in", thread_id=thread))["result"]
    assert result["state"] == "requesting"
    assert result["confirmed_by_user"] == person.user
    asked_for = ("result_asked_for", ["Count fees"])
    assert await person.newest_change(yard.project) == asked_for
    yard.project = own


async def _change_the_memory(yard: Yard, marking_of: Any) -> None:
    person, at = yard.person, {"project_id": yard.project}

    async def does(what: str, point: Any, body: Any, method: str = "POST") -> None:
        act = f"{method} /api/points/{{number}}{what}"
        point = await person.do(act, body, number=point["id"])
        assert point["steps"][-1]["by_user"] == person.user, what

    note = await person.do(
        "POST /api/projects/{project_id}/notes", {"text": "Ask Ben."}, **at
    )
    assert note["steps"][-1]["by_user"] == person.user
    await does("/take-back", note, {"reason": "Done."})
    path = "POST /api/projects/{project_id}/points"
    entry = await person.do(
        path, {"kind": "fact", "text": "Two gates.", "pinned": True}, **at
    )
    assert entry["steps"][-1]["by_user"] == person.user
    await does("", entry, {"text": "Three gates."}, "PATCH")
    await does("/block", entry, {"reason": "Wrong."})
    await does("/undo", entry, {})
    thread = await yard.thread("Fees")
    family = await yard.begin(await yard.enter(thread, "Look.", "engineer"))
    await marking_of(family).mark(point_kind=PointKind.FACT, text="The fee is two.")
    await yard.finish(family)
    points = (await person.read(f"/api/projects/{yard.project}/points"))["points"]
    (offer,) = [one for one in points if one["state"] == "offered"]
    await does("/decision", offer, {"answer": "leave"})
    await does("/use-again", offer, {})
    path = f"/api/projects/{yard.project}/memory/archive"
    seen = (await person.read(path))["unreferenced"]["seen"]
    act = "POST /api/projects/{project_id}/memory/archive/clearing"
    await person.do(act, {"what": "unreferenced", "seen": seen}, **at)
    assert await person.newest_change(yard.project) == (
        "archive_cleared",
        ["unreferenced"],
    )


async def _pack_the_repository(
    person: Person, project: str, database: Database
) -> None:
    # A worker made the repository with the first run.
    async with database.transaction() as data:
        await data.runs._connection.exec_driver_sql(
            "UPDATE runs SET start_commit = %(commit)s", {"commit": "0a" * 20}
        )
    act = "POST /api/projects/{project_id}/repository-pack"
    await person.do(act, project_id=project)
    assert await person.newest_change(project) == ("repository_packed", [])
    # A pack that waits already is not asked for anew.
    await person.do(act, project_id=project)
    page = await person.read(f"/api/projects/{project}/changes", most=2)
    assert [one["what"] for one in page["steps"]].count("repository_packed") == 1


async def _talk_in_a_chat(yard: Yard) -> None:
    person = yard.person
    chat = await person.do("POST /api/chats", {"text": "What is a ramp?"})
    assert chat["opened_by_user"] == person.user
    at = {"chat_id": chat["id"]}
    await person.do("PATCH /api/chats/{chat_id}", {"title": "Ramps"}, **at)
    member = at | {"user_id": await person.another_user()}
    path = "/api/chats/{chat_id}/members/{user_id}"
    await person.do(f"PUT {path}", {"access": "read"}, **member)
    await person.do(f"DELETE {path}", **member)
    (first,) = chat["runs"]
    assert first["entered_by_user"] == person.user
    family = await yard.begin(first["id"])
    await yard.finish(family)
    path = "POST /api/chats/{chat_id}/runs"
    second = await person.do(path, {"text": "And a gate?"}, **at)
    assert second["entered_by_user"] == person.user
    family = await yard.begin(second["id"])
    await yard.finish(family)
    body = {"project_id": yard.project}
    await person.do("POST /api/chats/{chat_id}/move", body, **at)
    assert await person.newest_change(yard.project) == ("chat_taken_in", ["Ramps"])


async def _next_run(person: Person, thread: str) -> str | None:
    runs = await person.read(f"/api/threads/{thread}/runs")
    return next((one["id"] for one in runs if one["state"] == "opened"), None)


async def _talk_in_the_console(yard: Yard, console: Console) -> None:
    """Have the coordinator look at what was done, and its conversation folded."""
    person = yard.person
    threads = await person.read(f"/api/projects/{yard.project}/threads")
    (line,) = [one["id"] for one in threads if one["kind"] == "console"]
    others = [one["short"] for one in threads if one["kind"] != "console"]
    text = await yard.enter(line, "Look around.")
    while (run := await _next_run(person, line)) is not None:
        family = await yard.begin(run)
        looks: list[Any] = [ListThreads()]
        looks += [ReadThread(thread=one) for one in others]
        for step, request in enumerate(looks, 20):
            answer = await console.ask(
                AskConsole(
                    agent_id=family.root,
                    turn=family.turn_of(family.root),
                    step=2 * step,
                    call_id="a",
                    request=request,
                )
            )
            assert isinstance(answer, Done), answer
            yard.told.append(answer)
        await yard.finish(family)
    # The notices of the server came first, and the text was read as well.
    assert (await person.read(f"/api/runs/{text}"))["state"] == "finished"
    act = "POST /api/projects/{project_id}/console/fold"
    fold = await person.do(act, {"keep": "The prices."}, project_id=yard.project)
    assert fold["entered_by_user"] == person.user
    await yard.begin(fold["id"])


async def _do_what_belongs_to_no_project(person: Person) -> None:
    taken = await person.do("POST /api/files/{name}", b"1;2", name="plan.csv")
    await person.do("DELETE /api/files/{file_id}", file_id=taken["id"])
    kept = await person.do("PUT /api/settings", {"writing_rules": "Be brief."})
    assert (kept["by_user"], kept["changed_at"] is None) == (person.user, False)
    assert (await person.read("/api/settings"))["by_user"] == person.user


def _acts_of(api: AsyncClient) -> set[str]:
    """Return every path that changes something but for those about the users."""
    app = api._transport.app  # type: ignore[attr-defined]
    ways_in = ("/api/session", "/api/me/", "/api/users")
    return {
        f"{method} {route.path}"
        for route in app.routes
        if isinstance(route, APIRoute)
        for method in route.methods - {"GET", "HEAD"}
        if not f"{route.path}/".startswith(ways_in)
    }


async def test_every_act_says_who_did_it_and_no_agent_learns_of_it(
    yard: Yard,
    api: AsyncClient,
    database: Database,
    verdicts: Verdicts,
    turns: Turns,
    console_requests: Console,
    marking_of: Any,
    request: pytest.FixtureRequest,
) -> None:
    person = yard.person
    await _change_the_remote(person)
    await _change_the_project(person, yard.project)
    await _change_files(person, yard.project)
    thread = await _work_in_threads(yard, verdicts, turns)
    await _change_the_memory(yard, marking_of)
    await _close_threads(yard, database, thread)
    await _ask_for_a_request(yard, database)
    await _pack_the_repository(person, yard.project, database)
    await _talk_in_a_chat(yard)
    await _talk_in_the_console(yard, console_requests)
    await _do_what_belongs_to_no_project(person)
    assert person.done == _acts_of(api)
    assert person.done > NO_TRACE

    queues = ("published", "to_close", "to_bring_in", "to_remove")
    sent = [request.getfixturevalue(one) for one in queues]
    told = "\n".join(repr(one) for one in (*yard.told, *sent))
    # What was done is in there, so the search looks at the right texts.
    for words in ("Count cars", "Use euros.", "nine cars", "Three gates."):
        assert words in told
    assert NAME not in told
    assert person.user["id"] not in told
    assert UUID(person.user["id"]).hex not in told
