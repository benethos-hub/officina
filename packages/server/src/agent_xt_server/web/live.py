"""The WebSockets that keep the web interface current.

Each message is a ``Run`` or an ``Event``, the same types that the HTTP API
sends. OpenAPI describes no WebSocket, but both types are part of it.
"""

from __future__ import annotations

import asyncio
from collections.abc import Coroutine
from contextlib import aclosing
from typing import Annotated
from urllib.parse import urlsplit
from uuid import UUID

from fastapi import FastAPI, Query, WebSocket, WebSocketDisconnect

from agent_xt_common.events import MAX_NUMBER
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.runs import RunReader, UnknownRunError
from agent_xt_server.web.models import Event, Run

After = Annotated[int, Query(ge=0, le=MAX_NUMBER)]

# The codes from 4000 on are free for an application.
UNKNOWN_RUN = 4404


def add_live_routes(app: FastAPI, reader: RunReader, live: Live) -> None:
    @app.websocket("/api/live/runs")
    async def watch_runs(websocket: WebSocket) -> None:
        async def send() -> None:
            while True:
                run = await changed.next()
                await websocket.send_text(Run.of(run).model_dump_json())

        if not _is_own_page(websocket):
            await websocket.close()
            return
        # Collected before the connection is accepted. The other side can
        # then load the list and misses no change in between.
        with live.changed_runs() as changed:
            await websocket.accept()
            await _until_closed(websocket, send())

    @app.websocket("/api/live/runs/{run_id}")
    async def watch_run(websocket: WebSocket, run_id: UUID, after: After = 0) -> None:
        async def send() -> None:
            async with aclosing(live.events(run_id, after)) as events:
                async for stored in events:
                    await websocket.send_text(Event.of(stored).model_dump_json())

        if not _is_own_page(websocket):
            await websocket.close()
            return
        await websocket.accept()
        try:
            await reader.run(run_id)
        except UnknownRunError:
            await websocket.close(UNKNOWN_RUN, "There is no run with this id.")
            return
        await _until_closed(websocket, send())


def _is_own_page(websocket: WebSocket) -> bool:
    """Say whether the page that connects came from this address.

    A browser lets the page of any site open a WebSocket to this machine. It
    names the site in ``Origin``. A client that is no browser names none.
    """
    origin = websocket.headers.get("origin")
    return origin is None or urlsplit(origin).netloc == websocket.headers.get("host")


async def _until_closed(
    websocket: WebSocket, sending: Coroutine[None, None, None]
) -> None:
    """Send until the other side closes the connection."""

    async def receive() -> None:
        while (await websocket.receive())["type"] != "websocket.disconnect":
            pass

    tasks = [asyncio.create_task(sending), asyncio.create_task(receive())]
    try:
        done, _ = await asyncio.wait(tasks, return_when=asyncio.FIRST_COMPLETED)
        for task in done:
            await task
    except WebSocketDisconnect:
        pass
    finally:
        for task in tasks:
            task.cancel()
        await asyncio.gather(*tasks, return_exceptions=True)
