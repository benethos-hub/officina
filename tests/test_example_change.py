"""The parts of the example that change a repository fit together."""

from __future__ import annotations

from pathlib import Path

import pytest

from benethos_officina_server.domain.catalog import Catalog, read_catalog

CONFIG = Path(__file__).resolve().parent.parent / "config"


@pytest.fixture(scope="module")
def catalog() -> Catalog:
    return read_catalog(CONFIG)


def test_whoever_gets_a_task_can_read_the_files_that_it_names(catalog: Catalog) -> None:
    # A task can name a file of the project. The one who searches the web knows none.
    reads = {
        one.name
        for one in catalog.types
        if {"list_project_files", "read_project_file"} <= set(one.tools)
    }
    for kind in catalog.types:
        if kind.name in reads:
            assert set(kind.spawns) - {"web-researcher"} <= reads, kind.name
