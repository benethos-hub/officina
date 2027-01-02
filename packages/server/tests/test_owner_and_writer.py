"""The coordinator changes its project for the owner, and for nobody else who writes."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

import pytest

from benethos_officina_common.messaging.console import (
    AddTask,
    ChangeInstructions,
    OpenThread,
    RemoveAttachment,
    RemoveResult,
)
from benethos_officina_common.messaging.files import FileSaved, SavePart
from benethos_officina_common.messaging.tree import NotAllowed
from benethos_officina_common.states import ThreadKind
from benethos_officina_common.users import Access
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.owners import Owners
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.shared.files import NewFile
from benethos_officina_server.shared.projects import LinkFields
from given_messages import given

DOCS = "https://docs.example/parking"
NOT_THE_OWNER = (
    "Only the owner of the project can have this changed, and the owner took no part in"
    " this run. Say so in your answer."
)
NOT_SEEN = (
    "The owner of the project has not seen this address in this run. Ask with ask_above"
    " and name it."
)
NOT_READ = (
    "The owner of the project has not seen these words in this run. Ask with ask_above"
    " and give them word for word."
)
NOBODY = "No person asked for this in this run. Suggest it in your answer."


def _not_named(what: str) -> str:
    return (
        f"The owner of the project has not named this {what} in this run. Ask with"
        f" ask_above and name it. One question can name several {what}s."
    )


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


@pytest.fixture
async def writer(project: Any, another_user_id: UUID, give_access: Any) -> UUID:
    """A user who lets the agents of the project work and does not own it."""
    await give_access(project.project_id, another_user_id, Access.WRITE)
    return another_user_id


@pytest.fixture
def owners(database: Database, live: Live) -> Owners:
    return Owners(database, live)


class Changes:
    """What the coordinator changes in its project when somebody asks for it."""

    def __init__(self, coordinator: Any, agent_files: AgentFiles) -> None:
        self._coordinator = coordinator
        self._files = agent_files

    async def save(self, name: str = "hours.md") -> Any:
        """Save a file as an attachment."""
        part = given(
            SavePart,
            agent_id=self._coordinator.id,
            turn=self._coordinator.family.turn_of(self._coordinator.id),
            file_id=uuid4(),
            name=name,
            size=1,
            number=1,
            content=b"a",
            as_attachment=True,
        )
        return await self._files.save_part(part)

    async def drop(self, name: str = "hours.md") -> str:
        """Remove an attachment."""
        return await self._ask(RemoveAttachment(name=name))

    async def drop_result(self, name: str) -> str:
        """Remove a result."""
        return await self._ask(RemoveResult(name=name))

    async def instruct(self, new: str) -> str:
        """Add to the instructions."""
        return await self._ask(ChangeInstructions(new=new, passage=None))

    async def _ask(self, request: Any) -> str:
        return str(await self._coordinator.send(self._coordinator.call(request)))


@pytest.fixture
def changes(coordinator: Any, agent_files: AgentFiles) -> Changes:
    return Changes(coordinator, agent_files)


async def _everything(coordinator: Any, changes: Changes) -> list[str]:
    """Try every change. Return what the coordinator is told of each."""
    saved = await changes.save()
    return [
        await coordinator.add(),
        await coordinator.remove("old"),
        await changes.instruct("Use short sentences."),
        await changes.drop("fees.md"),
        saved.reason if isinstance(saved, NotAllowed) else "saved",
    ]


ALL_OF_IT = (
    f"Add {DOCS} as docs, remove the link old and fees.md, save hours.md. Use short"
    " sentences."
)


@pytest.fixture
async def filled(coordinator: Any, changes: Changes) -> None:
    """Something that can be removed: a link and an attachment."""
    await coordinator.has(LinkFields(name="old", address=f"{DOCS}/old", inside=False))
    await coordinator.begin("Save fees.md.")
    assert await changes.save("fees.md") == FileSaved(version=1)
    await coordinator.family.finish(coordinator.id, "Saved.")


@pytest.mark.usefixtures("filled")
@pytest.mark.parametrize("way", ["begins", "writes", "answers"])
async def test_a_writer_changes_nothing_through_the_coordinator(
    way: str, coordinator: Any, changes: Changes, project: Any, writer: UUID
) -> None:
    if way == "begins":
        await coordinator.begin(ALL_OF_IT, by=writer)
    else:
        await project.leave(await project.thread_of_coordinator(), "Two gates.")
        await coordinator.begin_by_notice()
        assert await _everything(coordinator, changes) == [NOBODY] * 5
        if way == "writes":
            await coordinator.gets(ALL_OF_IT, by=writer)
        else:
            await coordinator.asks(ALL_OF_IT, "Yes.", by=writer)
    assert await _everything(coordinator, changes) == [NOT_THE_OWNER] * 5
    assert [one["name"] for one in await coordinator.links()] == ["old"]


@pytest.mark.usefixtures("filled")
@pytest.mark.parametrize("first", ["owner", "writer"])
async def test_what_a_writer_names_is_not_named_by_the_owner(
    first: str, coordinator: Any, changes: Changes, writer: UUID
) -> None:
    """Both take part in one run. The owner says yes to something else."""
    if first == "writer":
        await coordinator.begin(ALL_OF_IT, by=writer)
        await coordinator.gets("Yes, go on.")
    else:
        await coordinator.begin("Yes, go on.")
        await coordinator.gets(ALL_OF_IT, by=writer)
    assert await _everything(coordinator, changes) == [
        NOT_SEEN,
        _not_named("link"),
        NOT_READ,
        # The owner named this file in a run before, and not in this one.
        _not_named("file"),
        _not_named("file"),
    ]
    # What the writer answers does not count either. What the owner answers does, and so
    # does what the owner writes.
    if first == "writer":
        await coordinator.asks(ALL_OF_IT, "Yes.")
    else:
        await coordinator.asks(ALL_OF_IT, "Yes.", by=writer)
        assert await coordinator.add() == NOT_SEEN
        await coordinator.gets(ALL_OF_IT)
    assert (await coordinator.add()).startswith("The link docs is added.")
    assert (await coordinator.remove("old")).startswith("The link old is removed.")
    assert (await changes.instruct("Use short sentences.")).startswith("The instr")
    assert (await changes.drop("fees.md")).startswith("The attachment fees.md is rem")
    assert await changes.save() == FileSaved(version=1)


@pytest.fixture
async def report(project: Any) -> None:
    """A result that an agent of a thread saved."""
    run = await project.begin(await project.thread())
    async with project.database.transaction() as data:
        new = NewFile(
            uuid4(), project.project_id, "report.md", 1, run.family.run_id, None
        )
        await data.files.begin(new)
        await data.files.add_part(new.id, 1, b"a")
        await data.files.finish(new.id)


@pytest.mark.usefixtures("filled", "report")
@pytest.mark.parametrize("with_writer", [True, False])
async def test_what_the_owner_named_before_counts_with_the_owner_alone_in_the_run(
    with_writer: bool, coordinator: Any, changes: Changes, writer: UUID
) -> None:
    named = f"Write report.md and fees.md. Read the link old, and {DOCS} for it."
    await coordinator.begin(named)
    await coordinator.family.finish(coordinator.id, "Done.")
    await coordinator.begin("Note down when we are open.")
    if with_writer:
        asked = (
            "Remove report.md and the link old. Save fees.md anew, and add the docs."
        )
        await coordinator.gets(asked, by=writer)
    told = [await changes.drop_result("report.md"), await coordinator.remove("old")]
    saved = await changes.save("fees.md")
    added = await coordinator.add()
    if with_writer:
        assert told == [_not_named("file"), _not_named("link")]
        assert saved == NotAllowed(reason=_not_named("file"))
        assert added == NOT_SEEN
        assert [one["name"] for one in await coordinator.links()] == ["old"]
    else:
        assert told[0].startswith("The result report.md is removed.")
        assert told[1].startswith("The link old is removed.")
        assert saved == FileSaved(version=2)
        assert added.startswith("The link docs is added.")


async def test_an_address_takes_no_place_of_one_that_the_owner_did_not_name(
    coordinator: Any, writer: UUID
) -> None:
    await coordinator.has(LinkFields(name="docs", address=f"{DOCS}/old", inside=False))
    await coordinator.begin(f"I like {DOCS}.")
    await coordinator.gets("Take it for the link docs.", by=writer)
    assert await coordinator.add() == _not_named("link")
    await coordinator.gets("Yes, for docs.")
    assert (await coordinator.add()).startswith("The link docs has a new address.")


async def test_with_the_owner_alone_in_the_run_a_name_is_not_needed(
    coordinator: Any, changes: Changes, writer: UUID
) -> None:
    await coordinator.has(LinkFields(name="old", address=f"{DOCS}/old", inside=False))
    await coordinator.begin("Hello.", by=writer)
    await coordinator.family.finish(coordinator.id, "Hello.")
    await coordinator.begin("The wiki is gone. Note down when we are open.")
    assert (await coordinator.remove("old")).startswith("The link old is removed.")
    assert await changes.save() == FileSaved(version=1)


async def test_what_a_writer_wrote_before_was_not_named_by_the_owner(
    coordinator: Any, writer: UUID
) -> None:
    await coordinator.begin(f"I like {DOCS}.", by=writer)
    await coordinator.family.finish(coordinator.id, "So do I.")
    await coordinator.begin("Look around.")
    await coordinator.family.finish(coordinator.id, "Done.")
    await coordinator.begin("Add the link.")
    # Nobody else took part in this run, so it is clear who the person is.
    assert (await coordinator.add()).startswith("The person has not seen this address.")


@pytest.mark.parametrize("way", ["begins", "writes", "answers"])
async def test_a_yes_of_the_owner_is_none_to_an_answer_for_a_writer(
    way: str, coordinator: Any, changes: Changes, writer: UUID
) -> None:
    await coordinator.begin("Look around.", by=writer if way == "begins" else None)
    if way == "writes":
        await coordinator.gets("And the docs?", by=writer)
    if way == "answers":
        await coordinator.asks("Which docs?", "Those.", by=writer)
    suggested = f"Shall I add {DOCS}?\n\nUse short sentences."
    await coordinator.family.finish(coordinator.id, suggested)
    await coordinator.begin("Yes.")
    assert "has not seen" in await coordinator.add()
    assert "has not seen" in await changes.instruct("Use short sentences.")
    # The owner gets the same once more, and now it is an answer for the owner alone.
    await coordinator.family.finish(coordinator.id, suggested)
    await coordinator.begin("Yes.")
    assert (await coordinator.add()).startswith("The link docs is added.")
    assert (await changes.instruct("Use short sentences.")).startswith("The instr")


async def _let_coordinator_open(coordinator: Any, by: UUID | None) -> None:
    """Let the coordinator open a thread in a run of a user."""
    await coordinator.begin("Look at the fees.", by=by)
    opened = await coordinator.send(
        coordinator.call(OpenThread(title="Fees", task="Look at the fees."))
    )
    assert opened.startswith("The thread is open.")
    await coordinator.family.finish(coordinator.id, "I opened a thread.")


async def _end_last_run(project: Any) -> None:
    """Let the newest run of the thread of the coordinator end, which gives a notice."""
    async with project.database.transaction() as data:
        every = await data.threads.of_project(project.project_id)
        (thread,) = (one for one in every if one.kind == ThreadKind.WORK)
        *_, run = await data.runs.of_thread(thread.id)
    family = await project.work(run.id)
    await family.finish(family.root, "The docs are good.")


async def _suggest_after_notice(coordinator: Any) -> None:
    await coordinator.begin_by_notice()
    await coordinator.family.finish(coordinator.id, f"Shall I add {DOCS}?")
    await coordinator.begin("Yes.")


@pytest.mark.parametrize("who", ["owner", "writer"])
async def test_an_answer_to_notices_is_for_everybody_who_led_to_it(
    who: str, coordinator: Any, project: Any, writer: UUID
) -> None:
    """Nothing says for whom the coordinator entered the run of the thread."""
    await _let_coordinator_open(coordinator, writer if who == "writer" else None)
    await _end_last_run(project)
    await _suggest_after_notice(coordinator)
    told = await coordinator.add()
    if who == "owner":
        assert told.startswith("The link docs is added.")
    else:
        assert told.startswith("The person has not seen this address.")


@pytest.mark.parametrize("newest", ["of the writer", "of the coordinator"])
async def test_an_answer_to_a_notice_of_a_writer_is_not_for_the_owner_alone(
    newest: str, coordinator: Any, project: Any, threads: Threads, writer: UUID
) -> None:
    """The writer works in the thread and never wrote in the console."""
    thread = await project.thread_of_coordinator()
    run_id = await threads.enter(thread, "a", by=writer)
    family = await project.work(run_id)
    if newest == "of the coordinator":
        # The notice is about the last run, which goes on from the one of the writer.
        await coordinator.begin("Go on with the fees.")
        async with project.database.transaction() as data:
            found = await data.threads.one(thread)
        task = AddTask(thread=found.short, task="Go on.")
        said = await coordinator.send(coordinator.call(task))
        assert said.startswith("The task is entered.")
        await coordinator.family.finish(coordinator.id, "It goes on.")
    await family.finish(family.root, f"Add {DOCS}.")
    if newest == "of the coordinator":
        await _end_last_run(project)
    await _suggest_after_notice(coordinator)
    told = await coordinator.add()
    assert told.startswith("The person has not seen this address.")


async def test_after_handing_over_the_next_owner_counts(
    coordinator: Any, project: Any, owners: Owners, writer: UUID, user_id: UUID
) -> None:
    await coordinator.begin(f"Add {DOCS}.")
    await owners.hand_over(project.project_id, writer, by=user_id)
    assert await coordinator.add() == NOT_THE_OWNER
    await coordinator.gets("Yes, do that.", by=writer)
    assert await coordinator.add() == NOT_SEEN
    await coordinator.gets(f"Add {DOCS}.", by=writer)
    assert (await coordinator.add()).startswith("The link docs is added.")
