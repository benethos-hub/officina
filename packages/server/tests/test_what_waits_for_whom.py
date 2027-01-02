"""What waits in a project waits for those who decide on it.

Who writes in a project answers a question, ends a pause, lets a line go on and takes a
result. A command and a point for the memory wait for the owner alone, and nothing waits
for a reader. The lists, the counts, the filters and the live news all say the same.
"""

from __future__ import annotations

from collections.abc import Awaitable, Callable
from contextlib import ExitStack
from dataclasses import dataclass
from types import SimpleNamespace
from typing import Any
from uuid import UUID

import pytest
from httpx import AsyncClient

from benethos_officina_common.users import Access, Role
from benethos_officina_server.domain.rights import Right
from benethos_officina_server.domain.runs.live import Change, Live
from benethos_officina_server.web.paths import PATHS
from given_news import told
from given_projects import Filling

pytestmark = pytest.mark.projects("private")

# The users of a project by what they have there.
People = dict[str, Any]
LetIn = Callable[..., Awaitable[People]]


@dataclass(frozen=True)
class Kind:
    """Something that waits: where it is listed and counted, and how it is decided."""

    path: str
    number: str
    act: str
    # The thread of ``Filling`` in which it waits. A point waits in none.
    thread: str | None = None


WAITS = {
    "question": Kind(
        "/api/waiting",
        "questions_waiting",
        "POST /api/agents/{agent_id}/answer",
        "asks",
    ),
    "command": Kind(
        "/api/waiting",
        "commands_waiting",
        "POST /api/agents/{agent_id}/verdict",
        "confirms",
    ),
    "pause": Kind(
        "/api/waiting/pauses",
        "pauses_waiting",
        "POST /api/agents/{agent_id}/go-on",
        "pays",
    ),
    "line": Kind(
        "/api/waiting/lines",
        "lines_waiting",
        "POST /api/threads/{thread_id}/go-on",
        "fails",
    ),
    "result": Kind(
        "/api/waiting/results",
        "results_waiting",
        "POST /api/threads/{thread_id}/close",
        "checked",
    ),
    "point": Kind(
        "/api/waiting/points",
        "points_waiting",
        "POST /api/points/{number}/decision",
    ),
}
FOR_THE_OWNER = {"command", "point"}
DECIDES_ON: dict[str, set[str]] = {
    "owner": set(WAITS),
    "writer": set(WAITS) - FOR_THE_OWNER,
    "reader": set(),
    "stranger": set(),
    "administrator": set(),
}
# Who sees the project at all.
READS = ("owner", "writer", "reader")


@pytest.fixture
async def let_in_to(
    api: AsyncClient, user_id: UUID, somebody: Any, give_access: Any
) -> LetIn:
    """Give others access to projects of the user of the test, and return them all."""
    people: People = {"owner": SimpleNamespace(id=user_id, api=api)}
    for who in ("writer", "reader", "stranger"):
        people[who] = await somebody(who)
    people["administrator"] = await somebody("administrator", Role.ADMINISTRATOR)

    async def let_in(*project_ids: UUID) -> People:
        for project_id in project_ids:
            await give_access(project_id, people["writer"].id, Access.WRITE)
            await give_access(project_id, people["reader"].id, Access.READ)
        return people

    return let_in


async def _read(person: Any, path: str, **params: str) -> Any:
    answer = await person.api.get(path, params=params)
    assert answer.status_code == 200, answer.text
    return answer.json()


def _kind_of(path: str, one: dict[str, Any]) -> str:
    if path == "/api/waiting":
        return "question" if one["command"] is None else "command"
    return next(kind for kind, waits in WAITS.items() if waits.path == path)


async def _listed(person: Any, **params: str) -> list[str]:
    """Return the kind of everything in the lists of what waits for somebody."""
    paths = {one.path for one in WAITS.values()}
    return sorted(
        [
            _kind_of(path, one)
            for path in paths
            for one in await _read(person, path, **params)
        ]
    )


def test_what_waits_for_somebody_is_what_the_path_lets_them_decide() -> None:
    for kind, waits in WAITS.items():
        wanted = Right.OWN if kind in FOR_THE_OWNER else Right.OPERATE
        assert PATHS[waits.act].right == wanted, kind


async def test_each_list_holds_what_its_reader_decides_on(
    filling: Filling, let_in_to: LetIn
) -> None:
    found = await filling("parking")
    for who, person in (await let_in_to(found.id)).items():
        assert await _listed(person) == sorted(DECIDES_ON[who]), who
        of_project = await _listed(person, project=str(found.id))
        assert of_project == sorted(DECIDES_ON[who]), who


async def test_a_command_waits_for_the_owner_whoever_opened_the_thread(
    filling: Filling, let_in_to: LetIn
) -> None:
    found = await filling.enter("parking")
    people = await let_in_to(found.id)
    filling.by = people["writer"].id
    await filling.command(found)
    assert await _listed(people["owner"]) == ["command"]
    assert await _listed(people["writer"]) == []


async def test_a_project_counts_what_its_reader_decides_on(
    filling: Filling, let_in_to: LetIn
) -> None:
    found = await filling("parking")
    people = await let_in_to(found.id)
    for who in READS:
        (row,) = (await _read(people[who], "/api/overview/projects"))["projects"]
        decides = DECIDES_ON[who]
        counted = {kind: row[waits.number] for kind, waits in WAITS.items()}
        assert counted == {kind: int(kind in decides) for kind in WAITS}, who
        # Each but the point waits in a thread of its own.
        assert row["threads_waiting"] == len(decides - {"point"}), who


async def test_a_project_needs_those_who_decide_on_what_waits_there(
    filling: Filling, let_in_to: LetIn
) -> None:
    projects = [await filling.enter(kind) for kind in WAITS]
    for found in projects:
        # An agent works in each of them, whatever waits beside it.
        await filling.begin(found, "works")
        await getattr(filling, found.name)(found)
    for who, person in (await let_in_to(*(one.id for one in projects))).items():
        decides, sees = sorted(DECIDES_ON[who]), len(WAITS) if who in READS else 0
        needing = await _read(person, "/api/overview/projects", state="needs_person")
        assert [one["name"] for one in needing["projects"]] == decides, who
        counts = needing["by_state"]
        assert (counts["every"], counts["needs_person"]) == (sees, len(decides)), who
        every = (await _read(person, "/api/overview/projects"))["projects"]
        standing = {one["name"]: one["standing"] for one in every}
        for kind in standing:
            wanted = "needs_person" if kind in decides else "working"
            assert standing[kind] == wanted, (who, kind)


async def test_the_filter_of_the_threads_leaves_what_waits_for_its_reader(
    filling: Filling, let_in_to: LetIn
) -> None:
    found = await filling("parking")
    people = await let_in_to(found.id)
    path = f"/api/projects/{found.id}/threads/page"
    for who in READS:
        page = await _read(people[who], path, state="waiting")
        wanted = {
            str(found.threads[thread])
            for kind in DECIDES_ON[who]
            if (thread := WAITS[kind].thread) is not None
        }
        assert {one["id"] for one in page["threads"]} == wanted, who
        assert page["by_state"]["waiting"] == len(wanted), who


async def test_a_thread_and_a_run_say_to_every_reader_what_waits_there(
    filling: Filling, let_in_to: LetIn
) -> None:
    found = await filling("parking")
    people = await let_in_to(found.id)
    path = f"/api/projects/{found.id}/threads/page"
    of_owner, of_writer, of_reader = [
        (await _read(people[who], path))["threads"] for who in READS
    ]
    assert of_owner == of_writer == of_reader
    for number in ("questions_waiting", "commands_waiting", "pauses_waiting"):
        assert sum(one[number] for one in of_reader) == 1
    asks = {"asks": "question", "confirms": "commands", "pays": "pause_reason"}
    for thread, names_it in asks.items():
        run = f"/api/runs/{found.families[thread].run_id}"
        for who in READS:
            (agent,) = await _read(people[who], f"{run}/agents")
            assert agent[names_it], (who, thread)


@pytest.mark.parametrize("kind", [one for one in WAITS if one != "point"])
async def test_the_live_news_tell_those_who_decide(
    kind: str, filling: Filling, let_in_to: LetIn, live: Live
) -> None:
    found = await filling.enter("parking")
    people = await let_in_to(found.id)
    with ExitStack() as connections:
        listening = {
            who: connections.enter_context(live.changes(by=person.id))
            for who, person in people.items()
        }
        for changes in listening.values():
            await changes.begin()
        await getattr(filling, kind)(found)
        # A result that was checked is told of with its thread.
        live.put(Change("thread", project_id=found.id))
        news = {who: await told(changes) for who, changes in listening.items()}
    hears = {who for who, changes in news.items() if Change("waiting") in changes}
    assert hears == {who for who, decides in DECIDES_ON.items() if kind in decides}


@pytest.mark.projects("open")
async def test_while_projects_are_open_everything_waits_for_everybody(
    filling: Filling, let_in_to: LetIn
) -> None:
    found = await filling("parking")
    path = f"/api/projects/{found.id}/threads/page"
    for who, person in (await let_in_to(found.id)).items():
        assert await _listed(person) == sorted(WAITS), who
        (row,) = (await _read(person, "/api/overview/projects"))["projects"]
        assert [row[one.number] for one in WAITS.values()] == [1] * len(WAITS), who
        assert (await _read(person, path))["by_state"]["waiting"] == 5, who
