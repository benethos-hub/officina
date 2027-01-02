"""What holds for the user of an act: who counts, who may, and what stays of them."""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import ASGITransport, AsyncClient

from benethos_officina_common.messaging.event_data import (
    CommandCheckedData,
    PersonMessageData,
    ToolReturnedData,
)
from benethos_officina_common.messaging.events import (
    CommandChecked,
    MessageTaken,
    ToolReturned,
)
from benethos_officina_common.messaging.tree import AskVerdict
from benethos_officina_common.messaging.turns import AddStep, Step
from benethos_officina_common.states import Author
from benethos_officina_common.texts import cut_text
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects import waiting_files
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.rights import UserGoneError
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.turns.events import Events
from benethos_officina_server.domain.turns.turns import Turns
from benethos_officina_server.domain.users.entrance import Entrance
from given_browsers import PASSWORD, first_sign_in
from given_messages import given

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
PROOF = {"password": PASSWORD}


class Person:
    """The browser of a user."""

    def __init__(self, api: AsyncClient, name: str, headers: dict[str, str]) -> None:
        app = api._transport.app  # type: ignore[attr-defined]
        self.name = name
        self.browser = AsyncClient(
            transport=ASGITransport(app=app),
            base_url="http://127.0.0.1",
            headers=headers,
        )
        self.user: dict[str, str] = {}

    async def enter(self, password: str) -> Person:
        await first_sign_in(self.browser, self.name, password)
        found = (await self.get("/api/session"))["user"]
        self.user = {"id": found["id"], "name": self.name}
        return self

    async def get(self, path: str, **query: Any) -> Any:
        answer = await self.browser.get(path, params=query)
        assert answer.is_success, answer.text
        return answer.json()

    async def post(self, path: str, body: Any = None) -> Any:
        answer = await self.browser.post(path, json=body)
        assert answer.is_success, answer.text
        return answer.json() if answer.content else None


@pytest.fixture
async def ada(api: AsyncClient, entrance: Entrance) -> Person:
    """An administrator."""
    made = await entrance.users.create_administrator("Ada")
    return await Person(api, "Ada", OWN).enter(made.password)


@pytest.fixture
async def bo(api: AsyncClient, ada: Person) -> Person:
    """A user who is no administrator."""
    made = await ada.post("/api/users", {"name": "Bo", "proof": PROOF})
    return await Person(api, "Bo", OWN).enter(made["password"])


@pytest.fixture
async def parking(ada: Person, bo: Person, give_access: Any) -> str:
    """The path of a project of Ada, in which Bo can write."""
    fields = {"name": "parking", "makes_repository": True}
    project = (await ada.post("/api/projects", fields))["id"]
    await give_access(UUID(project), UUID(bo.user["id"]), Access.WRITE)
    return f"/api/projects/{project}"


@pytest.fixture
async def line(ada: Person, parking: str) -> str:
    """The address at which both enter runs in the line of one thread."""
    thread = await ada.post(f"{parking}/threads", {"title": "Line"})
    return f"/api/threads/{thread['id']}/runs"


async def test_a_token_counts_as_its_user(
    api: AsyncClient, bo: Person, line: str
) -> None:
    new = {"name": "a trial", "days": 1, "proof": PROOF}
    made = await bo.post("/api/me/tokens", new)
    program = Person(api, "a trial", {"Authorization": f"Bearer {made['value']}"})
    run = await program.post(line, {"task": "a task"})
    assert run["entered_by_user"] == bo.user


@pytest.mark.parametrize("name", ["by", "by_id", "by_user", "entered_by_id"])
async def test_no_request_takes_a_user(
    ada: Person, bo: Person, line: str, name: str
) -> None:
    body = {"task": "a task", name: ada.user["id"]}
    answer = await bo.browser.post(line, json=body)
    assert answer.status_code == 422
    settings = {"writing_rules": "Be brief.", name: ada.user["id"]}
    answer = await ada.browser.put("/api/settings", json=settings)
    assert answer.status_code == 422


async def test_a_removed_user_leaves_the_id_and_no_name(
    ada: Person, bo: Person
) -> None:
    project = await bo.post("/api/projects", {"name": "parking"})
    changes = f"/api/projects/{project['id']}/changes"
    given = await bo.browser.put(
        f"/api/projects/{project['id']}/owner", json={"user_id": ada.user["id"]}
    )
    assert given.is_success, given.text
    assert (await ada.get(changes))["steps"][0]["by_user"] == bo.user
    path = f"/api/users/{bo.user['id']}"
    changed = await ada.browser.patch(path, json={"name": "Bob", "proof": PROOF})
    assert changed.is_success, changed.text
    # The name is the one of today.
    named = bo.user | {"name": "Bob"}
    assert (await ada.get(changes))["steps"][0]["by_user"] == named
    gone = await ada.browser.request("DELETE", path, json={"proof": PROOF})
    assert gone.is_success, gone.text
    nameless = bo.user | {"name": None}
    assert (await ada.get(changes))["steps"][0]["by_user"] == nameless


async def test_a_project_belongs_to_the_user_who_enters_it(
    ada: Person, bo: Person, parking: str
) -> None:
    yard = await bo.post("/api/projects", {"name": "yard"})
    assert yard["owner"] == bo.user
    # Whoever reads a project is told whose it is.
    owners = {one["name"]: one["owner"] for one in await bo.get("/api/projects")}
    assert owners == {"parking": ada.user, "yard": bo.user}
    page = await bo.get("/api/overview/projects")
    assert {one["name"]: one["owner"] for one in page["projects"]} == owners
    assert (await bo.get(parking))["owner"] == ada.user


async def test_a_chat_that_begins_a_project_gives_it_its_user(
    bo: Person, database: Database
) -> None:
    chat = await bo.post("/api/chats", {"text": "Heat pumps"})
    await bo.post(f"/api/runs/{chat['runs'][0]['id']}/stop")
    to = {"new_project": {"name": "yard"}}
    moved = await bo.post(f"/api/chats/{chat['id']}/move", to)
    project = await bo.get(f"/api/projects/{moved['project_id']}")
    assert project["owner"] == bo.user


async def test_a_user_who_is_gone_enters_no_project(projects: Projects) -> None:
    with pytest.raises(UserGoneError):
        await projects.enter("parking", by=uuid4())
    assert await projects.every() == []


async def test_who_was_just_removed_is_told_so_at_a_new_project(
    bo: Person, projects: Projects, monkeypatch: pytest.MonkeyPatch
) -> None:
    async def gone(*given: Any, **named: Any) -> None:
        raise UserGoneError

    monkeypatch.setattr(projects, "enter", gone)
    answer = await bo.browser.post("/api/projects", json={"name": "parking"})
    assert (answer.status_code, answer.json()) == (
        401,
        {"detail": "Nobody is signed in."},
    )


async def test_an_administrator_alone_changes_the_settings(
    ada: Person, bo: Person
) -> None:
    body = {"writing_rules": "Be brief."}
    refused = await bo.browser.put("/api/settings", json=body)
    assert refused.status_code == 403
    assert "administrator" in refused.json()["detail"]
    assert (await bo.get("/api/settings"))["changed_at"] is None
    assert (await ada.browser.put("/api/settings", json=body)).status_code == 200
    kept = await bo.get("/api/settings")
    assert (kept["writing_rules"], kept["by_user"]) == ("Be brief.", ada.user)


async def test_settings_that_stay_as_they_are_keep_who_changed_them(
    ada: Person, bo: Person
) -> None:
    path = f"/api/users/{bo.user['id']}"
    role = {"role": "administrator", "proof": PROOF}
    assert (await ada.browser.patch(path, json=role)).is_success

    async def sets(person: Person, **settings: Any) -> dict[str, Any]:
        answer = await person.browser.put("/api/settings", json=settings)
        assert answer.is_success, answer.text
        kept: dict[str, Any] = answer.json()
        return kept

    # The first values are no change either.
    assert (await sets(bo))["by_user"] is None
    kept = await sets(ada, writing_rules="Be brief.")
    assert kept["by_user"] == ada.user
    # Spaces around a text are no part of it.
    assert await sets(bo, writing_rules=" Be brief. ") == kept
    changed = await sets(
        bo, writing_rules="Be brief.", new_project={"threads_at_work": 5}
    )
    assert changed["by_user"] == bo.user
    assert changed["changed_at"] > kept["changed_at"]


async def test_nobody_fills_the_room_of_another(
    ada: Person, bo: Person, database: Database, monkeypatch: pytest.MonkeyPatch
) -> None:
    monkeypatch.setattr(waiting_files, "MOST_IN_ONE_PLACE", 5)

    async def sends(person: Person) -> int:
        sent = await person.browser.post("/api/files/plan.csv", content=b"1;2")
        return sent.status_code

    assert [await sends(bo), await sends(bo), await sends(ada)] == [201, 409, 201]


async def test_a_file_at_a_text_belongs_to_the_one_who_sent_it(
    ada: Person, bo: Person
) -> None:
    sent = await bo.browser.post("/api/files/plan.csv", content=b"1;2")
    file_id = sent.json()["id"]
    path = f"/api/files/{file_id}"

    async def tries(one: str) -> list[tuple[int, str]]:
        """Return what Ada is told when she uses a file."""
        text = {"text": "Read it.", "attachments": [one]}
        begun = await ada.browser.post("/api/chats", json=text)
        dropped = await ada.browser.delete(f"/api/files/{one}")
        return [
            (answer.status_code, answer.text.replace(one, "<id>"))
            for answer in (begun, dropped)
        ]

    # She learns no more than of an id that nobody has, and reads nothing of it.
    of_another = await tries(file_id)
    assert of_another == await tries(str(uuid4()))
    assert {status for status, _ in of_another} <= {404, 409, 422}
    assert (await ada.browser.get(f"{path}/content")).status_code == 404
    assert (await bo.browser.get(f"{path}/content")).content == b"1;2"
    text = {"text": "Read it.", "attachments": [file_id]}
    assert (await bo.post("/api/chats", text))["opened_by_user"] == bo.user


async def test_the_first_who_stops_a_run_counts(
    ada: Person, bo: Person, line: str
) -> None:
    run = await ada.post(line, {"task": "a task"})
    stop = f"/api/runs/{run['id']}/stop"
    assert (await ada.post(stop))["stopped_by_user"] == ada.user
    assert (await bo.post(stop))["stopped_by_user"] == ada.user


async def test_a_change_that_changes_nothing_leaves_no_trace(ada: Person) -> None:
    project = await ada.post("/api/projects", {"name": "parking"})
    path = f"/api/projects/{project['id']}"
    link = {"name": "docs", "address": "https://docs.example/a?key=1"}
    await ada.post(f"{path}/links", link)
    assert (await ada.browser.put(f"{path}/links/docs", json=link)).is_success
    same = {"description": project["description"], "notices": project["notices"]}
    assert (await ada.browser.patch(path, json=same)).is_success
    assert (await ada.browser.delete(f"{path}/credential")).is_success
    steps = (await ada.get(f"{path}/changes"))["steps"]
    # The name of the link stands there, and not its address.
    assert [(one["what"], one["about"]) for one in steps] == [
        ("link_added", ["docs"]),
        ("entered", []),
    ]


async def test_the_changes_of_a_project_come_in_pages(
    ada: Person, bo: Person, parking: str
) -> None:
    path = parking
    for person, name in ((bo, "one"), (ada, "two"), (bo, "three")):
        thread = await person.post(f"{path}/threads", {"title": name})
        at = f"/api/threads/{thread['id']}"
        await person.post(f"{at}/close", {"take_result": False})
        await person.post(f"{at}/reopen")
    first = await ada.get(f"{path}/changes", most=3)
    assert [(one["about"], one["by_user"]) for one in first["steps"]] == [
        (["three"], bo.user),
        (["two"], ada.user),
        (["one"], bo.user),
    ]
    last = await ada.get(f"{path}/changes", after=first["steps"][-1]["number"])
    assert [one["what"] for one in last["steps"]] == ["entered"]
    for wrong in ({"most": 0}, {"most": 101}):
        answer = await ada.browser.get(f"{path}/changes", params=wrong)
        assert answer.status_code == 422
    nowhere = await ada.browser.get(f"/api/projects/{uuid4()}/changes")
    assert nowhere.status_code == 404


async def test_what_no_person_did_names_no_user(
    ada: Person, database: Database, parking: str
) -> None:
    saved = await ada.browser.post(f"{parking}/files/plan.csv", content=b"1;2")
    assert saved.json()["by_user"] == ada.user
    project_id = UUID(parking.rpartition("/")[2])
    # The coordinator removes a file straight at the storage.
    async with database.transaction() as data:
        await data.files.remove(project_id, "plan.csv", Author.COORDINATOR, None)
    (removed,) = (await ada.get(f"{parking}/removed-files"))["files"]
    assert (removed["removed_by"], removed["removed_by_user"]) == ("coordinator", None)
    (console,) = await ada.get(f"{parking}/threads")
    assert (console["opened_by_user"], console["closed_by_user"]) == (None, None)


Work = Callable[[UUID], Awaitable[Any]]


async def test_an_event_names_the_user_whose_act_it_tells_of(
    ada: Person,
    bo: Person,
    line: str,
    work: Work,
    turns: Turns,
    verdicts: Verdicts,
    events: Events,
) -> None:
    run = await ada.post(line, {"task": "a task", "type": "engineer"})
    family = await work(UUID(run["id"]))
    at = f"/api/agents/{family.root}"
    turn = {"agent_id": family.root, "turn": family.turn_of(family.root)}

    async def step(number: int, *takes: UUID) -> Any:
        one = given(Step, number=number, message=b"text")
        return await turns.add_step(given(AddStep, **turn, step=one, takes=takes))

    await bo.post(f"{at}/messages", {"text": "Use euros."})
    (message,) = (await step(1)).messages
    await step(2, message.id)
    taken = PersonMessageData(id=message.id, text=cut_text(message.text))
    await events.take(MessageTaken(**family._frame(family.root), data=taken))
    ask = {"step": 2, "call_id": "b", "command": "make", "reason": "Who knows?"}
    await family.ask(family.root)
    await verdicts.ask(AskVerdict(**turn, **ask))
    await family.wait("ask", "b")
    await bo.post(f"{at}/answer", {"answer": "So."})
    await ada.post(f"{at}/verdict", {"step": 2, "call_id": "b", "verdict": "refuse"})
    await family.begin(family.root)
    for stage in ("judge", "person"):
        checked = CommandCheckedData(
            call_id="b",
            stage=stage,
            verdict="unsure",
            reason=cut_text(""),
            input_tokens=0,
            output_tokens=0,
        )
        await events.take(CommandChecked(**family._frame(family.root), data=checked))
    for call_id in ("ask", "b"):
        returned = ToolReturnedData(
            call_id=call_id, tool="a_tool", succeeded=True, result=cut_text("So.")
        )
        await events.take(ToolReturned(**family._frame(family.root), data=returned))
    await ada.post(f"{at}/messages", {"text": "Too late."})
    await family.finish(family.root)

    sent = await ada.get(f"/api/runs/{run['id']}/events")
    assert [(one["kind"], one["by_user"]) for one in sent if "by_user" in one] == [
        ("message_taken", bo.user),
        ("command_checked", None),
        ("command_checked", ada.user),
        ("tool_returned", bo.user),
        # Its answer is what the command said, and no person gave it.
        ("tool_returned", None),
        ("message_not_taken", ada.user),
    ]


async def test_a_thread_closed_without_confirming_names_nobody_for_the_result(
    ada: Person, bo: Person, give_access: Any
) -> None:
    project = (await ada.post("/api/projects", {"name": "parking"}))["id"]
    await give_access(UUID(project), UUID(bo.user["id"]), Access.WRITE)
    ends = []
    for take in (False, True):
        path = f"/api/projects/{project}/threads"
        thread = await ada.post(path, {"title": "Count"})
        body = {"take_result": take}
        closed = await bo.post(f"/api/threads/{thread['id']}/close", body)
        assert closed["closed_by_user"] == bo.user
        ends.append(closed["result"]["confirmed_by_user"])
    # It is kept as well where the project does not bring a result in.
    assert ends == [None, bo.user]


@pytest.mark.parametrize("take", [True, False])
async def test_who_asks_again_does_not_become_who_confirmed(
    take: bool, ada: Person, bo: Person, parking: str
) -> None:
    thread = (await ada.post(f"{parking}/threads", {"title": "Count"}))["id"]
    await bo.post(f"/api/threads/{thread}/close", {"take_result": take})
    asked = await ada.post(f"/api/threads/{thread}/bring-in")
    # Where nobody confirmed the result, asking does.
    assert asked["result"]["confirmed_by_user"] == (bo.user if take else ada.user)
    (newest, *_) = (await bo.get(f"{parking}/changes"))["steps"]
    assert (newest["what"], newest["about"]) == ("result_asked_for", ["Count"])
    assert newest["by_user"] == ada.user
