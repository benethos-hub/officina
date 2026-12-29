"""A person reads and changes the notes of a coordinator."""

from __future__ import annotations

from uuid import uuid4

import pytest
from httpx import AsyncClient

from agent_xt_server.domain.projects.projects import Projects
from agent_xt_server.domain.runs.live import Live


@pytest.fixture
async def url(projects: Projects) -> str:
    return f"/api/projects/{(await projects.enter('parking')).id}/notes"


async def test_a_person_writes_reads_and_removes_a_note(
    api: AsyncClient, url: str
) -> None:
    assert (await api.get(url)).json() == []
    written = await api.put(f"{url}/goals", json={"text": "Know the cars."})
    assert written.status_code == 200
    note = written.json()
    assert (note["name"], note["text"], note["written_by"]) == (
        "goals",
        "Know the cars.",
        "person",
    )
    again = (await api.put(f"{url}/goals", json={"text": "Know them all."})).json()
    assert (await api.get(url)).json() == [again]
    assert (await api.delete(f"{url}/goals")).status_code == 204
    assert (await api.get(url)).json() == []
    assert (await api.delete(f"{url}/goals")).status_code == 404


async def test_a_note_that_does_not_fit_is_refused(api: AsyncClient, url: str) -> None:
    for name, text in (
        ("My goals", "a"),
        ("goals", ""),
        ("goals", " "),
        ("goals", "a" * 8_001),
    ):
        answer = await api.put(f"{url}/{name}", json={"text": text})
        assert answer.status_code == 422
    for number in range(30):
        await api.put(f"{url}/note-{number}", json={"text": "a"})
    full = await api.put(f"{url}/one-more", json={"text": "a"})
    assert (full.status_code, full.json()) == (
        409,
        {"detail": "There are 30 notes, which is the limit."},
    )


async def test_an_unknown_project_and_another_site_are_refused(
    api: AsyncClient, url: str
) -> None:
    unknown = f"/api/projects/{uuid4()}/notes"
    assert (await api.get(unknown)).status_code == 404
    body = {"text": "a"}
    assert (await api.put(f"{unknown}/goals", json=body)).status_code == 404
    assert (await api.delete(f"{unknown}/goals")).status_code == 404
    other = {"Origin": "https://other.example"}
    refused = await api.put(f"{url}/goals", json=body, headers=other)
    assert refused.status_code == 403
    assert (await api.delete(f"{url}/goals", headers=other)).status_code == 403
    assert (await api.get(url)).json() == []


async def test_who_looks_at_the_lists_hears_of_a_note(
    api: AsyncClient, url: str, live: Live
) -> None:
    with live.changes() as changes:
        await api.put(f"{url}/goals", json={"text": "Know the cars."})
        change = await changes.next()
    assert change.what == "thread"
