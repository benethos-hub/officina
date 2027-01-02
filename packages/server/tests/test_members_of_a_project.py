"""The owner of a project gives other users access to it, and ends it."""

from __future__ import annotations

import asyncio
import json
from dataclasses import dataclass
from datetime import datetime
from typing import Any
from uuid import UUID, uuid4

import pytest
from httpx import AsyncClient, Response
from websockets.asyncio.client import connect
from websockets.exceptions import ConnectionClosed

from benethos_officina_common.users import Access, Role
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.errors import (
    AccessRefusedError,
    UnknownProjectError,
)
from benethos_officina_server.domain.projects.members import ProjectMembers
from benethos_officina_server.domain.projects.owners import Owners
from benethos_officina_server.domain.rights import NotAllowedError
from benethos_officina_server.domain.runs.live import Live

pytestmark = pytest.mark.projects("private")
NO_SUCH_USER = "There is no such user, or the user is switched off."


@dataclass(frozen=True)
class Shared:
    """A project of the user of the test, and the requests about its accesses."""

    id: UUID
    api: AsyncClient
    owner_id: UUID

    async def give(
        self, to: UUID, access: str = "read", by: AsyncClient | None = None
    ) -> Response:
        path = f"/api/projects/{self.id}/members/{to}"
        return await (by or self.api).put(path, json={"access": access})

    async def end(self, user_id: UUID, by: AsyncClient | None = None) -> Response:
        return await (by or self.api).delete(
            f"/api/projects/{self.id}/members/{user_id}"
        )

    async def members(self, by: AsyncClient | None = None) -> Any:
        answer = await (by or self.api).get(f"/api/projects/{self.id}/members")
        assert answer.status_code == 200, answer.text
        return answer.json()["members"]

    async def steps(self) -> list[tuple[str, list[str], str | None]]:
        """Return the acts about an access, with the name of the user."""
        page = (await self.api.get(f"/api/projects/{self.id}/changes")).json()["steps"]
        return [
            (one["what"], one["about"], one["about_user"]["name"])
            for one in reversed(page)
            if one["about_user"] is not None
        ]


@pytest.fixture
async def shared(api: AsyncClient, signed_in: Any) -> Shared:
    made = await api.post("/api/projects", json={"name": "cars"})
    assert made.status_code == 201, made.text
    return Shared(UUID(made.json()["id"]), api, signed_in.user_id)


@pytest.fixture
def project_members(database: Database, live: Live) -> ProjectMembers:
    return ProjectMembers(database, live)


@pytest.fixture
def owners(database: Database, live: Live) -> Owners:
    return Owners(database, live)


async def test_the_owner_gives_access_and_ends_it(
    shared: Shared, somebody: Any, project_members: ProjectMembers
) -> None:
    cy, di = await somebody("Cy"), await somebody("Di")
    path = f"/api/projects/{shared.id}"
    assert await shared.members() == []
    of_di = (await shared.give(di.id)).json()
    given = await shared.give(cy.id)
    assert given.status_code == 200, given.text
    of_cy = given.json()
    assert of_cy == {
        "user": {"id": str(cy.id), "name": "Cy"},
        "access": "read",
        "shared_at": of_cy["shared_at"],
    }
    # In the order of the names, and everybody with access reads the list.
    for one in (shared.api, cy.api, di.api):
        assert await shared.members(one) == [of_cy, of_di]
    stored = await project_members.of(shared.id, by=shared.owner_id)
    times = [datetime.fromisoformat(one["shared_at"]) for one in (of_cy, of_di)]
    assert times == [one.shared_at for one in stored]
    assert (await cy.api.get(path)).json()["access"] == "read"
    ended = await shared.end(cy.id)
    assert (ended.status_code, ended.content) == (204, b"")
    assert await shared.members() == [of_di]
    # The project does not exist any more for the one without access.
    for act in (path, f"{path}/members"):
        gone = await cy.api.get(act)
        nothing = await cy.api.get(act.replace(str(shared.id), str(uuid4())))
        assert (gone.status_code, gone.text) == (404, nothing.text)
    assert await shared.steps() == [
        ("shared", ["read"], "Di"),
        ("shared", ["read"], "Cy"),
        ("share_ended", [], "Cy"),
    ]


async def test_another_access_takes_the_place_of_the_first(
    shared: Shared, somebody: Any
) -> None:
    cy = await somebody("Cy")
    first = (await shared.give(cy.id)).json()
    to_write = await shared.give(cy.id, "write")
    assert (to_write.status_code, to_write.json()) == (200, first | {"access": "write"})
    assert await shared.members() == [first | {"access": "write"}]
    page = await cy.api.get(f"/api/projects/{shared.id}")
    assert page.json()["access"] == "write"
    changed = await shared.give(cy.id)
    # It is the same access since then, so its time stays.
    assert (changed.status_code, changed.json()) == (200, first)
    assert (await shared.steps())[-2:] == [
        ("access_changed", ["write"], "Cy"),
        ("access_changed", ["read"], "Cy"),
    ]


async def test_what_changes_nothing_leaves_no_step_and_is_no_news(
    shared: Shared, somebody: Any, live: Live
) -> None:
    cy, di = await somebody("Cy"), await somebody("Di")
    given = (await shared.give(cy.id)).json()
    before = await shared.steps()
    with live.changes(by=shared.owner_id) as changes:
        again = await shared.give(cy.id)
        assert (again.status_code, again.json()) == (200, given)
        for user_id in (di.id, shared.owner_id, uuid4()):
            ended = await shared.end(user_id)
            assert (ended.status_code, ended.content) == (204, b"")
        with pytest.raises(TimeoutError):
            async with asyncio.timeout(0.2):
                await changes.next()
    assert await shared.steps() == before
    assert await shared.members() == [given]


async def test_every_change_is_told_to_those_who_see_the_project(
    shared: Shared, somebody: Any, live: Live
) -> None:
    cy, di = await somebody("Cy"), await somebody("Di")
    await shared.give(di.id)
    with (
        live.changes(by=shared.owner_id) as of_owner,
        live.changes(by=cy.id) as of_cy,
        live.changes(by=di.id) as of_di,
    ):
        everybody = (of_owner, of_cy, of_di)
        async with asyncio.timeout(5):
            # The one who gets access is among them from then on.
            await shared.give(cy.id)
            for one in everybody:
                assert (await one.next()).project_id == shared.id
            await shared.end(cy.id)
            for one in (of_owner, of_di):
                assert (await one.next()).project_id == shared.id


async def test_the_live_connections_of_a_user_end_with_the_access(
    shared: Shared, somebody: Any, address: str
) -> None:
    """The page cannot be told. It joins again after this code and loads anew."""
    cy, di = await somebody("Cy"), await somebody("Di")
    for one in (cy, di):
        await shared.give(one.id)

    def follow(person: Any) -> connect:
        headers = {"Cookie": person.headers["Cookie"]}
        return connect(f"{address}/api/live/changes", additional_headers=headers)

    async with asyncio.timeout(10), follow(cy) as of_cy, follow(di) as of_di:
        await shared.end(cy.id)
        with pytest.raises(ConnectionClosed) as end:
            await of_cy.recv()
        assert end.value.rcvd is not None and end.value.rcvd.code == 1000
        assert json.loads(await of_di.recv())["what"] == "project"
        await (await of_di.ping())


async def test_who_cannot_get_access_is_refused_with_the_reason(
    shared: Shared, somebody: Any
) -> None:
    cy = await somebody("Cy")
    await shared.give(cy.id)
    off = await shared.api.patch(f"/api/users/{cy.id}", json={"switched_off": True})
    assert off.status_code == 200, off.text
    for to, why in (
        (uuid4(), NO_SUCH_USER),
        (cy.id, NO_SUCH_USER),
        (shared.owner_id, "The project belongs to this user."),
    ):
        refused = await shared.give(to)
        assert (refused.status_code, refused.json()) == (409, {"detail": why})
    # The access of a user who is switched off stays, until the owner ends it.
    (left,) = await shared.members()
    assert left["user"]["name"] == "Cy"
    assert (await shared.end(cy.id)).status_code == 204
    assert await shared.members() == []


@pytest.mark.parametrize(
    "body",
    [
        {},
        {"access": "owner"},
        {"access": None},
        {"access": "read", "until": 1},
    ],
)
async def test_an_access_is_to_read_or_to_write(
    body: dict[str, Any], shared: Shared, somebody: Any
) -> None:
    cy = await somebody("Cy")
    path = f"/api/projects/{shared.id}/members/{cy.id}"
    assert (await shared.api.put(path, json=body)).status_code == 422
    assert await shared.members() == []


async def test_the_owner_alone_changes_who_has_access(
    shared: Shared, somebody: Any, give_access: Any, project_members: ProjectMembers
) -> None:
    cy, di = await somebody("Cy"), await somebody("Di")
    administrator = await somebody("Ed", Role.ADMINISTRATOR)
    await give_access(shared.id, cy.id, Access.WRITE)
    before = await shared.members()
    for other, error, status in (
        (cy, NotAllowedError, 403),
        (di, UnknownProjectError, 404),
        (administrator, UnknownProjectError, 404),
    ):
        answers = (
            await shared.give(di.id, by=other.api),
            await shared.end(cy.id, other.api),
        )
        assert [one.status_code for one in answers] == [status, status]
        # The domain asks once more, since the owner can be another one by then.
        with pytest.raises(error):
            await project_members.give(shared.id, di.id, Access.READ, by=other.id)
        with pytest.raises(error):
            await project_members.end(shared.id, cy.id, by=other.id)
    for stranger in (di, administrator):
        with pytest.raises(UnknownProjectError):
            await project_members.of(shared.id, by=stranger.id)
    with pytest.raises(UnknownProjectError):
        await project_members.of(uuid4(), by=shared.owner_id)
    assert await shared.members() == before


@pytest.mark.projects("open")
async def test_while_projects_are_open_the_real_owner_shares_one(
    shared: Shared, somebody: Any
) -> None:
    """Every user has the other rights of the owner then."""
    cy, di = await somebody("Cy"), await somebody("Di", Role.ADMINISTRATOR)
    given = (await shared.give(cy.id)).json()
    for other in (cy, di):
        assert await shared.members(other.api) == [given]
        for refused in (
            await shared.give(di.id, by=other.api),
            await shared.end(cy.id, other.api),
        ):
            assert (refused.status_code, refused.json()) == (
                403,
                {"detail": "Only the owner of a project shares it."},
            )
    assert await shared.members() == [given]
    assert (await shared.end(cy.id)).status_code == 204
    assert [what for what, *_ in await shared.steps()] == ["shared", "share_ended"]


async def test_a_project_in_the_archive_can_be_shared(
    shared: Shared, somebody: Any
) -> None:
    cy = await somebody("Cy")
    path = f"/api/projects/{shared.id}"
    assert (await shared.api.post(f"{path}/archive")).is_success
    assert (await shared.give(cy.id)).status_code == 200
    assert (await cy.api.get(path)).json()["archived_at"] is not None
    assert (await shared.end(cy.id)).status_code == 204


@pytest.mark.parametrize("gone", ["removed", "switched off"])
async def test_a_user_who_goes_at_that_moment_gets_no_access(
    gone: str,
    shared: Shared,
    somebody: Any,
    project_members: ProjectMembers,
    database: Database,
    until_waiting: Any,
) -> None:
    cy = await somebody("Cy")
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.users.lock_one(cy.id)
            giving = asyncio.create_task(
                project_members.give(shared.id, cy.id, Access.READ, by=shared.owner_id)
            )
            await until_waiting(1)
            if gone == "removed":
                await data.users.remove(cy.id)
            else:
                await data.users.switch(cy.id, active=False)
        with pytest.raises(AccessRefusedError, match="is switched off"):
            await giving
    assert await shared.members() == []
    assert await shared.steps() == []


async def test_a_project_that_is_handed_over_at_that_moment_is_not_shared(
    shared: Shared,
    somebody: Any,
    project_members: ProjectMembers,
    owners: Owners,
    database: Database,
    until_waiting: Any,
) -> None:
    """Whoever comes second finds another owner, and can only write in the project."""
    cy, di = await somebody("Cy"), await somebody("Di")
    await shared.give(di.id)
    async with asyncio.timeout(10):
        async with database.transaction() as data:
            await data.projects.lock(shared.id)
            handing = asyncio.create_task(
                owners.hand_over(shared.id, cy.id, by=shared.owner_id)
            )
            await until_waiting(1)
            acts = [
                asyncio.create_task(act)
                for act in (
                    project_members.give(
                        shared.id, cy.id, Access.READ, by=shared.owner_id
                    ),
                    project_members.end(shared.id, di.id, by=shared.owner_id),
                )
            ]
            await until_waiting(3)
        assert (await handing).owner_id == cy.id
        for act in acts:
            with pytest.raises(NotAllowedError):
                await act
    names = {one["user"]["name"] for one in await shared.members()}
    assert names == {"Di", "Pat"}
