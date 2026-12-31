"""A person takes along how a project is set, and no credential."""

from __future__ import annotations

import json
from io import BytesIO
from typing import Any
from uuid import UUID, uuid4
from zipfile import ZipFile

import pytest
from httpx import AsyncClient

from benethos_officina_server.domain.projects.projects import Project, Projects

# Every field that the API sends of a project. A new one is entered here after somebody
# made sure that it holds no secret, since the archive has it from then on.
FIELDS = {
    "id",
    "name",
    "description",
    "instructions",
    "repository",
    "makes_repository",
    "start_branch",
    "remote",
    "git_server",
    "has_credential",
    "lasting_branches",
    "moves_start",
    "coordinator",
    "coordinator_model",
    "notices",
    "threads_at_work",
    "papers",
    "results",
    "questions",
    "memory",
    "pinned_size",
    "thread_points_size",
    "directory_size",
    "archive_size",
    "files_at",
    "folders",
    "links",
    "links.name",
    "links.address",
    "links.inside",
    "skills",
    "created_at",
    "archived_at",
    "credential_by_user",
    "credential_by_user.id",
    "credential_by_user.name",
}


@pytest.fixture
async def project(projects: Projects) -> Project:
    return await projects.enter(
        "parking",
        description="Counts \u00c4 cars.",
        repository="parking",
        remote="https://git.example/ada/parking.git",
        links=({"name": "docs", "address": "https://docs.example/", "inside": False},),
    )


async def _archive(api: AsyncClient, project_id: UUID) -> dict[str, str]:
    answer = await api.get(f"/api/projects/{project_id}/download")
    assert answer.status_code == 200, answer.text
    with ZipFile(BytesIO(answer.content)) as archive:
        return {one: archive.read(one).decode() for one in archive.namelist()}


def _names(value: Any, above: str = "") -> set[str]:
    """Return the names of all fields, however deep they lie."""
    if isinstance(value, list):
        return set().union(*(_names(one, above) for one in value))
    if not isinstance(value, dict):
        return set()
    found = {f"{above}{name}" for name in value}
    return found.union(*(_names(one, f"{above}{name}.") for name, one in value.items()))


async def test_every_setting_goes_along_and_the_credential_does_not(
    api: AsyncClient, project: Project
) -> None:
    secret = f"{uuid4().hex}{uuid4().hex}"
    body = {"user": "ada", "secret": secret}
    path = f"/api/projects/{project.id}"
    given = await api.put(f"{path}/credential", json=body)
    assert given.is_success, given.text
    found = await _archive(api, project.id)
    settings = json.loads(found["project.json"])
    assert settings == (await api.get(path)).json()
    assert settings["has_credential"] is True
    assert "Counts \u00c4 cars." in found["project.json"]
    assert "\n## Settings\n\n`project.json` holds every" in found["project.md"]
    assert _names(settings) == FIELDS
    assert [name for name, text in found.items() if secret in text] == []


async def test_what_has_the_form_of_a_secret_is_struck_in_the_settings(
    api: AsyncClient, projects: Projects
) -> None:
    # It is made up here, so that no line of this file looks like one.
    key = "gh" + "p_" + "a1B2" * 9
    project = await projects.enter(
        "parking", description=f"Use {key}.", instructions=f"Never print {key}."
    )
    found = await _archive(api, project.id)
    for name in ("project.md", "project.json"):
        assert key not in found[name]
        assert found[name].count("[struck: a token of GitHub]") == 2
