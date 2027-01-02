"""Every path of the API is decided on: a token reaches it, or it does not.

A new path fails this test until it stands in one of the two lists. What makes a way
in, or tells of one, belongs in the second list, and so does what changes all projects
at once. ``web/paths.py`` says so of such a path too.
"""

from __future__ import annotations

import pytest
from fastapi.routing import APIRoute, APIWebSocketRoute
from httpx import AsyncClient
from starlette.routing import Route

from benethos_officina_server.domain.users.entrance import Entrance
from given_browsers import PASSWORD, first_sign_in

pytestmark = pytest.mark.nobody_signed_in
OWN = {"Origin": "http://127.0.0.1"}

REACHED = """
POST /api/agents/go-on
POST /api/agents/{agent_id}/answer
DELETE /api/agents/{agent_id}/compaction
POST /api/agents/{agent_id}/compaction
POST /api/agents/{agent_id}/go-on
POST /api/agents/{agent_id}/messages
POST /api/agents/{agent_id}/verdict
GET /api/chats
POST /api/chats
GET /api/chats/{chat_id}
PATCH /api/chats/{chat_id}
POST /api/chats/{chat_id}/move
POST /api/chats/{chat_id}/runs
GET /api/config
POST /api/files/{name}
DELETE /api/files/{file_id}
GET /api/files/{file_id}/content
GET /api/me
GET /api/openapi.json
GET /api/overview/projects
GET /api/points/{number}
PATCH /api/points/{number}
POST /api/points/{number}/block
POST /api/points/{number}/decision
POST /api/points/{number}/take-back
POST /api/points/{number}/undo
POST /api/points/{number}/use-again
GET /api/projects
POST /api/projects
GET /api/projects/{project_id}
PATCH /api/projects/{project_id}
POST /api/projects/{project_id}/archive
GET /api/projects/{project_id}/attachments
GET /api/projects/{project_id}/changes
POST /api/projects/{project_id}/console/fold
DELETE /api/projects/{project_id}/credential
PUT /api/projects/{project_id}/credential
GET /api/projects/{project_id}/download
GET /api/projects/{project_id}/files
DELETE /api/projects/{project_id}/files/{name}
GET /api/projects/{project_id}/files/{name}
POST /api/projects/{project_id}/files/{name}
GET /api/projects/{project_id}/files/{name}/content
POST /api/projects/{project_id}/links
DELETE /api/projects/{project_id}/links/{name}
PUT /api/projects/{project_id}/links/{name}
GET /api/projects/{project_id}/memory/archive
POST /api/projects/{project_id}/memory/archive/clearing
GET /api/projects/{project_id}/memory/directory
GET /api/projects/{project_id}/notes
POST /api/projects/{project_id}/notes
GET /api/projects/{project_id}/points
POST /api/projects/{project_id}/points
GET /api/projects/{project_id}/removed-files
DELETE /api/projects/{project_id}/removed-files/{removed_id}
POST /api/projects/{project_id}/removed-files/{removed_id}/bring-back
GET /api/projects/{project_id}/repository-pack
POST /api/projects/{project_id}/repository-pack
GET /api/projects/{project_id}/repository-pack/content
GET /api/projects/{project_id}/repository-pack/file
GET /api/projects/{project_id}/repository-pack/folder
GET /api/projects/{project_id}/results
GET /api/projects/{project_id}/results/download
POST /api/projects/{project_id}/take-back
GET /api/projects/{project_id}/threads
POST /api/projects/{project_id}/threads
GET /api/projects/{project_id}/threads/page
GET /api/runs
GET /api/runs/{run_id}
GET /api/runs/{run_id}/agents
GET /api/runs/{run_id}/events
GET /api/runs/{run_id}/points
POST /api/runs/{run_id}/stop
POST /api/runs/{run_id}/take-out
GET /api/search
DELETE /api/session
GET /api/session
POST /api/session
POST /api/session/second-factor
POST /api/session/second-factor/passkey
GET /api/settings
GET /api/skills
GET /api/state
GET /api/threads/{thread_id}
POST /api/threads/{thread_id}/bring-in
POST /api/threads/{thread_id}/close
POST /api/threads/{thread_id}/go-on
POST /api/threads/{thread_id}/leave-result
GET /api/threads/{thread_id}/points
POST /api/threads/{thread_id}/reopen
GET /api/threads/{thread_id}/runs
POST /api/threads/{thread_id}/runs
GET /api/waiting
GET /api/waiting/lines
GET /api/waiting/pauses
GET /api/waiting/points
GET /api/waiting/results
"""

CLOSED = """
GET /api/chats/{chat_id}/members
DELETE /api/chats/{chat_id}/members/{user_id}
PUT /api/chats/{chat_id}/members/{user_id}
GET /api/projects/{project_id}/members
DELETE /api/projects/{project_id}/members/{user_id}
PUT /api/projects/{project_id}/members/{user_id}
PUT /api/projects/{project_id}/owner
PUT /api/settings
PATCH /api/me
PUT /api/me/password
GET /api/me/second-factor
POST /api/me/second-factor/apps
POST /api/me/second-factor/apps/begin
DELETE /api/me/second-factor/apps/{app_id}
POST /api/me/second-factor/devices
POST /api/me/second-factor/devices/begin
DELETE /api/me/second-factor/devices/{device_id}
POST /api/me/second-factor/passkey
POST /api/me/second-factor/recovery-codes
DELETE /api/me/sessions
GET /api/me/sessions
DELETE /api/me/sessions/{session_id}
GET /api/me/sign-ins
GET /api/me/tokens
POST /api/me/tokens
DELETE /api/me/tokens/{token_id}
GET /api/sign-ins
GET /api/users
GET /api/users/active
POST /api/users
DELETE /api/users/{user_id}
PATCH /api/users/{user_id}
POST /api/users/{user_id}/password
DELETE /api/users/{user_id}/second-factor
DELETE /api/users/{user_id}/sessions
DELETE /api/users/{user_id}/tokens
"""


async def _token(api: AsyncClient, entrance: Entrance) -> str:
    made = await entrance.users.create_administrator("Ada")
    await first_sign_in(api, "Ada", made.password, OWN)
    new = {"name": "a trial", "days": 1, "proof": {"password": PASSWORD}}
    answer = await api.post("/api/me/tokens", json=new, headers=OWN)
    api.cookies.clear()
    return str(answer.json()["value"])


async def test_every_path_is_decided_on(api: AsyncClient, entrance: Entrance) -> None:
    program = {"Authorization": f"Bearer {await _token(api, entrance)}"}
    reached, closed = set(), set()
    app = api._transport.app  # type: ignore[attr-defined]
    for route in app.routes:
        # A live connection tells what happens in the projects. A token reaches it.
        if isinstance(route, APIWebSocketRoute):
            continue
        assert isinstance(route, APIRoute | Route)
        path = route.path.replace("{", "").replace("}", "")
        for method in (route.methods or set()) - {"HEAD"}:
            answer = await api.request(method, path, headers=program)
            refused = "A token does not reach this." in answer.text
            assert answer.status_code == 403 or not refused
            (closed if refused else reached).add(f"{method} {route.path}")
    assert reached == set(REACHED.strip().splitlines())
    assert closed == set(CLOSED.strip().splitlines())
