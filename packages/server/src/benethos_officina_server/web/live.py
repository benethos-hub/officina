"""The WebSockets that keep the web interface current.

Each message about the lists is a ``Change``, or a ``RequestAtWork`` for a request
to a model that runs now. Each message for one run is an ``Event`` or
``AgentChanged``. The ``kind`` tells them apart. OpenAPI describes no WebSocket.
The types ``Event`` and ``Agent`` are part of it, since the HTTP API sends them too.
"""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from contextlib import aclosing, suppress
from dataclasses import asdict
from typing import Annotated, Final
from uuid import UUID

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect
from starlette.websockets import WebSocketState

from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.runs import AgentChanged, Change
from benethos_officina_common.texts import MAX_NUMBER
from benethos_officina_server.domain.runs import live as live_news
from benethos_officina_server.domain.runs import reading
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import Reader, UnknownRunError
from benethos_officina_server.web.answers import agent_sent, event_sent, sign_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.refusals import close_live

After = Annotated[int, Query(ge=0, le=MAX_NUMBER)]
# After a code below 4000 the page joins again, and loads what it shows anew.
_JOIN_AGAIN: Final = 1000


def add_live_routes(app: FastAPI, reader: Reader, live: Live) -> None:
    @app.websocket("/api/live/changes")
    async def watch_changes(websocket: WebSocket, by: By) -> None:
        async def send() -> None:
            while True:
                one = await changes.next()
                message = (
                    sign_sent(one)
                    if isinstance(one, RequestSign)
                    else _change_sent(one)
                )
                await websocket.send_text(message.model_dump_json())

        # Collected before the connection is accepted. The other side can
        # then load the lists and misses no change in between.
        with live.connection_of(by) as end, live.changes(by=by) as changes:
            await changes.begin()
            await websocket.accept()
            await _until_closed(websocket, send(), end)

    @app.websocket("/api/live/runs/{run_id}")
    async def watch_run(
        websocket: WebSocket, run_id: UUID, by: By, after: After = 0
    ) -> None:
        async def send() -> None:
            async with aclosing(live.follow(run_id, after)) as news:
                async for one in news:
                    message = (
                        AgentChanged(agent=agent_sent(one))
                        if isinstance(one, reading.Agent)
                        else event_sent(one)
                    )
                    await websocket.send_text(message.model_dump_json())

        await websocket.accept()
        # Counted before the look at the run. So no access ends unseen in between.
        with live.connection_of(by) as end:
            try:
                await reader.run(run_id, by=by)
            except UnknownRunError:
                await close_live(websocket, 404, "There is no run with this id.")
                return
            await _until_closed(websocket, send(), end)


def _change_sent(one: live_news.Change) -> Change:
    """Return a change without the user who alone is told of it."""
    fields = asdict(one)
    del fields["private_to"]
    return Change(**fields)


async def _until_closed(
    websocket: WebSocket, sending: Coroutine[None, None, None], end: asyncio.Event
) -> None:
    """Send until the other side closes the connection, or until it has to end."""

    async def receive() -> None:
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass

    parts = (sending, receive(), end.wait())
    tasks = [asyncio.create_task(one) for one in parts]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            await task
    except WebSocketDisconnect:
        return
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
    if websocket.client_state == WebSocketState.CONNECTED:
        # The other side can be gone by now.
        with suppress(WebSocketDisconnect):
            await websocket.close(_JOIN_AGAIN, "What you have access to has changed.")
