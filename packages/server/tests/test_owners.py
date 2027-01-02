"""A project belongs to one user, who can give it to another one."""

from __future__ import annotations

import asyncio
import json
from collections.abc import AsyncIterator, Awaitable, Callable
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from httpx import AsyncClient, Response

from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.projects.owners import (
    NoNextOwnerError,
    Owners,
    hold_own,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.rights import (
    NotAllowedError,
    Ruling,
    UserGoneError,
    is_owner,
)
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.users.entrance import Entrance
from benethos_officina_server.web import who_may
from given_browsers import PASSWORD, another_browser, first_sign_in

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}
PROOF = {"password": PASSWORD}
REMOTE = "https://git.example.org/cars.git"
NOT_THE_OWNER = "Only the owner of a project hands it over."
NO_SUCH_USER = "There is no such user, or the user is switched off."


class Person:
    """A user with a browser."""

    def __init__(self, browser: AsyncClient, user: dict[str, str]) -> None:
        self.browser, self.user = browser, user
        self.id = UUID(user["id"])

    async def ask(self, act: str, body: Any = None) -> Response:
        method, path = act.split()
        return await self.browser.request(method, path, json=body)

    async def read(self, path: str) -> Any:
        answer = await self.ask(f"GET {path}")
        assert answer.is_success, answer.text
        return answer.json()

    async def enters(self, name: str, **fields: Any) -> str:
        """Enter a project and return its path."""
        made = await self.ask("POST /api/projects", {"name": name, **fields})
        assert made.is_success, made.text
        return f"/api/projects/{made.json()['id']}"

    async def gives(self, path: str, to: Person) -> Response:
        return await self.ask(f"PUT {path}/owner", {"user_id": str(to.id)})


Come = Callable[[str], Awaitable[Person]]


@pytest.fixture
async def come(api: AsyncClient, entrance: Entrance) -> AsyncIterator[Come]:
    """Let a user come by a name. The first one, Ada, makes the others."""
    browsers: list[AsyncClient] = []

    async def enter(name: str, password: str) -> Person:
        browser = another_browser(api)
        browsers.append(browser)
        browser.headers.update(OWN)
        await first_sign_in(browser, name, password)
        found = (await browser.get("/api/session")).json()["user"]
        return Person(browser, {"id": found["id"], "name": name})

    made = await entrance.users.create_administrator("Ada")
    ada = await enter("Ada", made.password)

    async def come(name: str) -> Person:
        if name == "Ada":
            return ada
        new = await ada.ask("POST /api/users", {"name": name, "proof": PROOF})
        return await enter(name, new.json()["password"])

    yield come
    for one in browsers:
        await one.aclose()


@pytest.fixture
async def ada(come: Come) -> Person:
    """An administrator."""
    return await come("Ada")


@pytest.fixture
async def bo(come: Come) -> Person:
    return await come("Bo")


@pytest.fixture
async def cy(come: Come) -> Person:
    return await come("Cy")


@pytest.fixture
def owners(database: Database, live: Live) -> Owners:
    return Owners(database, live)


async def test_a_project_goes_to_another_user_without_its_credential(
    bo: Person, cy: Person, live: Live
) -> None:
    path = await bo.enters("cars", remote=REMOTE)
    await bo.ask(f"PUT {path}/credential", {"secret": "made-up-one", "user": "git"})
    assert (await bo.read(path))["has_credential"] is True
    with live.changes(by=bo.id) as changes:
        given = await bo.gives(path, cy)
        assert given.status_code == 200, given.text
        async with asyncio.timeout(5):
            assert str((await changes.next()).project_id) in path
    project = given.json()
    assert project | {"access": "owner"} == await cy.read(path)
    assert project["owner"] == cy.user
    assert (project["has_credential"], project["credential_by_user"]) == (False, None)
    newest, *_ = (await bo.read(f"{path}/changes"))["steps"]
    assert (newest["what"], newest["about"]) == ("handed_over", [])
    assert (newest["by_user"], newest["about_user"]) == (bo.user, cy.user)
    # The other steps name one user alone.
    _, *older = (await bo.read(f"{path}/changes"))["steps"]
    assert {one["about_user"] for one in older} == {None}
    # It is the new owner who can hand it over now.
    assert (await bo.gives(path, bo)).status_code == 403
    assert (await cy.gives(path, bo)).json()["owner"] == bo.user


async def test_nobody_but_the_owner_hands_a_project_over(
    ada: Person,
    bo: Person,
    cy: Person,
    give_access: Any,
    monkeypatch: pytest.MonkeyPatch,
) -> None:
    """The owner can be another one after the server asked in front of the path."""
    path = await bo.enters("cars", remote=REMOTE)
    await bo.ask(f"PUT {path}/credential", {"secret": "made-up-one", "user": "git"})
    await give_access(UUID(path.rpartition("/")[2]), cy.id, Access.WRITE)
    before = await bo.read(path)
    monkeypatch.setattr(who_may, "has_right", lambda *_: Ruling.ALLOWED)
    # An administrator is no exception, and nobody takes a project.
    for person, to in ((cy, cy), (cy, ada), (ada, ada), (ada, bo)):
        refused = await person.gives(path, to)
        if person is cy:
            assert refused.status_code == 403
            assert refused.json() == {"detail": NOT_THE_OWNER}
        else:
            assert refused.status_code == 404
    assert await bo.read(path) == before


async def test_a_token_of_the_owner_hands_nothing_over(
    api: AsyncClient, bo: Person, cy: Person
) -> None:
    path = await bo.enters("cars")
    new = {"name": "a trial", "days": 1, "proof": PROOF}
    made = (await bo.ask("POST /api/me/tokens", new)).json()
    program = {"Authorization": f"Bearer {made['value']}"}
    body = {"user_id": str(cy.id)}
    for place in (f"{path}/owner", f"{path}/owner/", f"{path}//owner"):
        answer = await api.put(place, json=body, headers=program, follow_redirects=True)
        assert answer.status_code in {403, 404}, place
    assert (await bo.read(path))["owner"] == bo.user
    assert (await api.get(path, headers=program)).json()["owner"] == bo.user


async def test_a_project_goes_to_an_active_user_alone(
    ada: Person, bo: Person, cy: Person
) -> None:
    path = await bo.enters("cars", remote=REMOTE)
    await bo.ask(f"PUT {path}/credential", {"secret": "made-up-one", "user": "git"})
    before = await bo.read(path)
    await ada.ask(f"PATCH /api/users/{cy.id}", {"switched_off": True})
    for nobody in (cy.id, uuid4()):
        refused = await bo.ask(f"PUT {path}/owner", {"user_id": str(nobody)})
        assert (refused.status_code, refused.json()) == (409, {"detail": NO_SUCH_USER})
    assert await bo.read(path) == before
    # Whoever may not do it learns nothing of the other user.
    refused = await ada.ask(f"PUT {path}/owner", {"user_id": str(cy.id)})
    assert refused.status_code in {403, 404}
    assert refused.json() != {"detail": NO_SUCH_USER}


async def test_a_project_that_its_owner_gives_to_the_own_user_stays_as_it_is(
    bo: Person,
) -> None:
    path = await bo.enters("cars", remote=REMOTE)
    await bo.ask(f"PUT {path}/credential", {"secret": "made-up-one", "user": "git"})
    before = await bo.read(path), await bo.read(f"{path}/changes")
    assert (await bo.gives(path, bo)).json() == before[0]
    assert (await bo.read(path), await bo.read(f"{path}/changes")) == before


async def test_a_project_in_the_archive_goes_too(bo: Person, cy: Person) -> None:
    path = await bo.enters("cars")
    assert (await bo.ask(f"POST {path}/archive")).is_success
    given = (await bo.gives(path, cy)).json()
    assert (given["owner"], given["archived_at"] is None) == (cy.user, False)


async def test_two_users_give_their_projects_the_same_name(
    bo: Person, cy: Person
) -> None:
    for person in (bo, cy):
        await person.enters("cars")
        taken = await person.ask("POST /api/projects", {"name": "cars"})
        assert (taken.status_code, taken.json()) == (
            409,
            {"detail": "You have a project with this name."},
        )


@pytest.mark.parametrize(
    ("name", "there", "after"),
    [
        ("cars", ["fees"], "cars"),
        ("cars", ["cars"], "cars-2"),
        ("cars", ["cars", "cars-2"], "cars-3"),
        # A name has 60 characters at most, and no hyphen at its end.
        ("a" * 57 + "-bc", ["a" * 57 + "-bc"], "a" * 57 + "-2"),
    ],
)
async def test_a_number_goes_behind_a_name_that_the_next_owner_has(
    name: str, there: list[str], after: str, bo: Person, cy: Person
) -> None:
    for one in there:
        await cy.enters(one)
    path = await bo.enters(name)
    given = (await bo.gives(path, cy)).json()
    assert (given["name"], given["owner"]) == (after, cy.user)
    newest, *_ = (await cy.read(f"{path}/changes"))["steps"]
    # The step names what the project is called now.
    assert newest["about"] == [after] * (after != name)


async def test_a_project_in_the_archive_keeps_its_name(bo: Person, cy: Person) -> None:
    await cy.enters("cars")
    path = await bo.enters("cars")
    assert (await bo.ask(f"POST {path}/archive")).is_success
    assert (await bo.gives(path, cy)).json()["name"] == "cars"
    taken = await cy.ask(f"POST {path}/take-back")
    assert taken.status_code == 409
    back = await cy.ask(f"POST {path}/take-back", {"name": "old-cars"})
    assert back.json()["name"] == "old-cars"


async def test_two_projects_of_one_name_that_come_at_once_get_two_names(
    ada: Person, bo: Person, cy: Person, owners: Owners
) -> None:
    given = [UUID((await one.enters("cars")).rpartition("/")[2]) for one in (ada, bo)]
    async with asyncio.timeout(10):
        ends = await asyncio.gather(
            *(
                owners.hand_over(project, cy.id, by=one.id)
                for project, one in zip(given, (ada, bo), strict=True)
            )
        )
    assert sorted(one.name for one in ends) == ["cars", "cars-2"]


async def test_a_project_that_nobody_knows_is_not_handed_over(bo: Person) -> None:
    unknown = await bo.gives(f"/api/projects/{uuid4()}", bo)
    assert unknown.status_code == 404


async def test_of_two_who_are_given_a_project_at_once_one_gets_it(
    bo: Person, cy: Person, ada: Person, owners: Owners, database: Database
) -> None:
    project = UUID((await bo.enters("cars")).rpartition("/")[2])
    async with asyncio.timeout(10):
        ends = await asyncio.gather(
            *(owners.hand_over(project, one.id, by=bo.id) for one in (cy, ada)),
            return_exceptions=True,
        )
    assert sorted(type(one).__name__ for one in ends) == ["NotAllowedError", "Project"]
    async with database.transaction() as data:
        found = await data.projects.one(project)
    assert found in ends


async def test_a_user_who_goes_at_that_moment_gets_no_project(
    bo: Person, cy: Person, owners: Owners, database: Database
) -> None:
    project = UUID((await bo.enters("cars")).rpartition("/")[2])
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.users.lock_one(cy.id)
            giving = asyncio.create_task(owners.hand_over(project, cy.id, by=bo.id))
            done, _ = await asyncio.wait([giving], timeout=0.3)
            assert not done
            await data.users.switch(cy.id, active=False)
        with pytest.raises(NoNextOwnerError):
            await giving


@pytest.mark.parametrize("giver", ["an administrator", "the one who goes"])
async def test_a_project_is_given_while_one_of_the_two_users_goes(
    giver: str,
    ada: Person,
    bo: Person,
    cy: Person,
    owners: Owners,
    database: Database,
    until_waiting: Any,
) -> None:
    """Both acts hold Ada and Bo. In two orders they would wait for each other."""
    by, to = (ada, bo) if giver == "an administrator" else (bo, ada)
    path = await by.enters("cars")
    project = UUID(path.rpartition("/")[2])
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.users.hold(bo.id)
            removing = asyncio.create_task(ada.ask(*_remove(bo, cy)))
            # It holds every administrator from here on, and waits for Bo.
            await until_waiting(1)
            giving = asyncio.create_task(owners.hand_over(project, to.id, by=by.id))
            await until_waiting(2)
        ends = await asyncio.gather(removing, giving, return_exceptions=True)
    gone, given = ends
    assert isinstance(gone, Response), gone
    assert gone.status_code == 204
    assert type(given) is (NoNextOwnerError if by is ada else UserGoneError), given
    owner = ada if by is ada else cy
    assert (await owner.read(path))["owner"] == owner.user


async def test_the_archive_of_a_project_tells_who_gave_it_to_whom(
    bo: Person, cy: Person
) -> None:
    path = await bo.enters("cars")
    await bo.gives(path, cy)
    answer = await bo.browser.get(f"{path}/download")
    with ZipFile(BytesIO(answer.content)) as archive:
        changes = archive.read("changes.md").decode()
        settings = json.loads(archive.read("project.json"))
    assert changes.endswith("Bo: handed over to Cy\n")
    assert settings["owner"] == cy.user


async def _accesses_to(database: Database, path: str) -> dict[str, Access]:
    """Return who has an access to a project, by the name."""
    async with database.transaction() as data:
        found = await data.project_members.of(UUID(path.rpartition("/")[2]))
    return {one.name: one.access for one in found}


async def test_who_had_a_project_can_write_in_it_after_handing_it_over(
    ada: Person, bo: Person, cy: Person, database: Database, give_access: Any
) -> None:
    path = await bo.enters("cars")
    project = UUID(path.rpartition("/")[2])
    await give_access(project, ada.id, Access.WRITE)
    await give_access(project, cy.id, Access.WRITE)
    assert (await bo.gives(path, cy)).is_success
    # An owner needs no access. The others keep theirs.
    assert await _accesses_to(database, path) == {
        "Ada": Access.WRITE,
        "Bo": Access.WRITE,
    }
    assert (await cy.gives(path, bo)).is_success
    assert await _accesses_to(database, path) == {
        "Ada": Access.WRITE,
        "Cy": Access.WRITE,
    }
    # Who hands a project to the own user gets no access to it beside that.
    assert (await bo.gives(path, bo)).is_success
    assert "Bo" not in await _accesses_to(database, path)


async def test_the_projects_of_a_removed_user_keep_the_accesses_of_others(
    ada: Person, bo: Person, cy: Person, database: Database, give_access: Any
) -> None:
    path = await bo.enters("cars")
    for one in (ada, cy):
        await give_access(UUID(path.rpartition("/")[2]), one.id, Access.READ)
    assert (await ada.ask(*_remove(bo, cy))).status_code == 204
    assert await _accesses_to(database, path) == {"Ada": Access.READ}


async def test_somebody_who_goes_at_that_moment_hands_nothing_over(
    bo: Person, cy: Person, owners: Owners, database: Database
) -> None:
    path = await bo.enters("cars")
    project = UUID(path.rpartition("/")[2])
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.users.lock_one(bo.id)
            giving = asyncio.create_task(owners.hand_over(project, cy.id, by=bo.id))
            done, _ = await asyncio.wait([giving], timeout=0.3)
            assert not done
            await data.users.switch(bo.id, active=False)
        with pytest.raises(UserGoneError):
            await giving
    assert await _accesses_to(database, path) == {}


async def test_the_right_is_looked_at_in_the_domain_too(
    bo: Person, cy: Person, owners: Owners, give_access: Any
) -> None:
    project = UUID((await bo.enters("cars")).rpartition("/")[2])
    await give_access(project, cy.id, Access.WRITE)
    with pytest.raises(NotAllowedError):
        await owners.hand_over(project, cy.id, by=cy.id)


async def test_a_project_is_held_for_its_owner_alone(
    ada: Person, bo: Person, cy: Person, database: Database, give_access: Any
) -> None:
    project = UUID((await bo.enters("cars")).rpartition("/")[2])

    async def held(by: UUID, project_id: UUID = project) -> object:
        """Return the owner of the project that is held, or why none is."""
        try:
            async with database.transaction() as data:
                return (await hold_own(data, project_id, by)).owner_id
        except (NotAllowedError, UnknownProjectError) as error:
            return type(error)

    assert await held(bo.id) == bo.id
    assert await held(bo.id, uuid4()) is UnknownProjectError
    # Ada is an administrator, who has no more than others.
    others = (cy.id, ada.id)
    assert [await held(one) for one in others] == [UnknownProjectError] * 2
    for access in Access:
        for one in others:
            await give_access(project, one, access)
        assert [await held(one) for one in others] == [NotAllowedError] * 2, access


def _remove(one: Person, next_owner: Person | UUID | None = None) -> tuple[str, Any]:
    body: dict[str, Any] = {"proof": PROOF}
    if next_owner is not None:
        to = next_owner.id if isinstance(next_owner, Person) else next_owner
        body["next_owner"] = str(to)
    return f"DELETE /api/users/{one.id}", body


async def _count_of(ada: Person, one: Person) -> int:
    users = (await ada.read("/api/users"))["users"]
    return next(int(row["projects"]) for row in users if row["id"] == one.user["id"])


async def test_the_projects_of_a_removed_user_go_to_one_other(
    ada: Person, bo: Person, cy: Person, live: Live
) -> None:
    cars = await bo.enters("cars", remote=REMOTE)
    await bo.ask(f"PUT {cars}/credential", {"secret": "made-up-one", "user": "git"})
    fees = await bo.enters("fees")
    assert (await bo.ask(f"POST {fees}/archive")).is_success
    # Somebody else owns this one.
    other = await ada.enters("yard")
    # The next owner has one of that name.
    await cy.enters("cars")
    assert await _count_of(ada, bo) == 2
    with live.changes(by=cy.id) as changes:
        gone = await ada.ask(*_remove(bo, cy))
        assert gone.status_code == 204, gone.text
        async with asyncio.timeout(5):
            told = {str((await changes.next()).project_id) for _ in range(2)}
    assert told == {one.rpartition("/")[2] for one in (cars, fees)}
    for path in (cars, fees):
        project = await cy.read(path)
        assert (project["owner"], project["has_credential"]) == (cy.user, False)
        newest, *_ = (await cy.read(f"{path}/changes"))["steps"]
        assert (newest["what"], newest["by_user"]) == ("handed_over", ada.user)
        assert newest["about_user"] == cy.user
    assert (await cy.read(cars))["name"] == "cars-2"
    assert (await cy.read(fees))["archived_at"] is not None
    assert (await ada.read(other))["owner"] == ada.user
    assert await _count_of(ada, cy) == 3
    # The new owner can hand them over.
    assert (await cy.gives(cars, ada)).is_success


@pytest.mark.parametrize("archived", [False, True])
async def test_a_user_with_projects_stays_while_nobody_gets_them(
    archived: bool, ada: Person, bo: Person, cy: Person
) -> None:
    path = await bo.enters("a-name-of-its-own")
    if archived:
        assert (await bo.ask(f"POST {path}/archive")).is_success
    chat = (await bo.ask("POST /api/chats", {"text": "Hello"})).json()["id"]
    await ada.ask(f"PATCH /api/users/{cy.id}", {"switched_off": True})
    nobody = "The one you named is not there or is switched off."
    for to, why in (
        (None, "Name who gets what they own."),
        (cy, nobody),
        (bo, nobody),
        (uuid4(), nobody),
    ):
        refused = await ada.ask(*_remove(bo, to))
        assert refused.status_code == 409
        # An administrator learns how many there are, and no name.
        assert refused.json() == {"detail": f"This user owns one project. {why}"}
    assert (await bo.read(path))["owner"] == bo.user
    # What works in the chats of the user goes on too.
    (run,) = (await bo.read(f"/api/chats/{chat}"))["runs"]
    assert run["state"] == "opened"
    await bo.enters("another")
    refused = await ada.ask(*_remove(bo))
    assert "This user owns 2 projects." in refused.text


async def test_a_user_without_projects_needs_nobody_to_get_them(
    ada: Person, bo: Person, cy: Person
) -> None:
    path = await bo.enters("cars")
    await bo.gives(path, cy)
    assert (await ada.ask(*_remove(bo))).status_code == 204
    assert (await cy.read(path))["owner"] == cy.user
    # Whoever removes a user can be the one who gets the projects.
    assert (await ada.ask(*_remove(cy, ada))).status_code == 204
    assert (await ada.read(path))["owner"] == ada.user


async def test_a_project_that_comes_while_its_user_is_removed_is_not_lost(
    ada: Person, bo: Person, cy: Person, database: Database, until_waiting: Any
) -> None:
    """Somebody gives the user a project at the moment of the removal."""
    path = await cy.enters("cars")
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            # Both wait for this user, and it is the removal that comes first.
            await data.users.lock_one(bo.id)
            removing = asyncio.create_task(ada.ask(*_remove(bo)))
            await until_waiting(1)
            giving = asyncio.create_task(cy.gives(path, bo))
            await until_waiting(2)
        ends = (await removing).status_code, (await giving).status_code
    owner = (await cy.read(path))["owner"]
    # Either one can come first. The project has an owner in both cases.
    assert (ends, owner) in (((204, 409), cy.user), ((409, 200), bo.user))


def test_the_owner_alone_owns_it() -> None:
    owner = uuid4()
    assert is_owner(owner, owner)
    assert not is_owner(uuid4(), owner)
