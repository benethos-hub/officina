"""The whole server in one process: the intake and the API."""

from __future__ import annotations

import asyncio
import logging
import signal
from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

import uvicorn
from uvicorn.server import HANDLED_SIGNALS

from agent_xt_server.data.connection import connect
from agent_xt_server.data.database import Database
from agent_xt_server.data.stream import create_stream
from agent_xt_server.domain.live import Live
from agent_xt_server.domain.runs import Runs
from agent_xt_server.intake.events import Intake
from agent_xt_server.intake.requests import answer_requests
from agent_xt_server.settings import Settings
from agent_xt_server.web.app import create_app

# How long open connections may take to end when the server stops.
_LAST_SECONDS = 5

_log = logging.getLogger(__name__)


class _WebServer(uvicorn.Server):
    """Stops on a signal and leaves the rest of the server time to stop.

    uvicorn raises the signal again as soon as it has stopped itself. That
    would end the process while the intake still stores an event.
    """

    @contextmanager
    def capture_signals(self) -> Iterator[None]:
        before = {one: signal.signal(one, self.handle_exit) for one in HANDLED_SIGNALS}
        try:
            yield
        finally:
            for one, handler in before.items():
                signal.signal(one, handler)


async def serve(settings: Settings, stop: asyncio.Event | None = None) -> None:
    """Run the server until a signal arrives or ``stop`` is set."""
    database = Database(settings.database_url.get_secret_value())
    try:
        await _serve(settings, database, stop or asyncio.Event())
    finally:
        await database.close()


async def _serve(settings: Settings, database: Database, stop: asyncio.Event) -> None:
    runs = Runs(database)
    live = Live(runs)
    prefix = settings.subject_prefix

    async def open_run(task: str) -> UUID:
        run_id = await runs.open_run(task)
        try:
            await live.run_changed(run_id)
        except Exception as error:
            _log.warning("A run was not passed on: %s", type(error).__name__)
        return run_id

    async with connect(
        settings.nats_address,
        settings.nats_user,
        settings.nats_password.get_secret_value(),
    ) as client:
        stream = await create_stream(
            client,
            prefix,
            max_age=settings.stream_max_age_hours * 3600,
            max_bytes=settings.stream_max_bytes,
        )
        intake = Intake(client, prefix, runs.add_event, live.event_stored)
        web = _WebServer(
            uvicorn.Config(
                create_app(runs, live, host=settings.host),
                host=settings.host,
                port=settings.port,
                log_config=None,
                timeout_graceful_shutdown=_LAST_SECONDS,
            )
        )

        async def take_events() -> None:
            try:
                await intake.run(stream, stop)
            finally:
                stop.set()

        async def stop_web() -> None:
            await stop.wait()
            web.should_exit = True

        async with asyncio.TaskGroup() as tasks:
            tasks.create_task(take_events())
            tasks.create_task(stop_web())
            await answer_requests(client, prefix, open_run)
            await web.serve()
            stop.set()
