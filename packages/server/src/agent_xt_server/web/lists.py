"""The requests for lists that come in pages."""

from __future__ import annotations

from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, HTTPException, Query

from agent_xt_common.lists import Opener, ThreadPage, ThreadsInPage
from agent_xt_common.states import ThreadFilter
from agent_xt_common.texts import Name
from agent_xt_server.domain.projects.listing import Lists, WantedThreads
from agent_xt_server.domain.projects.projects import UnknownProjectError
from agent_xt_server.domain.projects.threads import UnknownThreadError
from agent_xt_server.web.answers import thread_page_sent
from agent_xt_server.web.projects import unknown_project


def add_list_routes(app: FastAPI, lists: Lists) -> None:
    """Add the requests that read a list in pages and with filters."""

    @app.get(
        "/api/projects/{project_id}/threads/page",
        responses={404: {"description": "Unknown project or thread"}},
    )
    async def page_threads(
        project_id: UUID,
        state: ThreadFilter | None = None,
        opened_by: Opener | None = None,
        title: Annotated[Name, Query()] = "",
        after: UUID | None = None,
        most: ThreadsInPage = 20,
    ) -> ThreadPage:
        """List threads of a project without its console, the newest first.

        `title` is a part of the title. `after` is the id of the last thread that the
        reader has. The threads that were opened before it follow.
        """
        wanted = WantedThreads(state=state, opened_by=opened_by, title=title.strip())
        try:
            page = await lists.threads(project_id, wanted, after=after, most=most)
        except UnknownProjectError:
            raise unknown_project() from None
        except UnknownThreadError:
            raise HTTPException(
                404, "The project has no thread with this id."
            ) from None
        return thread_page_sent(page)
