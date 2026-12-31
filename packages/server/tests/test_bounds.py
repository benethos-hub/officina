"""A number or a time that no store can hold is refused with its place."""

from __future__ import annotations

import pytest
from httpx import AsyncClient

from benethos_officina_common.texts import MAX_NUMBER

TOO_LARGE = MAX_NUMBER + 1


@pytest.mark.parametrize(
    ("path", "wrong"),
    [
        ("/api/sign-ins", {"after": 2**63}),
        ("/api/me/sign-ins", {"after": 2**63}),
        ("/api/projects/{project}/changes", {"after": 2**63}),
        ("/api/projects/{project}/files/fees.csv/content", {"version": 2**63}),
        ("/api/chats", {"day_began": "0001-01-01T00:00:00Z"}),
        # The bounds are those that a browser holds and that a time can be moved in.
        ("/api/sign-ins", {"after": TOO_LARGE}),
        ("/api/sign-ins", {"after": 0}),
        ("/api/projects/{project}/points", {"after": TOO_LARGE}),
        (f"/api/points/{TOO_LARGE}", {}),
        ("/api/chats", {"day_began": "9999-12-31T23:59:59Z"}),
    ],
)
async def test_what_no_store_holds_is_refused(
    path: str, wrong: dict[str, object], api: AsyncClient
) -> None:
    project = await api.post("/api/projects", json={"name": "cars"})
    url = path.format(project=project.json()["id"])
    answer = await api.get(url, params=wrong)
    assert answer.status_code == 422, answer.text
