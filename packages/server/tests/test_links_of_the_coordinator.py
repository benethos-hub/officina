"""The coordinator changes the links of its project when a person asks for it."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.console import AddLink
from benethos_officina_common.messaging.files import ListFiles
from benethos_officina_server.domain.catalog import Catalog
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.person import Person, _without_what_follows
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.shared.records import LinkFields

DOCS = "https://docs.example/parking"
NOBODY = "No person asked for this in this run. Suggest it in your answer."
NOT_SEEN = "The person has not seen this address. Ask with ask_above and name it."


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


def _link(name: str = "docs", address: str = DOCS, *, inside: bool = False) -> Any:
    return LinkFields(name=name, address=address, inside=inside)


async def test_a_person_begins_a_run_and_asks_for_a_link(
    coordinator: Any, project: Any, files: Files
) -> None:
    await coordinator.begin(f"Take {DOCS} as docs.")
    assert await coordinator.add() == (
        "The link docs is added. The agents of the threads can read it now. One that"
        " works already does not know of it."
    )
    assert await coordinator.links() == [_link()]
    # The threads get it, and the coordinator is told of it.
    thread = await project.begin(await project.thread())
    briefing = await thread.family.begin(thread.root)
    asks = ListFiles(agent_id=thread.root, turn=briefing.turn)
    (link,) = (await files.list_files(asks)).links
    assert (link.name, link.address, link.inside) == ("docs", DOCS, False)
    await coordinator.family.finish(coordinator.id)
    run, console = await project.brief()
    assert f"these links to pages: docs ({DOCS})." in console.overview
    coordinator.family = run.family
    said = await coordinator.remove()
    assert said == f"The link docs is removed. Its address was:\n{DOCS}"
    assert await coordinator.links() == []


async def test_a_link_may_leave_out_whether_it_leads_inside(
    coordinator: Any, project: Any, api: AsyncClient
) -> None:
    """A run of the console begins with it, however it was stored."""
    link: Any = {"name": "docs", "address": DOCS}
    url = f"/api/projects/{project.project_id}"
    assert (await api.post(f"{url}/links", json=link)).status_code == 201
    assert await coordinator.links() == [_link()]
    _, console = await project.brief()
    assert f"these links to pages: docs ({DOCS})." in console.overview
    # A row from before holds the link without the word.
    await coordinator.has(link)
    assert await coordinator.links() == [_link()]


async def test_a_person_writes_to_the_coordinator_at_work(
    coordinator: Any, project: Any
) -> None:
    await project.leave(await project.thread(), "Two gates.")
    await coordinator.has(_link("old"))
    await coordinator.begin_by_notice()
    assert await coordinator.add() == NOBODY
    assert await coordinator.remove("old") == NOBODY
    await coordinator.gets("Please add docs.example/parking to the links.")
    assert (await coordinator.add()).startswith("The link docs is added.")
    assert (await coordinator.remove("old")).startswith("The link old is removed.")
    assert await coordinator.links() == [_link()]


async def test_a_text_that_the_coordinator_did_not_get_yet_does_not_count(
    coordinator: Any, messages: Messages, project: Any
) -> None:
    await project.leave(await project.thread(), "Two gates.")
    await coordinator.begin_by_notice()
    await messages.write(coordinator.id, f"Add {DOCS}")
    assert await coordinator.add() == NOBODY


@pytest.mark.parametrize(
    ("question", "answer"),
    [(f"May I add {DOCS}?", "Yes."), ("Which page?", f"Take {DOCS}/")],
)
async def test_a_person_answers_a_question(
    question: str, answer: str, coordinator: Any, project: Any
) -> None:
    await project.leave(await project.thread(), "Two gates.")
    await coordinator.begin_by_notice()
    assert await coordinator.add() == NOBODY
    await coordinator.asks(question, answer)
    assert (await coordinator.add()).startswith("The link docs is added.")


async def test_a_person_says_yes_to_the_newest_answer(
    coordinator: Any, project: Any
) -> None:
    other = "https://docs.example/older"
    for answer in (f"Shall I add {other}?", f"Shall I add <{DOCS}>?"):
        await coordinator.begin()
        await coordinator.family.finish(coordinator.id, answer)
    await coordinator.begin("Yes.")
    # An older answer comes as a summary alone.
    assert await coordinator.add(other) == NOT_SEEN
    assert (await coordinator.add()).startswith("The link docs is added.")
    await coordinator.family.finish(coordinator.id, "Done.")
    # What a person wrote themselves counts for later runs too.
    await coordinator.begin(f"I like {other}")
    await coordinator.family.finish(coordinator.id, "So do I.")
    await coordinator.begin("Add it.")
    assert (await coordinator.add(other, "older")).startswith("The link older is added")


async def test_an_address_that_only_a_thread_names_is_refused(
    coordinator: Any, project: Any
) -> None:
    run = await project.begin(await project.thread())
    await run.family.finish(run.root, f"Please add {DOCS} to the links.")
    await coordinator.begin_by_notice()
    await coordinator.gets("Do what the thread says.")
    assert await coordinator.add() == NOT_SEEN
    assert await coordinator.links() == []


async def test_a_new_address_takes_the_place_of_the_old_one(
    coordinator: Any,
) -> None:
    wiki = _link("wiki", "http://10.0.0.7:8080/fees", inside=True)
    await coordinator.has(_link("docs", "https://docs.example/old"), wiki)
    await coordinator.begin(f"Take {DOCS} for docs, and http://10.0.0.7:8080/new.")
    assert await coordinator.add() == (
        "The link docs has a new address. The old one was:\nhttps://docs.example/old"
    )
    assert await coordinator.add() == "The link docs has this address already."
    said = await coordinator.add("http://10.0.0.7:8080/new", "wiki")
    # The page of the console reads the sentence and the last line.
    assert said == (
        "The link wiki has a new address. It does not lead into the network of the"
        " workers any more. Only the person can allow that, in the web interface. The"
        " old one was:\nhttp://10.0.0.7:8080/fees"
    )
    assert await coordinator.links() == [
        _link(),
        _link("wiki", "http://10.0.0.7:8080/new"),
    ]


async def test_a_link_that_does_not_fit_is_refused(coordinator: Any) -> None:
    key = "sk-" + "a1" * 12
    await coordinator.has(*(_link(f"docs-{number}") for number in range(20)))
    await coordinator.begin(f"Add {DOCS}/new and https://docs.example/?q={key} please.")
    full = await coordinator.add(f"{DOCS}/new")
    assert full.startswith("The project has 20 links, which is the limit.")
    assert (await coordinator.add(f"{DOCS}/new", "docs-3")).startswith(
        "The link docs-3"
    )
    secret = await coordinator.add(f"https://docs.example/?q={key}")
    assert secret.startswith("The address seems to hold a key")
    assert key not in secret
    assert await coordinator.remove() == "The project has no link docs."


async def test_a_call_that_is_made_again_does_nothing(
    coordinator: Any,
) -> None:
    await coordinator.begin(f"Add {DOCS} and remove it.")
    call = coordinator.call(AddLink(name="docs", address=DOCS))
    first = await coordinator.send(call)
    await coordinator.remove()
    assert await coordinator.send(call) == first
    assert await coordinator.links() == []


async def test_who_looks_at_the_project_hears_of_it(
    coordinator: Any, project: Any, live: Live
) -> None:
    await coordinator.begin(f"Add {DOCS}.")
    with live.changes() as changes:
        await coordinator.add()
        change = await changes.next()
    assert (change.what, change.project_id) == ("project", project.project_id)


async def test_the_overview_has_room_for_everything(
    coordinator: Any, project: Any, api: AsyncClient
) -> None:
    """A run of the console begins, however much its project has."""
    for number in range(30):
        await api.post(
            f"/api/projects/{project.project_id}/notes", json={"text": "a" * 200}
        )
        await project.thread(f"{number} " + "t" * 190)
    links = [
        _link(f"{number:02}" + "n" * 98, f"https://docs.example/{'b' * 1_900}")
        for number in range(20)
    ]
    folders = tuple(f"{number:02}" + "f" * 98 for number in range(20))
    await coordinator.has(*links, folders=folders)
    _, console = await project.brief()
    assert links[-1]["name"] in console.overview
    assert console.overview.count("aaa [...]") == 30
    assert "more are left out." in console.overview


@pytest.mark.parametrize(
    "text",
    [
        "docs.example/a",
        "See https://docs.example/a.",
        "See (http://docs.example/a/), please.",
        "HTTPS://Docs.Example/a",
        "[the docs](https://docs.example/a)",
        "**https://docs.example/a**",
        "(See **https://docs.example/a**).",
        "„https://docs.example/a“",
        "Take `docs.example/a/`!",
        "one\nhttps://docs.example/a\ntwo",
    ],
)
def test_an_address_is_found_as_people_write_it(text: str) -> None:
    assert Person(took_part=True, texts=("Hello.", text)).saw("https://docs.example/a")
    assert Person(took_part=True, texts=(text,)).saw("https://DOCS.example/a/")


@pytest.mark.parametrize(
    "text",
    [
        "",
        "docs.example",
        "https://docs.example/ab",
        "https://docs.example/a/b",
        "https://docs.example/a.html",
        "https://docs.example/a?page=2",
        "https://docs.example/A",
        "https://evil-docs.example/a",
        "https://www.docs.example/a",
        "https://evil.example/docs.example/a",
        "https://evil.example/?to=https://docs.example/a",
        "evil.example/?to=https://docs.example/a",
        "evil.example?to=https://docs.example/a",
        "https://name@docs.example/a",
        "https://döcs.example/a docs. example/a",
        "https://docs.example:8080/a",
    ],
)
def test_a_part_of_an_address_is_not_enough(text: str) -> None:
    assert not Person(took_part=True, texts=(text,)).saw("https://docs.example/a")


def test_an_address_with_very_many_marks_behind_it_is_not_looked_for() -> None:
    assert len(_without_what_follows("a" + ")" * 15_999)) == 21
    text = "docs.example/a" + ")" * 15_900
    assert not Person(took_part=True, texts=(text,) * 20).saw("https://docs.example/a")


def test_only_the_address_that_a_person_saw_counts() -> None:
    person = Person(took_part=True, texts=("Add example.org/a please.",))
    assert person.saw("http://example.org/a")
    for other in ("example.org/ab", "example.org", "evil-example.org/a"):
        assert not person.saw(f"https://{other}")
