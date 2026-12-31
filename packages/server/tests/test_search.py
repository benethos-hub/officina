"""The search finds projects by name and description, and threads by title."""

from __future__ import annotations

from typing import Any

from httpx import AsyncClient

from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.threads import Threads


async def _found(api: AsyncClient, text: str, **query: str | int) -> dict[str, Any]:
    answer = await api.get("/api/search", params={"text": text, **query})
    assert answer.status_code == 200
    return dict(answer.json())


async def test_hits_come_in_groups_with_what_a_link_needs(
    api: AsyncClient, projects: Projects, threads: Threads
) -> None:
    old = await projects.enter("cars-before", description="Kept")
    earlier = await threads.open(old.id, "Wash a car", None)
    await projects.archive(old.id)
    project = await projects.enter("parking", description="Fees of a CAR park")
    first = await threads.open(project.id, "Count cars", None)
    await threads.close(first.id)
    second = await threads.open(project.id, "Cars at night", None)
    await threads.open(project.id, "Write the README", None)

    found = await _found(api, " Car ")
    assert found["projects"] == {
        "hits": [
            {
                "id": str(project.id),
                "name": "parking",
                "description": "Fees of a CAR park",
                "archived": False,
            },
            {
                "id": str(old.id),
                "name": "cars-before",
                "description": "Kept",
                "archived": True,
            },
        ],
        "more": False,
    }
    hits = found["threads"]["hits"]
    assert [one["id"] for one in hits] == [
        str(one.id) for one in (second, first, earlier)
    ]
    assert hits[1] == {
        "id": str(first.id),
        "title": "Count cars",
        "state": "closed",
        "project_id": str(project.id),
        "project": "parking",
        "archived": False,
    }
    assert [one["archived"] for one in hits] == [False, False, True]


async def test_a_group_says_when_it_leaves_out_hits(
    api: AsyncClient, projects: Projects, threads: Threads
) -> None:
    project = await projects.enter("parking")
    for number in range(3):
        await threads.open(project.id, f"Count {number}", None)
    found = await _found(api, "count", most=2)
    assert [one["title"] for one in found["threads"]["hits"]] == ["Count 2", "Count 1"]
    assert found["threads"]["more"]
    assert found["projects"] == {"hits": [], "more": False}
    assert not (await _found(api, "count", most=3))["threads"]["more"]


async def test_what_the_search_does_not_find(
    api: AsyncClient, projects: Projects, threads: Threads
) -> None:
    project = await projects.enter("parking", instructions="Write in English.")
    thread = await threads.open(project.id, "Count cars", None)
    await threads.enter(thread.id, "Look at the gate.")
    nothing = {"hits": [], "more": False}
    # The console, the instructions, the task, no text and the signs of a pattern.
    for text in ("console", "English", "gate", "  ", "%", "_"):
        found = await _found(api, text)
        assert found == {"projects": nothing, "threads": nothing, "chats": nothing}
    assert (await api.get("/api/search")).status_code == 422
    for wrong in ({"text": "a", "most": "51"}, {"text": "a" * 201}):
        assert (await api.get("/api/search", params=wrong)).status_code == 422
