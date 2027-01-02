"""Every id of a request leads to its project or its chat, and to who owns it.

It also leads to what the one who asks was given there. Whether that counts is said
elsewhere, so nothing here depends on the switch.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from dataclasses import replace
from typing import Any, cast, get_args
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.states import PointLevel
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.places import Places
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.shared.memory import NewPoint
from benethos_officina_server.shared.places import Place, Thing

Work = Callable[[UUID], Awaitable[Any]]
Mark = Callable[[UUID, UUID, UUID], Awaitable[int]]
GiveAccess = Callable[[UUID, UUID, Access], Awaitable[None]]


@pytest.fixture
def places(database: Database) -> Places:
    return Places(database)


@pytest.fixture
def mark(database: Database) -> Mark:
    """Store a point of an agent and return its number."""

    async def mark(project_id: UUID, thread_id: UUID, agent_id: UUID) -> int:
        point = NewPoint(
            level=PointLevel.AGENT,
            project_id=project_id,
            thread_id=thread_id,
            agent_id=agent_id,
            turn=1,
            kind=PointKind.FACT,
            text="A pump is loud.",
            found_by=agent_id,
        )
        async with database.transaction() as data:
            return await data.points.add(point)

    return mark


async def test_what_is_in_a_project_leads_to_it(
    places: Places,
    projects: Projects,
    threads: Threads,
    files: Files,
    work: Work,
    mark: Mark,
    give_access: GiveAccess,
    another_user_id: UUID,
    user_id: UUID,
) -> None:
    project = await projects.enter("parking", makes_repository=True)
    thread = await threads.open(project.id, "Fees", None)
    run_id = await threads.enter(thread.id, "Find the fees.")
    agent_id = (await work(run_id)).root
    file = await files.save(project.id, "fees.csv", b"1;2")
    ids: dict[Thing, UUID | int] = {
        "project": project.id,
        "thread": thread.id,
        "run": run_id,
        "agent": agent_id,
        "point": await mark(project.id, thread.id, agent_id),
        "file": file.id,
    }
    # Another project of the same owner, to which the other user has more.
    other = await projects.enter("fees")
    await give_access(other.id, another_user_id, Access.WRITE)
    place = Place(project_id=project.id, owner_id=user_id)
    for given in (None, Access.READ):
        if given is not None:
            await give_access(project.id, another_user_id, given)
        for thing, id_ in ids.items():
            assert await places.of(thing, id_, by=user_id) == place, thing
            assert await places.of(thing, id_, by=uuid4()) == place, thing
            found = await places.of(thing, id_, by=another_user_id)
            assert found == replace(place, access=given), thing
    # A thread is no chat, and a removed file is gone.
    assert await places.of("chat", thread.id, by=user_id) is None
    await files.remove(project.id, "fees.csv")
    assert await places.of("file", file.id, by=user_id) is None


async def test_what_is_in_a_chat_leads_to_the_one_who_began_it(
    places: Places,
    projects: Projects,
    chats: Chats,
    database: Database,
    work: Work,
    mark: Mark,
    give_access: GiveAccess,
    another_user_id: UUID,
    user_id: UUID,
) -> None:
    own = Place(owner_id=user_id)
    file = await WaitingFiles(database).take("plan.csv", b"1;2", by=user_id)

    async def leads_to(place: Place | None, **ids: UUID | int) -> None:
        """Hold what each id leads to, for the owner and for another user."""
        for thing, id_ in ids.items():
            for by in (user_id, another_user_id):
                assert await places.of(cast(Thing, thing), id_, by=by) == place, thing

    # While it waits it is of the one who sent it.
    await leads_to(own, file=file.id)
    chat = await chats.begin("Heat pumps", [file.id])
    async with database.transaction() as data:
        (run,) = await data.runs.of_thread(chat.id)
    family = await work(run.id)
    ids: dict[str, UUID | int] = {
        "run": run.id,
        "agent": family.root,
        "file": file.id,
    }
    await leads_to(own, chat=chat.id, **ids)
    # A chat is stored as a thread. It is none for a request.
    await leads_to(None, thread=chat.id)
    # No agent of a chat has a memory today. A point of one would still belong to the
    # chat, and not be for somebody who reads the project.
    project = await projects.enter("pumps")
    ids["point"] = await mark(project.id, chat.id, family.root)
    await give_access(project.id, another_user_id, Access.READ)
    await leads_to(own, **ids)

    await family.finish(family.root, "Loud.")
    await chats.move(chat.id, project.id)
    await leads_to(None, chat=chat.id)
    ids["thread"] = chat.id
    place = Place(project_id=project.id, owner_id=user_id)
    for thing, id_ in ids.items():
        name = cast(Thing, thing)
        assert await places.of(name, id_, by=user_id) == place, thing
        found = await places.of(name, id_, by=another_user_id)
        assert found == replace(place, access=Access.READ), thing


async def test_what_is_in_a_chat_says_what_its_owner_gave(
    places: Places,
    projects: Projects,
    chats: Chats,
    database: Database,
    work: Work,
    mark: Mark,
    another_user_id: UUID,
    user_id: UUID,
) -> None:
    waiting = WaitingFiles(database)
    file, waits = [await waiting.take("a.csv", b"1", by=user_id) for _ in "ab"]
    chat = await chats.begin("Heat pumps", [file.id])
    other = await chats.begin("Not for you")
    (run,) = await chats.runs(chat.id)
    agent_id = (await work(run.id)).root
    project = await projects.enter("pumps")
    ids: dict[Thing, UUID | int] = {
        "chat": chat.id,
        "run": run.id,
        "agent": agent_id,
        "file": file.id,
        "point": await mark(project.id, chat.id, agent_id),
    }
    own = Place(owner_id=user_id)

    async def says(access: Access | None) -> None:
        """Hold what each id says to the other user, and that nobody else hears it."""
        for thing, id_ in ids.items():
            found = await places.of(thing, id_, by=another_user_id)
            assert found == replace(own, access=access), thing
            for by in (user_id, uuid4()):
                assert await places.of(thing, id_, by=by) == own, thing
        # An access is to one chat, and a file that waits is in none.
        assert await places.of("chat", other.id, by=another_user_id) == own
        assert await places.of("file", waits.id, by=another_user_id) == own

    for access in Access:
        async with database.transaction() as data:
            await data.chat_members.give(chat.id, another_user_id, access)
        await says(access)
    # It counts while the owner is there and switched on.
    for active in (False, True):
        async with database.transaction() as data:
            await data.users.switch(user_id, active=active)
        await says(Access.WRITE if active else None)
    async with database.transaction() as data:
        await data.projects.give(project.id, another_user_id, "pumps")
        await data.users.remove(user_id)
    await says(None)


@pytest.mark.parametrize("thing", get_args(Thing))
async def test_an_id_that_nothing_has_leads_nowhere(
    places: Places, thing: Thing
) -> None:
    nothing = 10**12 if thing == "point" else uuid4()
    assert await places.of(thing, nothing, by=uuid4()) is None
