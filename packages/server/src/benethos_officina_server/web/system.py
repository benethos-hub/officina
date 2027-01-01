"""The requests for the whole system: its files, how it stands and its settings."""

from __future__ import annotations

from fastapi import Depends, FastAPI

from benethos_officina_common.states import Ability
from benethos_officina_common.system import (
    Configuration,
    KeptSettings,
    Missing,
    NamedProject,
    ProjectDefaults,
    SeenWorker,
    ServerState,
    SettingsForAll,
    SharedPart,
)
from benethos_officina_server.domain import system
from benethos_officina_server.domain.parts import Part
from benethos_officina_server.web.answers import user_sent
from benethos_officina_server.web.asking import (
    NOT_AN_ADMINISTRATOR,
    By,
    refuse_other_users,
)


def add_system_routes(app: FastAPI, known: system.System) -> None:
    """Add the requests that a person looks at the whole system with."""

    @app.get("/api/config")
    async def read_configuration() -> Configuration:
        """Show the agent types, what they share, the workflows and the checks.

        The server read them from files when it started. The skills have a request of
        their own.
        """
        catalog = known.catalog
        return Configuration(
            agent_types=catalog.types,
            parts=[
                _part_sent(part, catalog.types_with(part)) for part in catalog.parts
            ],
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

    @app.get("/api/settings")
    async def read_settings() -> KeptSettings:
        """Show the texts for all projects and the values for a new one.

        Before somebody set them the texts are empty.
        """
        return _settings_sent(await known.settings())

    @app.put(
        "/api/settings",
        dependencies=[Depends(refuse_other_users)],
        responses=NOT_AN_ADMINISTRATOR,
    )
    async def set_settings(settings: SettingsForAll, by: By) -> KeptSettings:
        """Set all of them at once. What is left out goes back to its first value.

        Only an administrator does it.

        An agent gets the texts with its next turn. No project changes. The form of a
        new one begins with the values of `new_project`, and the server gives them to
        none by itself.
        """
        kept = system.SettingsForAll(
            writing_rules=settings.writing_rules.strip(),
            answer_language=settings.answer_language.strip(),
            new_project=settings.new_project.model_dump(mode="json"),
        )
        return _settings_sent(await known.keep_settings(kept, by=by))


def _part_sent(part: Part, types: list[str]) -> SharedPart:
    return SharedPart(
        name=part.name,
        description=part.description,
        instructions=part.instructions,
        types=types,
        repository=part.when.repository,
    )


def _settings_sent(one: system.SettingsForAll) -> KeptSettings:
    return KeptSettings(
        writing_rules=one.writing_rules,
        answer_language=one.answer_language,
        new_project=ProjectDefaults(**one.new_project),
        by_user=user_sent(one.by_user),
        changed_at=one.changed_at,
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
