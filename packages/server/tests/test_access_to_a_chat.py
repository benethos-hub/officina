"""What the owner of a chat, those with an access and all others can do with it.

Who has an access to read reads the chat with everything in it. With one to write the
user lets its agent work too. The owner alone changes the chat itself and decides on a
command. For everybody else the chat does not exist, also for an administrator. The
tests ask the whole server, with every path to something of a chat.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import dataclass
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response

from benethos_officina_common.states import AgentState
from benethos_officina_common.users import Role
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.rights import Right, Ruling
from benethos_officina_server.web import who_may
from benethos_officina_server.web.paths import PATHS
from benethos_officina_server.web.refusals import NO_MORE
from given_chats import (
    OF_A_CHAT,
    WENT_ALONG,
    chat_that_waits,
    nowhere,
    point_in,
    told,
)

Work = Callable[[UUID], Awaitable[Any]]
LETS_DO = {
    "reader": {Right.READ},
    "writer": {Right.READ, Right.OPERATE},
    "owner": {Right.READ, Right.OPERATE, Right.OWN},
}
NOBODY = ("stranger", "administrator")
# What a person may do comes in the order of the rights, so nothing is changed before it
# was read.
ACTS = sorted(OF_A_CHAT, key=lambda act: PATHS[act].right.value)
VERDICT = "POST /api/agents/{agent_id}/verdict"


@dataclass(frozen=True)
class Page:
    """The page of a user, by what the user has at the chat of the test."""

    id: UUID
    api: AsyncClient

    async def ask(self, act: str, body: Any = None, **ids: Any) -> Response:
        method, path = act.split()
        return await self.api.request(method, path.format(**ids), json=body)

    async def read(self, path: str, **query: Any) -> Any:
        answer = await self.api.get(path, params=query)
        assert answer.status_code == 200, (path, answer.text)
        return answer.json()


@pytest.fixture
async def chat(api: AsyncClient, work: Work, database: Database) -> dict[str, Any]:
    """The ids of a chat of the user of the test, whose agent waits."""
    return await chat_that_waits(api, work, database)


@pytest.fixture
async def people(
    api: AsyncClient, user_id: UUID, chat: dict[str, Any], somebody: Any
) -> dict[str, Page]:
    owner = Page(user_id, api)
    people = {"owner": owner}
    for name, access in (("reader", "read"), ("writer", "write")):
        one = await somebody(name)
        people[name] = Page(one.id, one.api)
        await _share(owner, chat["chat_id"], one.id, access)
    for name, role in (("stranger", Role.USER), ("administrator", Role.ADMINISTRATOR)):
        one = await somebody(name, role)
        people[name] = Page(one.id, one.api)
    return people


async def _share(owner: Page, chat_id: str, to: UUID, access: str) -> None:
    act = "PUT /api/chats/{chat_id}/members/{user_id}"
    given = await owner.ask(act, {"access": access}, chat_id=chat_id, user_id=to)
    assert given.status_code == 200, given.text


async def _whole(owner: Page, chat: dict[str, Any]) -> list[Any]:
    """Return what a chat holds, and what its agent does."""
    path, run = f"/api/chats/{chat['chat_id']}", f"/api/runs/{chat['run_id']}"
    parts = (path, f"{path}/members", f"{run}/agents", f"{run}/events", "/api/waiting")
    return [await owner.read(one) for one in parts]


@pytest.mark.parametrize("who", NOBODY)
async def test_a_shared_chat_does_not_exist_for_all_others(
    who: str, people: dict[str, Page], chat: dict[str, Any]
) -> None:
    before = await _whole(people["owner"], chat)
    for act, body in OF_A_CHAT.items():
        nothing = told(await people[who].ask(act, **nowhere()))
        assert nothing[0] == 404, act
        for sent in (body, {"wrong": 1}):
            assert told(await people[who].ask(act, sent, **chat)) == nothing, act
    assert await _whole(people["owner"], chat) == before


@pytest.mark.parametrize("who", LETS_DO)
async def test_an_access_lets_its_user_do_what_it_is_for(
    who: str, people: dict[str, Page], chat: dict[str, Any]
) -> None:
    before = await _whole(people["owner"], chat)
    for act in ACTS:
        answer = await people[who].ask(act, OF_A_CHAT[act], **chat)
        is_allowed = PATHS[act].right in LETS_DO[who]
        assert (answer.status_code != 403) == is_allowed, (act, answer.text)
        # That the chat is there is no secret to who reads it.
        is_unknown = answer.status_code == 404
        assert is_unknown == (act == WENT_ALONG and who == "owner"), act
        assert answer.status_code < 500 and answer.status_code != 422, act
    if who == "reader":
        assert await _whole(people["owner"], chat) == before


@pytest.mark.parametrize("who", [*NOBODY, *LETS_DO])
async def test_each_act_in_a_chat_asks_once_more(
    who: str,
    people: dict[str, Page],
    chat: dict[str, Any],
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """An access can end after the server asked for it in front of the path."""
    before = await _whole(people["owner"], chat)
    monkeypatch.setattr(who_may, "has_right", lambda *_: Ruling.ALLOWED)
    for act in ACTS:
        answer = await people[who].ask(act, OF_A_CHAT[act], **chat)
        if who in NOBODY:
            nothing = await people[who].ask(act, OF_A_CHAT[act], **nowhere())
            assert answer.status_code == 404, act
            assert told(answer) == told(nothing), act
        elif PATHS[act].right in LETS_DO[who]:
            assert answer.status_code != 403, (act, answer.text)
        elif act == WENT_ALONG:
            # Only a file that waits can be dropped.
            assert answer.status_code == 404
        else:
            assert answer.status_code == 403, (act, answer.text)
            why = NO_MORE
            if "/members" in act:
                why = "Only the owner of a chat shares it."
            # A move says why the project does not take the chat.
            assert act.endswith("/move") or answer.json() == {"detail": why}, act
    if who in (*NOBODY, "reader"):
        assert await _whole(people["owner"], chat) == before


async def test_a_point_in_a_chat_is_for_who_reads_the_chat(
    people: dict[str, Page],
    chat: dict[str, Any],
    database: Database,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    number = await point_in(chat, people["administrator"].api, database)
    act = "GET /api/points/{number}"
    nothing = told(await people["stranger"].ask(act, **nowhere()))
    for _ in range(2):
        for who in LETS_DO:
            answer = await people[who].ask(act, number=number)
            assert answer.json()["text"] == "A pump is loud.", who
        # The administrator owns the project of the point. That opens nothing.
        for who in NOBODY:
            assert told(await people[who].ask(act, number=number)) == nothing, who
        # The second time the check in front of the path lets everybody through.
        monkeypatch.setattr(who_may, "has_right", lambda *_: Ruling.ALLOWED)


async def test_a_chat_says_what_the_one_who_asks_has_there(
    people: dict[str, Page], chat: dict[str, Any]
) -> None:
    path = f"/api/chats/{chat['chat_id']}"
    found = {who: await people[who].read(path) for who in LETS_DO}
    has = {who: one["access"] for who, one in found.items()}
    assert has == {"reader": "read", "writer": "write", "owner": "owner"}
    # Everything else is the same for all of them.
    for one in found.values():
        del one["access"]
    assert found["reader"] == found["writer"] == found["owner"]
    renamed = await people["owner"].ask(f"PATCH {path}", {"title": "Pumps"})
    assert (renamed.json()["access"], renamed.json()["title"]) == ("owner", "Pumps")
    begun = await people["reader"].ask("POST /api/chats", {"text": "Boilers"})
    assert begun.json()["access"] == "owner"


async def test_a_writer_lets_the_agent_work(
    people: dict[str, Page], chat: dict[str, Any]
) -> None:
    owner, writer = people["owner"], people["writer"]
    user = {"id": str(writer.id), "name": "writer"}
    line = f"POST /api/chats/{chat['chat_id']}/runs"
    mine = (await owner.ask(line, {"text": "What of the noise?"})).json()
    theirs = (await writer.ask(line, {"text": "And gas?"})).json()
    assert (theirs["entered_by_user"], theirs["state"]) == (user, "waiting")
    # A text of the owner that waits goes out of the line, and the own one stays.
    out = await writer.ask(f"POST /api/runs/{mine['id']}/take-out")
    assert (out.status_code, out.json()["stopped_by_user"]) == (200, user)
    answer = {"answer": "For an old house."}
    answered = await writer.ask(f"POST /api/agents/{chat['agent_id']}/answer", answer)
    assert answered.status_code == 204, answered.text
    stopped = await writer.ask(f"POST /api/runs/{chat['run_id']}/stop")
    assert (stopped.status_code, stopped.json()["stopped_by_user"]) == (200, user)
    runs = (await owner.read(f"/api/chats/{chat['chat_id']}"))["runs"]
    assert [(one["id"], one["state"]) for one in runs] == [
        (chat["run_id"], "stopped"),
        (mine["id"], "stopped"),
        (theirs["id"], "opened"),
    ]


async def test_the_owner_alone_decides_on_a_command(
    people: dict[str, Page], chat: dict[str, Any]
) -> None:
    owner, body = people["owner"], OF_A_CHAT[VERDICT]

    async def commands(who: str) -> list[str]:
        waiting = await people[who].read("/api/waiting")
        return [one["command"]["command"] for one in waiting if one["command"]]

    for who in ("reader", "writer"):
        refused = await people[who].ask(VERDICT, body, **chat)
        assert told(refused) == (403, '{"detail":"Only the owner does this."}')
        # It is in the list of the one who decides on it.
        assert (await commands(who), await commands("owner")) == ([], ["make"])
    assert (await owner.ask(VERDICT, body, **chat)).status_code == 204
    assert await commands("owner") == []


async def test_the_lists_hold_what_an_access_opens(
    people: dict[str, Page], chat: dict[str, Any]
) -> None:
    chat_id, run_id = chat["chat_id"], chat["run_id"]
    begun = await people["reader"].ask("POST /api/chats", {"text": "Heat pumps too"})
    own = begun.json()["id"]

    async def lists(page: Page) -> tuple[set[str], ...]:
        found = (await page.read("/api/search", text="heat"))["chats"]["hits"]
        runs = await page.read("/api/runs")
        at_work = await page.read("/api/runs", at_work=True)
        behind = await page.read("/api/waiting")
        return (
            {one["id"] for one in found},
            {one["thread_id"] for one in runs},
            {one["thread_id"] for one in at_work},
            # What waits is for who can let the agent go on.
            {one["thread_id"] for one in behind},
        )

    for who in ("owner", "writer"):
        assert await lists(people[who]) == ({chat_id},) * 4, who
    assert await lists(people["reader"]) == (*({chat_id, own},) * 3, set())
    for who in NOBODY:
        assert await lists(people[who]) == (set(),) * 4, who
    # A run of it is a place in the list of the runs.
    for who in LETS_DO:
        assert await people[who].read("/api/runs", after=run_id) == []
    unknown = await people["stranger"].api.get(f"/api/runs?after={run_id}")
    assert unknown.status_code == 404


async def test_a_pause_in_a_chat_is_ended_by_who_can_write(
    people: dict[str, Page], work: Work
) -> None:
    owner, every = people["owner"], "POST /api/agents/go-on"
    begun = (await owner.ask("POST /api/chats", {"text": "Gas"})).json()
    for who, access in (("reader", "read"), ("writer", "write")):
        await _share(owner, begun["id"], people[who].id, access)
    family = await work(UUID(begun["runs"][0]["id"]))
    await family.pause(reason="money")
    for who in ("reader", *NOBODY):
        assert await people[who].read("/api/waiting/pauses") == [], who
        ended = await people[who].ask(every, {"reason": "money"})
        assert ended.status_code == 204
        assert await family.state() == AgentState.PAUSED, who
    (pause,) = await people["writer"].read("/api/waiting/pauses")
    assert (pause["thread_id"], pause["project_id"]) == (begun["id"], None)
    ended = await people["writer"].ask(every, {"reason": "money"})
    assert ended.status_code == 204
    assert await family.state() == AgentState.READY


async def test_a_file_that_a_writer_sends_along_is_of_the_chat(
    people: dict[str, Page], chat: dict[str, Any]
) -> None:
    owner, writer = people["owner"], people["writer"]
    sent = (await writer.api.post("/api/files/gas.csv", content=b"3;4")).json()["id"]
    content = f"/api/files/{sent}/content"
    assert (await owner.api.get(content)).status_code == 404
    text = {"text": "And gas?", "attachments": [sent]}
    entered = await writer.ask("POST /api/chats/{chat_id}/runs", text, **chat)
    assert entered.status_code == 201, entered.text
    for who in LETS_DO:
        assert (await people[who].api.get(content)).content == b"3;4", who
    for who in NOBODY:
        assert (await people[who].api.get(content)).status_code == 404, who
    # It goes out of sight with the chat, also for the one who sent it.
    end = f"DELETE /api/chats/{chat['chat_id']}/members/{writer.id}"
    assert (await owner.ask(end)).status_code == 204
    assert (await writer.api.get(content)).status_code == 404
    assert (await owner.api.get(content)).content == b"3;4"


async def test_an_access_to_one_chat_opens_no_other(
    people: dict[str, Page], chat: dict[str, Any]
) -> None:
    owner, writer = people["owner"], people["writer"]
    other = (await owner.ask("POST /api/chats", {"text": "Not for you"})).json()
    nothing = told(await writer.ask("GET /api/chats/{chat_id}", chat_id=uuid4()))
    path = f"/api/chats/{other['id']}"
    for act, body in ((f"GET {path}", None), (f"POST {path}/runs", {"text": "Two"})):
        assert told(await writer.ask(act, body)) == nothing
    run = f"/api/runs/{other['runs'][0]['id']}"
    assert (await writer.api.get(run)).status_code == 404
    # A file that waits for its text stays with the one who sent it.
    sent = (await owner.api.post("/api/files/plan.csv", content=b"1;2")).json()["id"]
    assert (await writer.api.get(f"/api/files/{sent}/content")).status_code == 404
    assert (await owner.api.get(f"/api/files/{sent}/content")).content == b"1;2"
