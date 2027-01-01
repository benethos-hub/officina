"""Agents in one workplace replace no file of each other in the part temp."""

from __future__ import annotations

from pathlib import Path
from types import SimpleNamespace
from typing import Any
from uuid import UUID, uuid4

import pytest
from pydantic_ai.exceptions import ToolFailed

from benethos_officina_common.messaging.turns import Workplace
from benethos_officina_worker.shared.parts import Parts
from benethos_officina_worker.tools.changes import write_in_temp
from benethos_officina_worker.tools.files import list_folder, read_file
from benethos_officina_worker.tools.surroundings import Surroundings
from benethos_officina_worker.turns import assembly
from benethos_officina_worker.turns.workplace import PlaceOfAgent
from given_copies import copies_of
from given_messages import given

RUN = uuid4()
AGENT = UUID("1f0c22ab-7d3e-4c51-9a80-5b2f6e0d9c14")


@pytest.fixture
def parts(tmp_path: Path) -> Parts:
    parts = Parts(tmp_path / "workplace")
    (parts.folder / "working-copy").mkdir(parents=True)
    parts.make()
    return parts


def _agent(parts: Parts, folder: str | None = None) -> Any:
    """Return what a tool sees of an agent. The one without a folder is at the top."""
    no_tree: Any = None
    return SimpleNamespace(deps=Surroundings(parts, no_tree, temp_folder=folder))


async def test_agents_side_by_side_keep_their_files_apart(parts: Parts) -> None:
    above, one, other = (
        _agent(parts),
        _agent(parts, "agent-1"),
        _agent(parts, "agent-2"),
    )
    assert await write_in_temp(above, "1.md", "above") == "1.md was made."
    said = await write_in_temp(one, "1.md", "one")
    assert said == "../temp/agent-1/1.md was made."
    said = await write_in_temp(other, "found/1.md", "other")
    assert said == "../temp/agent-2/found/1.md was made."
    assert await write_in_temp(other, "1.md", "other") == said.replace("found/", "")
    # Each reads from the top, and by the path that the answer named.
    for reader in (above, one, other):
        listed = await list_folder(reader, place="temp")
        assert listed == "1.md (5 bytes)\nagent-1/\nagent-2/"
        assert await read_file(reader, "1.md", place="temp") == "1\tabove"
        assert await read_file(reader, "../temp/agent-1/1.md") == "1\tone"
        assert await read_file(reader, "agent-2/1.md", place="temp") == "1\tother"


@pytest.mark.parametrize(
    "path", ["a.md", "./a.md", "../temp/a.md", "agent-1/a.md", "../temp/agent-1/a.md"]
)
async def test_an_agent_can_give_a_path_as_an_answer_named_it(
    path: str, parts: Parts
) -> None:
    agent = _agent(parts, "agent-1")
    await write_in_temp(agent, "a.md", "first")
    assert (await write_in_temp(agent, path, "second")).endswith("a.md was replaced.")
    assert (parts.temp / "agent-1" / "a.md").read_text() == "second"
    assert [one.name for one in parts.temp.iterdir()] == ["agent-1"]


@pytest.mark.parametrize("path", ["../a.md", "b/../../a.md", "../working-copy/a.md"])
async def test_no_path_leads_out_of_the_folder(path: str, parts: Parts) -> None:
    for place in (parts.temp, parts.working_copy):
        (place / "a.md").write_text("above")
    with pytest.raises(ToolFailed, match="outside"):
        await write_in_temp(_agent(parts, "agent-1"), path, "one")
    for place in (parts.temp, parts.working_copy):
        assert (place / "a.md").read_text() == "above"


async def test_a_link_in_the_place_of_the_folder_is_refused(
    parts: Parts, tmp_path: Path
) -> None:
    outside = tmp_path / "outside"
    outside.mkdir()
    try:
        (parts.temp / "agent-1").symlink_to(outside, target_is_directory=True)
    except OSError:
        pytest.skip("this machine makes no links")
    with pytest.raises(ToolFailed, match="temp/agent-1 of the workplace is no folder"):
        await write_in_temp(_agent(parts, "agent-1"), "a.md", "one")
    assert list(outside.iterdir()) == []


async def test_a_file_in_the_place_of_the_folder_is_refused(parts: Parts) -> None:
    (parts.temp / "agent-1").write_text("a program wrote this")
    with pytest.raises(ToolFailed, match="temp/agent-1 of the workplace is no folder"):
        await write_in_temp(_agent(parts, "agent-1"), "a.md", "one")


@pytest.mark.parametrize("own", [True, False])
async def test_only_an_agent_in_the_workplace_of_another_one_gets_a_folder(
    own: bool, trial_repository: Path, tmp_path: Path
) -> None:
    folder = tmp_path / "copies"
    folder.mkdir()
    copies = copies_of(trial_repository, folder)
    workplace = given(Workplace, owner=AGENT if own else uuid4(), origin=None)
    copies.open(RUN, workplace, new=True)
    task: Any = SimpleNamespace(workplace=workplace, agent_id=AGENT)
    briefing: Any = SimpleNamespace(last_step=0, went_on=None)
    one = assembly._workplace_of(task, briefing)
    assert one is not None
    assert one.own is own
    no_tree: Any = None
    around = await PlaceOfAgent(copies, RUN, no_tree, workplace=one).open()
    # The name holds the beginning of the id, which the agent above hears.
    assert around.temp_folder == (None if own else "agent-1f0c22ab")
