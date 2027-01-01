"""Who reads from outside has no way to a network, in every config."""

from __future__ import annotations

from pathlib import Path

import pytest

from benethos_officina_server.domain.catalog import DescriptionError, read_catalog

RUNS = ["tools: [run_command]", "workplace: own", "checks: careful"]
WITH_NETWORK = [*RUNS, "network: true"]
WITH_REMOTE = [*WITH_NETWORK, "remote: true"]
BUILDER = "may start an agent of the type builder, which has a network"


@pytest.fixture
def folder(tmp_path: Path) -> Path:
    for name in ("agent-types", "workflows", "checks"):
        (tmp_path / name).mkdir()
    (tmp_path / "checks" / "careful.md").write_text(
        "---\nname: careful\ndescription: x\njudge: x\nperson: true\n---\nLook.",
        encoding="utf-8",
    )
    for name in ("dispatcher", "coordinator", "chat-partner"):
        _write(tmp_path, name)
    _write(tmp_path, "builder", *WITH_NETWORK)
    return tmp_path


def _write(folder: Path, name: str, *fields: str) -> None:
    head = [f"name: {name}", "description: x", "model: x", *fields]
    text = "\n".join(["---", *head, "---", "Do it."])
    (folder / "agent-types" / f"{name}.md").write_text(text, encoding="utf-8")


def _refusal(folder: Path) -> str:
    with pytest.raises(DescriptionError) as failure:
        read_catalog(folder)
    return str(failure.value)


@pytest.mark.parametrize("tool", ["read_page", "search_web"])
@pytest.mark.parametrize(
    ("fields", "way"),
    [
        (["network: true"], "has a network"),
        ([*RUNS[1:], "network: true", "remote: true"], "has a remote"),
        (["spawns: [builder]"], BUILDER),
        (["spawns: [lead]"], f"may start an agent of the type lead, which {BUILDER}"),
    ],
)
def test_a_reader_with_a_way_out_is_refused_with_that_way(
    tool: str, fields: list[str], way: str, folder: Path
) -> None:
    _write(folder, "lead", "spawns: [builder]")
    tools = [tool, "run_command"] if "remote: true" in fields else [tool]
    _write(folder, "reader", f"tools: [{', '.join(tools)}]", *fields)
    assert _refusal(folder) == (
        f"The file agent-types/reader.md names the tool {tool}, and the type reader"
        f" {way}. Who reads from outside must have no way to a network."
    )


def test_a_reader_in_the_workplace_of_an_agent_with_a_network_is_refused(
    folder: Path,
) -> None:
    _write(folder, "builder", *WITH_REMOTE, "spawns: [reader]")
    _write(folder, "reader", "tools: [read_page]", "workplace: parent")
    way = "works in the workplace of the type builder, which has a remote."
    assert way in _refusal(folder)
    # In a place of its own nobody runs what it left there.
    _write(folder, "reader", "tools: [read_page]")
    read_catalog(folder)


def test_a_reader_may_start_a_reader(folder: Path) -> None:
    _write(folder, "reader", "tools: [read_page]", "spawns: [reader, searcher]")
    _write(folder, "searcher", "tools: [search_web]")
    # An agent with a network may start it. That one reads nothing itself.
    _write(folder, "builder", *WITH_NETWORK, "spawns: [reader]")
    assert read_catalog(folder).type("reader") is not None
