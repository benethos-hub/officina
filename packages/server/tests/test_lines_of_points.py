"""The line of a point says what a later agent needs it for."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from benethos_officina_common.messaging.memory import (
    ChangePoint,
    ReadPoint,
    SearchMemory,
    TakeInPoint,
    WriteNote,
)
from benethos_officina_server.domain.catalog import Catalog

LINE = "Read before you change a fee."
SECRET = "sk-" + "a1B2c3D4" * 5


@pytest.fixture
def catalog(console_types: Catalog) -> Catalog:
    return console_types


def _take(point: int, **fields: Any) -> TakeInPoint:
    given = {"text": None, "reason": "", "replaces": None}
    return TakeInPoint(point=point, **given | fields)


def _change(point: int, **fields: Any) -> ChangePoint:
    given = {"text": None, "reason": None, "evidence": None}
    return ChangePoint(point=point, **given | fields)


async def _offered(project: Any, *texts: str) -> list[int]:
    """Let a thread offer points that have a line, and return their numbers."""
    run = await project.begin(await project.thread())
    for text in texts:
        await run.mark(text=text, line=LINE)
    await run.family.finish(run.root)
    return sorted(one.id for one in await project.entries())


async def test_a_line_goes_with_a_point_up_to_the_project(project: Any) -> None:
    same, other = await _offered(project, "Round up.", "Round down.")
    coordinator, _ = await project.coordinate()
    await coordinator.told(_take(same, text="Round."))
    await coordinator.told(_take(other, line="Read it."))
    lines = {one.text: one.line for one in await project.entries()}
    assert lines == {"Round.": LINE, "Round down.": "Read it."}
    whole = await coordinator.told(ReadPoint(point=same))
    assert f"Its line in the directory: {LINE}" in whole
    # A search finds an entry by the words of its line too.
    found = await coordinator.told(SearchMemory(words="change fee"))
    assert f"- {same}, " in found


async def test_an_agent_words_the_line_of_its_point_anew(project: Any) -> None:
    run = await project.begin(await project.thread())
    number = await run.mark(line=LINE)
    await run.told(_change(number, line="Read it."))
    assert "directory: Read it." in await run.told(ReadPoint(point=number))
    await run.told(_change(number, text="Another."))
    assert "directory: Read it." in await run.told(ReadPoint(point=number))


async def test_a_line_with_the_form_of_a_secret_is_refused(project: Any) -> None:
    (offer,) = await _offered(project, "Round up.")
    run = await project.begin(await project.thread("Gates"))
    number = await run.mark()
    coordinator, _ = await project.coordinate()
    for who, request in (
        (run, run.point(line=SECRET)),
        (run, _change(number, line=SECRET)),
        (coordinator, _take(offer, line=SECRET)),
    ):
        assert "secret" in await who.refused(request)


async def test_a_note_gets_no_line(project: Any) -> None:
    coordinator, _ = await project.coordinate()
    said = await coordinator.told(WriteNote(text="A goal."))
    refused = await coordinator.refused(_change(int(said.split()[1]), line="Read it."))
    assert "only its text can change" in refused


async def test_a_person_writes_and_changes_a_line(
    project: Any, api: AsyncClient
) -> None:
    path = f"/api/projects/{project.project_id}/points"
    body = {"kind": "fact", "text": "Round up."}
    entry = (await api.post(path, json=body | {"line": LINE})).json()
    assert entry["line"] == LINE
    one = f"/api/points/{entry['id']}"
    assert (await api.patch(one, json={"line": "Read it."})).json()[
        "line"
    ] == "Read it."
    back = await api.post(f"{one}/undo", json={})
    assert back.json()["line"] == LINE
    assert (await api.patch(one, json={"line": ""})).json()["line"] == ""
    for wrong in ("a" * 121, "Two\nlines."):
        assert (await api.patch(one, json={"line": wrong})).status_code == 422
    for method, where in (("POST", path), ("PATCH", one)):
        given = (body if method == "POST" else {}) | {"line": SECRET}
        assert (await api.request(method, where, json=given)).status_code == 409


async def test_a_person_gives_an_offer_another_line(
    project: Any, api: AsyncClient
) -> None:
    offer, other = await _offered(project, "Round up.", "Round down.")
    decide = f"/api/points/{offer}/decision"
    given = {"answer": "take", "line": "Read it."}
    assert (await api.post(decide, json=given)).json()["line"] == "Read it."
    # The words of a decision are checked for a secret as well.
    decide = f"/api/points/{other}/decision"
    refused = await api.post(decide, json=given | {"line": SECRET})
    assert refused.status_code == 409
    assert SECRET not in refused.text
    wrong = given | {"answer": "leave"}
    refused = await api.post(f"/api/points/{other}/decision", json=wrong)
    assert refused.status_code == 422
