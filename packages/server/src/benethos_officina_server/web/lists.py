"""The requests for lists with filters."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query

from benethos_officina_common.lists import (
    Found,
    HitsInGroup,
    Opener,
    ProjectList,
    ProjectStepPage,
    StepsInPage,
    ThreadPage,
    ThreadsInPage,
)
from benethos_officina_common.states import ProjectFilter, ThreadFilter
from benethos_officina_common.texts import MAX_NUMBER, Name
from benethos_officina_server.domain.projects.listing import (
    Lists,
    WantedProjects,
    WantedThreads,
)
from benethos_officina_server.domain.projects.projects import UnknownProjectError
from benethos_officina_server.domain.projects.threads import UnknownThreadError
from benethos_officina_server.web.answers import (
    found_sent,
    project_list_sent,
    step_page_sent,
    thread_page_sent,
)
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.refusals import UNKNOWN_PROJECT, unknown_project


def add_list_routes(app: FastAPI, lists: Lists) -> None:
    """Add the requests that read a list with filters."""

    @app.get("/api/overview/projects")
    async def list_standing_projects(
        by: By,
        state: ProjectFilter | None = None,
        text: Annotated[Name, Query()] = "",
    ) -> ProjectList:
        """List projects with how each one stands, in the order of their names.

        Without `state` the archive is left out. `text` is a part of the name or of
        the description. A project needs a person when something there waits for the
        user who asks.
        """
        wanted = WantedProjects(state=state, text=text.strip())
        return project_list_sent(await lists.projects(wanted, by=by), by)

    @app.get("/api/search")
    async def search(
        by: By, text: Annotated[Name, Query()], most: HitsInGroup = 10
    ) -> Found:
        """Search projects by name and description, threads and chats by title.

        Only what the reader has access to is found. `most` is how many hits a group
        holds at most. An empty text finds nothing.
        """
        return found_sent(await lists.search(text.strip(), most, by=by))

    @app.get(
        "/api/projects/{project_id}/threads/page",
        responses={404: {"description": "Unknown project or thread"}},
    )
    async def page_threads(
        by: By,
        project_id: UUID,
        state: ThreadFilter | None = None,
        opened_by: Opener | None = None,
        title: Annotated[Name, Query()] = "",
        after: UUID | None = None,
        most: ThreadsInPage = 20,
    ) -> ThreadPage:
        """List threads of a project without its console, the newest first.

        `title` is a part of the title. `after` is the id of the last thread that the
        reader has. The threads that were opened before it follow. With `waiting` they
        are those in which something waits for the user who asks.
        """
        wanted = WantedThreads(state=state, opened_by=opened_by, title=title.strip())
        try:
            page = await lists.threads(
                project_id, wanted, after=after, most=most, by=by
            )
        except UnknownProjectError:
            raise unknown_project() from None
        except UnknownThreadError:
            raise HTTPException(
                404, "The project has no thread with this id."
            ) from None
        return thread_page_sent(page)

    @app.get("/api/projects/{project_id}/changes", responses=UNKNOWN_PROJECT)
    async def page_project_changes(
        project_id: UUID,
        after: Annotated[int | None, Query(ge=1, le=MAX_NUMBER)] = None,
        most: StepsInPage = 20,
    ) -> ProjectStepPage:
        """List what persons did with a project itself, the newest first.

        What they did in its threads and in its memory stands there. `after` is the
        number of the last one that the reader has. Those that are older follow.
        """
        try:
            page = await lists.steps(project_id, after=after, most=most)
        except UnknownProjectError:
            raise unknown_project() from None
        return step_page_sent(page)
