"""A person enters projects, reads them and changes them."""

from __future__ import annotations

from typing import Any
from uuid import uuid4

import pytest
from httpx import AsyncClient

URL = "/api/projects"
OTHER_SITE = {"Origin": "https://other.example"}


async def _enter(api: AsyncClient, **fields: Any) -> dict[str, Any]:
    answer = await api.post(URL, json=fields)
    assert answer.status_code == 201, answer.text
    entered: dict[str, Any] = answer.json()
    return entered


async def test_a_project_is_entered_and_read(api: AsyncClient) -> None:
    assert (await api.get(URL)).json() == []
    fields = {
        "name": "parking",
        "description": "Counts cars.",
        "instructions": "Write English.",
        "repository": "Parking_lot.2",
        "start_branch": "team/main",
        "remote": "https://git.example/team/parking.git",
        "lasting_branches": True,
        "coordinator": "helper",
        "coordinator_model": "strong",
        "notices": False,
        "threads_at_work": 5,
        "papers": ["docs/plan", "README.md"],
        "results": "manual",
        "questions": "ai",
    }
    entered = await _enter(api, **fields)
    assert {name: entered[name] for name in fields} == fields
    assert (await api.get(f"{URL}/{entered['id']}")).json() == entered


async def test_a_project_needs_no_more_than_a_name(api: AsyncClient) -> None:
    entered = await _enter(api, name="reading")
    assert (entered["repository"], entered["start_branch"]) == (None, None)
    assert entered["remote"] is None
    assert (entered["description"], entered["instructions"]) == ("", "")
    assert entered["lasting_branches"] is False
    assert (entered["coordinator"], entered["coordinator_model"]) == (None, None)
    assert (entered["notices"], entered["threads_at_work"]) == (True, 3)
    assert entered["papers"] == []
    assert (entered["results"], entered["questions"]) == ("auto", "auto")


async def test_a_project_asks_for_a_repository_of_its_own(api: AsyncClient) -> None:
    entered = await _enter(api, name="fees", makes_repository=True)
    assert entered["makes_repository"] is True
    assert entered["repository"] == f"fees_{entered['id']}"
    longest = await _enter(api, name="a" * 60, makes_repository=True)
    assert longest["repository"] == f"{'a' * 60}_{longest['id']}"
    given = await _enter(api, name="parking", repository="parking")
    assert given["makes_repository"] is False


async def test_the_projects_are_listed_by_name(api: AsyncClient) -> None:
    for name in ("b", "c", "a"):
        await _enter(api, name=name)
    assert [one["name"] for one in (await api.get(URL)).json()] == ["a", "b", "c"]


async def test_a_name_is_given_once(api: AsyncClient) -> None:
    first = await _enter(api, name="parking")
    answer = await api.post(URL, json={"name": "parking", "description": "Another."})
    assert answer.status_code == 409
    assert (await api.get(URL)).json() == [first]


@pytest.mark.parametrize(
    "fields",
    [
        {"name": ""},
        {"name": "Two words"},
        {"name": "a", "more": 1},
        {"name": "a", "instructions": "a" * 4_001},
        {"name": "a", "start_branch": "--force"},
        {"name": "a", "coordinator": ""},
        {"name": "a", "coordinator": "unknown"},
        {"name": "a", "threads_at_work": 0},
        {"name": "a", "threads_at_work": 21},
        {"name": "a", "papers": ["../other"]},
        {"name": "a", "papers": ["/etc"]},
        {"name": "a", "results": "never"},
        # Only a project with a repository has a remote.
        {"name": "a", "remote": "https://git.example/one"},
        {"name": "a", "repository": "a", "remote": "ssh://git.example/one"},
        # A repository that the system makes is new and named by nobody.
        {"name": "a", "makes_repository": True, "repository": "a"},
        {"name": "a", "makes_repository": True, "start_branch": "main"},
        {"name": "a", "makes_repository": True, "remote": "https://git.example/one"},
        # Only a project with a remote names what runs there.
        {"name": "a", "repository": "a", "git_server": "gitea"},
        # The name of a repository leads into no other folder.
        {"name": "a", "repository": ""},
        {"name": "a", "repository": ".."},
        {"name": "a", "repository": "../other"},
        {"name": "a", "repository": "one/two"},
        {"name": "a", "repository": "one\\two"},
        {"name": "a", "repository": "/srv/one"},
        {"name": "a", "repository": "c:one"},
        {"name": "a", "repository": "one\n"},
        {"name": "a", "repository": ".one"},
        {"name": "a", "repository": "one..two"},
        {"name": "a", "repository": "a" * 101},
        # A memory is decided by a person, or by the coordinator that asks one.
        {"name": "a", "memory": "ai"},
    ],
    ids=repr,
)
async def test_what_does_not_fit_is_refused(
    fields: dict[str, Any], api: AsyncClient
) -> None:
    assert (await api.post(URL, json=fields)).status_code == 422
    assert (await api.get(URL)).json() == []


async def test_a_change_leaves_the_other_fields(api: AsyncClient) -> None:
    before = await _enter(
        api, name="parking", description="Counts cars.", start_branch="main"
    )
    url = f"{URL}/{before['id']}"
    for change in (
        {"instructions": "Write English."},
        {"description": "Counts bicycles.", "lasting_branches": True},
        {"start_branch": None},
        {"papers": ["docs"], "threads_at_work": 1},
        {"notices": False, "results": "ai", "questions": "manual"},
        {"coordinator": "helper", "coordinator_model": "strong"},
        {"coordinator": None, "papers": []},
        {},
    ):
        after = await api.patch(url, json=change)
        assert after.status_code == 200
        assert after.json() == before | change
        before = after.json()
    assert (await api.patch(url, json={"memory": "ai"})).status_code == 422
    assert (await api.get(url)).json() == before


async def test_a_change_to_an_unknown_coordinator_is_refused(api: AsyncClient) -> None:
    before = await _enter(api, name="parking")
    url = f"{URL}/{before['id']}"
    change = {"coordinator": "unknown", "description": "Counts cars."}
    answer = await api.patch(url, json=change)
    assert (answer.status_code, answer.json()) == (
        422,
        {"detail": "There is no such agent type."},
    )
    assert (await api.get(url)).json() == before


async def test_a_remote_is_set_changed_and_removed(api: AsyncClient) -> None:
    before = await _enter(api, name="parking", repository="parking")
    url = f"{URL}/{before['id']}"
    for address in ("https://git.example/one", "https://git.example/two", None):
        after = await api.patch(url, json={"remote": address})
        assert after.json() == before | {"remote": address}
        assert after.json()["has_credential"] is False


async def test_a_made_repository_gets_no_remote_later(api: AsyncClient) -> None:
    entered = await _enter(api, name="fees", makes_repository=True)
    url = f"{URL}/{entered['id']}"
    refused = await api.patch(url, json={"remote": "https://git.example/one"})
    assert refused.status_code == 422
    assert refused.json()["detail"].endswith("has no remote.")
    assert (await api.get(url)).json()["remote"] is None
    # Saying that there is none stays possible.
    assert (await api.patch(url, json={"remote": None})).status_code == 200


async def test_plain_http_is_for_the_hosts_that_the_server_names(
    api: AsyncClient,
) -> None:
    entered = await _enter(api, name="parking", repository="parking")
    url = f"{URL}/{entered['id']}"
    # The fixture of the projects names this host with its port.
    address = "http://git.test:3000/team/parking"
    answer = await api.patch(url, json={"remote": address})
    assert answer.json()["remote"] == address
    for other in ("http://git.test/parking", "http://git.example:3000/parking"):
        answer = await api.patch(url, json={"remote": other})
        assert answer.status_code == 422
        assert answer.json()["detail"].startswith("The address of a remote begins")
    assert (await api.get(url)).json()["remote"] == address


async def test_the_product_at_the_remote_goes_with_its_address(
    api: AsyncClient,
) -> None:
    """A wrong product takes a push and says nothing of it."""
    first, other = "https://git.example/one", "https://git.example/other"
    given = {"name": "parking", "repository": "parking", "remote": first}
    entered = await api.post("/api/projects", json=given | {"git_server": "forgejo"})
    assert entered.json()["git_server"] == "forgejo"
    url = f"/api/projects/{entered.json()['id']}"

    async def after(**fields: str | None) -> str | None:
        answer = await api.patch(url, json=fields)
        assert answer.status_code == 200
        found: str | None = answer.json()["git_server"]
        return found

    # The same address again changes nothing.
    assert await after(remote=first, description="Cars.") == "forgejo"
    assert await after(remote=other) is None
    assert await after(git_server="gitea") == "gitea"
    assert await after(remote=first, git_server="github") == "github"
    assert await after(remote=None) is None
    for refused in ({"git_server": "gitea"}, {"git_server": "bitbucket"}):
        assert (await api.patch(url, json=refused)).status_code == 422
    page = (await api.get(f"{url}/changes")).json()
    about = [sorted(one["about"]) for one in page["steps"]]
    # The name stands there also when only the address was given.
    assert about.count(["git_server", "remote"]) == 3


async def test_name_and_repository_of_a_project_stay(api: AsyncClient) -> None:
    before = await _enter(api, name="parking", repository="parking")
    url = f"{URL}/{before['id']}"
    for change in ({"name": "other"}, {"repository": "other"}):
        assert (await api.patch(url, json=change)).status_code == 422
    assert (await api.get(url)).json() == before


async def test_an_unknown_project_is_said_to_be(api: AsyncClient) -> None:
    url = f"{URL}/{uuid4()}"
    assert (await api.get(url)).status_code == 404
    assert (await api.patch(url, json={"description": "a"})).status_code == 404
    assert (await api.patch(url, json={})).status_code == 404


async def test_the_page_of_another_site_changes_no_project(api: AsyncClient) -> None:
    answer = await api.post(URL, json={"name": "parking"}, headers=OTHER_SITE)
    assert answer.status_code == 403
    entered = await _enter(api, name="parking")
    url = f"{URL}/{entered['id']}"
    answer = await api.patch(url, json={"description": "a"}, headers=OTHER_SITE)
    assert answer.status_code == 403
    assert (await api.get(URL)).json() == [entered]
