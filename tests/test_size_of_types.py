"""The count of what an agent of each type gets counts the whole of it once."""

from __future__ import annotations

import shutil
from dataclasses import replace
from pathlib import Path

import pytest

from benethos_officina_server.domain.catalog import read_catalog
from size_of_types import CONFIG, main, size_of


@pytest.mark.parametrize("name", ["reader", "coordinator", "chat-partner"])
def test_a_longer_text_of_a_type_is_counted_once(name: str, tmp_path: Path) -> None:
    folder = tmp_path / "config"
    shutil.copytree(CONFIG, folder)
    before = size_of(read_catalog(folder), name)
    with (folder / "agent-types" / f"{name}.md").open("a", encoding="utf-8") as file:
        file.write("Read on.\n")
    after = size_of(read_catalog(folder), name)
    added = len("\nRead on.")
    assert after == replace(before, own=before.own + added, all=before.all + added)


def test_it_prints_every_type_with_the_largest_first(
    monkeypatch: pytest.MonkeyPatch, capsys: pytest.CaptureFixture[str]
) -> None:
    for variable in ("PYDANTIC_AI_NO_VERSION_CHECK", "PYDANTIC_AI_NO_BANNER"):
        # Set first, so that the end of the test removes what the script sets.
        monkeypatch.setenv(variable, "1")
    main()
    head, *lines = [line.split() for line in capsys.readouterr().out.splitlines()]
    assert head == ["type", "system", "own", "memory", "worker", "tools", "all"]
    names = {kind.name for kind in read_catalog(CONFIG).types}
    assert {name for name, *_ in lines} == names
    counted = [[int(one) for one in numbers] for _, *numbers in lines]
    assert [sum(numbers) for *numbers, _ in counted] == [one[-1] for one in counted]
    assert counted == sorted(counted, key=lambda one: -one[-1])
