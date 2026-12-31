"""The requests of the web interface for the chats."""

from __future__ import annotations

from datetime import datetime, timedelta
from typing import Any
from uuid import UUID, uuid4

import psycopg
import pytest
from httpx import AsyncClient

from benethos_officina_server.domain.chats.chats import Chats

# When the day of the reader began. The zone is another one than that of the server.
DAY = datetime.fromisoformat("2026-12-28T00:00:00+05:30")


async def _page(api: AsyncClient, **query: Any) -> dict[str, Any]:
    known = {"day_began": DAY.isoformat()}
    answer = await api.get("/api/chats", params=known | query)
    assert answer.status_code == 200, answer.text
    return dict(answer.json())


def _titles(page: dict[str, Any]) -> list[str]:
    return [one["title"] for one in page["chats"]]


@pytest.fixture
def written(tables: str) -> Any:
    """Set when the texts of a chat were written."""

    def at(chat: UUID, time: datetime, place: int = 1) -> None:
        with psycopg.connect(tables) as connection:
            connection.execute(
                "UPDATE runs SET opened_at = %s WHERE thread_id = %s AND place = %s",
                (time, chat, place),
            )

    return at


async def test_a_chat_is_begun_read_and_gone_on_with(api: AsyncClient) -> None:
    begun = await api.post("/api/chats", json={"text": "Heat pumps?\nIn short."})
    assert begun.status_code == 201
    chat = begun.json()
    assert chat.keys() == {"id", "title", "opened_at", "opened_by_user", "runs"}
    path = f"/api/chats/{chat['id']}"
    entered = await api.post(f"{path}/runs", json={"text": "And gas?"})
    assert (entered.status_code, entered.json()["state"]) == (201, "waiting")
    # It is no run of a project, and no run that stands alone.
    assert entered.json()["project_id"] is None
    assert (await api.get("/api/runs", params={"alone": True})).json() == []
    read = (await api.get(path)).json()
    assert [(one["place"], one["task"]) for one in read["runs"]] == [
        (1, "Heat pumps?\nIn short."),
        (2, "And gas?"),
    ]
    out = await api.post(f"/api/runs/{entered.json()['id']}/take-out")
    assert out.status_code < 300, out.text


async def test_a_chat_is_no_thread_for_the_requests_of_threads(
    api: AsyncClient,
) -> None:
    chat = (await api.post("/api/chats", json={"text": "Hello"})).json()
    path = f"/api/threads/{chat['id']}"
    assert (await api.get(path)).status_code == 404
    assert (await api.get(f"{path}/runs")).status_code == 404
    assert (await api.post(f"{path}/close")).status_code == 404
    assert (await api.post(f"{path}/runs", json={"task": "x"})).status_code == 404


async def test_a_title_is_one_that_can_be_read(api: AsyncClient) -> None:
    chat = (await api.post("/api/chats", json={"text": "Hello"})).json()
    path = f"/api/chats/{chat['id']}"
    changed = await api.patch(path, json={"title": "Heat pumps"})
    assert (changed.status_code, changed.json()["title"]) == (200, "Heat pumps")
    for wrong in ("", "  ", "x" * 81):
        assert (await api.patch(path, json={"title": wrong})).status_code == 422
    assert (await api.post("/api/chats", json={"text": " "})).status_code == 422


async def test_an_unknown_chat_gets_404(api: AsyncClient) -> None:
    path = f"/api/chats/{uuid4()}"
    assert (await api.get(path)).status_code == 404
    assert (await api.patch(path, json={"title": "x"})).status_code == 404
    assert (await api.post(f"{path}/runs", json={"text": "x"})).status_code == 404
    unknown = await api.get("/api/chats", params={"after": str(uuid4())})
    assert unknown.status_code == 404


async def test_the_list_counts_by_the_day_of_the_reader(
    api: AsyncClient, chats: Chats, written: Any
) -> None:
    second = timedelta(seconds=1)
    week = DAY - timedelta(days=6)
    times = {"now": DAY, "yesterday": DAY - second, "week": week, "old": week - second}
    for title, time in times.items():
        written((await chats.begin(title)).id, time)
    page = await _page(api)
    assert _titles(page) == ["now", "yesterday", "week", "old"]
    assert page["by_age"] == {"every": 4, "today": 1, "week": 3, "older": 1}
    assert _titles(await _page(api, age="today")) == ["now"]
    assert _titles(await _page(api, age="week")) == ["now", "yesterday", "week"]
    assert _titles(await _page(api, age="older")) == ["old"]
    found = await _page(api, title=" E ", age="today")
    assert found["by_age"] == {"every": 2, "today": 0, "week": 2, "older": 0}
    assert found["chats"] == []


async def test_a_new_text_brings_a_chat_to_the_front(
    api: AsyncClient, chats: Chats, written: Any
) -> None:
    first, second = [await chats.begin(title) for title in ("first", "second")]
    written(first.id, DAY - timedelta(days=20))
    written(second.id, DAY - timedelta(days=10))
    await chats.write(first.id, "Once more")
    written(first.id, DAY, place=2)
    assert _titles(await _page(api)) == ["first", "second"]


async def test_the_list_comes_in_pages(
    api: AsyncClient, chats: Chats, written: Any
) -> None:
    every = [(await chats.begin(str(number))).id for number in range(5)]
    for chat in every:
        # Those with the same time stand in the order of their ids.
        written(chat, DAY)
    seen: list[str] = []
    query: dict[str, Any] = {"most": 2}
    for older in (True, True, False):
        page = await _page(api, **query)
        assert page["older"] is older
        assert page["by_age"]["every"] == 5
        seen += [one["id"] for one in page["chats"]]
        query["after"] = seen[-1]
    assert seen == [str(one) for one in sorted(every)]


async def test_a_list_without_a_day_takes_that_of_the_server(
    api: AsyncClient, chats: Chats
) -> None:
    await chats.begin("Hello")
    page = (await api.get("/api/chats", params={"most": 5})).json()
    assert page["by_age"] == {"every": 1, "today": 1, "week": 1, "older": 0}
    # A day without a zone says nothing.
    wrong = {"day_began": "2026-12-28T00:00:00"}
    assert (await api.get("/api/chats", params=wrong)).status_code == 422


async def test_the_search_finds_a_chat_by_its_title(
    api: AsyncClient, chats: Chats
) -> None:
    first, second = [await chats.begin(f"Heat pump {one}") for one in "ab"]
    await chats.begin("Something else")
    found = (await api.get("/api/search", params={"text": "HEAT", "most": 1})).json()
    assert found["chats"] == {
        "hits": [{"id": str(second.id), "title": "Heat pump b"}],
        "more": True,
    }
    assert found["threads"]["hits"] == []
    every = (await api.get("/api/search", params={"text": "heat"})).json()["chats"]
    assert [one["id"] for one in every["hits"]] == [str(second.id), str(first.id)]
    assert not every["more"]
