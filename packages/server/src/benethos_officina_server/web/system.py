"""The requests for what the server read and for how it stands."""

from __future__ import annotations

from fastapi import FastAPI

from benethos_officina_common.states import Ability
from benethos_officina_common.system import (
    Configuration,
    Missing,
    NamedProject,
    SeenWorker,
    ServerState,
)
from benethos_officina_server.domain import system


def add_system_routes(app: FastAPI, known: system.System) -> None:
    """Add the requests that a person looks at the whole system with."""

    @app.get("/api/config")
    async def read_configuration() -> Configuration:
        """Show the agent types, the workflows and the checks.

        The server read them from files when it started. The skills have a request of
        their own.
        """
        catalog = known.catalog
        return Configuration(
            agent_types=catalog.types,
            workflows=catalog.workflows,
            checks=catalog.checks,
        )

    @app.get("/api/state")
    async def read_state() -> ServerState:
        """Say how the server stands, which workers are there and what is missing.

        `missing` names what a type or a project needs and no worker can do. Projects in
        the archive do not count. It is `null` in the first 45 seconds after a start,
        since the server may not have heard every worker by then.
        """
        standing = await known.standing()
        waiting, at_work = standing.load or (None, None)
        lacks = standing.lacks
        return ServerState(
            started_at=standing.started_at,
            database_revision=standing.revision,
            newest_revision=standing.newest_revision,
            nats_answers=standing.load is not None,
            tasks_waiting=waiting,
            tasks_at_work=at_work,
            workers=[_worker_sent(one) for one in standing.workers],
            missing=None if lacks is None else [_missing_sent(one) for one in lacks],
        )


def _worker_sent(one: system.KnownWorker) -> SeenWorker:
    sign = one.sign
    abilities = {
        Ability.SEARCH: sign.searches_web,
        Ability.COMMANDS: sign.runs_commands,
        Ability.DISK: sign.reaches_disk,
        Ability.REPOSITORY: sign.repositories is not None,
        Ability.FOLDER: sign.folders is not None,
    }
    return SeenWorker(
        id=sign.worker_id,
        first_seen_at=one.first_seen_at,
        last_seen_at=one.last_seen_at,
        models=list(sign.models),
        can=[ability for ability, can in abilities.items() if can],
    )


def _missing_sent(one: system.Lack) -> Missing:
    return Missing(
        ability=one.ability,
        name=one.name,
        types=one.types,
        projects=[
            NamedProject(id=project.id, name=project.name) for project in one.projects
        ],
    )
