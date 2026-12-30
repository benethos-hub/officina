"""An undo brings a pin back as long as the pinned entries fit."""

from __future__ import annotations

from typing import Any

import pytest
from httpx import AsyncClient

from .test_entries import Person


@pytest.fixture
def person(api: AsyncClient, project: Any) -> Person:
    return Person(api, project.project_id)


async def _allow(api: AsyncClient, project: Any, size: int) -> None:
    address = f"/api/projects/{project.project_id}"
    answer = await api.patch(address, json={"pinned_size": size})
    assert answer.status_code == 200, answer.text


async def test_the_pin_comes_back_that_the_successor_gives_up(
    person: Person, api: AsyncClient, project: Any
) -> None:
    old = await person.write("Two gates.", pinned=True)
    # Both of them fit alone, and not together.
    await _allow(api, project, old["characters"] + 20)
    new = await person.write("Three gates.", replaces=[old["id"]])
    assert new["pinned"]
    await person.do(new["id"], "undo")
    before = await person.read(old["id"])
    assert (before["state"], before["pinned"]) == ("in_use", True)
    memory = await person.memory()
    assert memory["pinned_characters"] == old["characters"]


async def test_a_pinned_entry_that_grows_too_long_again_loses_its_pin(
    person: Person, api: AsyncClient, project: Any
) -> None:
    text = "Two gates. " * 20
    long = await person.write(text.strip(), pinned=True)
    await _allow(api, project, long["characters"] + 20)
    await person.change(long["id"], text="Two gates.")
    other = await person.write("A fence.", pinned=True)
    undone = await person.do(long["id"], "undo")
    assert (undone["text"], undone["pinned"]) == (text.strip(), False)
    memory = await person.memory()
    assert memory["pinned_characters"] == other["characters"]


@pytest.mark.parametrize("pinned", [True, False])
async def test_a_kind_comes_back_together_with_a_pin(
    person: Person, pinned: bool
) -> None:
    entry = await person.write("Two gates.", kind="finding", pinned=not pinned)
    await person.change(entry["id"], kind="fact", pinned=pinned)
    undone = await person.do(entry["id"], "undo")
    found = (undone["kind"], undone["outcome"], undone["pinned"])
    assert found == ("finding", entry["outcome"], not pinned)
