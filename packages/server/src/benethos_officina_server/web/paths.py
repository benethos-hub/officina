"""What each path of the server needs of the one who asks.

A new path is entered here, with its method and as its route names it. ``LIVE`` is the
method of a live connection. ``tests/test_paths.py`` finds a path that is missing.
"""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from typing import Final

from benethos_officina_server.domain.rights import Right


@dataclass(frozen=True)
class Needs:
    """The right that a path needs, and whether a program with a token reaches it."""

    right: Right
    token: bool = True


_NOTHING = Needs(Right.NOTHING)
_SIGN_IN = Needs(Right.SIGN_IN)
_READ = Needs(Right.READ)
_OPERATE = Needs(Right.OPERATE)
_OWN = Needs(Right.OWN)
# What makes a way in, or tells of one, and what changes all projects at once.
_IN_PERSON = Needs(Right.SIGN_IN, token=False)
_READ_IN_PERSON = Needs(Right.READ, token=False)
_OWN_IN_PERSON = Needs(Right.OWN, token=False)
_ADMINISTER = Needs(Right.ADMINISTER, token=False)

PATHS: Final[Mapping[str, Needs]] = {
    # The sign-in.
    "GET /api/session": _NOTHING,
    "POST /api/session": _NOTHING,
    "DELETE /api/session": _NOTHING,
    "POST /api/session/second-factor": _NOTHING,
    "POST /api/session/second-factor/passkey": _NOTHING,
    # The own user. A program learns whose token it has.
    "GET /api/me": _SIGN_IN,
    "PATCH /api/me": _IN_PERSON,
    "PUT /api/me/password": _IN_PERSON,
    "GET /api/me/sessions": _IN_PERSON,
    "DELETE /api/me/sessions": _IN_PERSON,
    "DELETE /api/me/sessions/{session_id}": _IN_PERSON,
    "GET /api/me/sign-ins": _IN_PERSON,
    "GET /api/me/tokens": _IN_PERSON,
    "POST /api/me/tokens": _IN_PERSON,
    "DELETE /api/me/tokens/{token_id}": _IN_PERSON,
    "GET /api/me/second-factor": _IN_PERSON,
    "POST /api/me/second-factor/passkey": _IN_PERSON,
    "POST /api/me/second-factor/recovery-codes": _IN_PERSON,
    "POST /api/me/second-factor/apps/begin": _IN_PERSON,
    "POST /api/me/second-factor/apps": _IN_PERSON,
    "DELETE /api/me/second-factor/apps/{app_id}": _IN_PERSON,
    "POST /api/me/second-factor/devices/begin": _IN_PERSON,
    "POST /api/me/second-factor/devices": _IN_PERSON,
    "DELETE /api/me/second-factor/devices/{device_id}": _IN_PERSON,
    # Every user.
    "GET /api/users": _ADMINISTER,
    "GET /api/users/active": _IN_PERSON,
    "POST /api/users": _ADMINISTER,
    "PATCH /api/users/{user_id}": _ADMINISTER,
    "DELETE /api/users/{user_id}": _ADMINISTER,
    "POST /api/users/{user_id}/password": _ADMINISTER,
    "DELETE /api/users/{user_id}/sessions": _ADMINISTER,
    "DELETE /api/users/{user_id}/tokens": _ADMINISTER,
    "DELETE /api/users/{user_id}/second-factor": _ADMINISTER,
    "GET /api/sign-ins": _ADMINISTER,
    # The server itself, and the settings for all projects.
    "GET /api/openapi.json": _SIGN_IN,
    "GET /api/config": _SIGN_IN,
    "GET /api/state": _SIGN_IN,
    "GET /api/settings": _SIGN_IN,
    "PUT /api/settings": _ADMINISTER,
    # Lists over all projects and the own chats. Each shows what its reader sees.
    "GET /api/projects": _SIGN_IN,
    "GET /api/chats": _SIGN_IN,
    "GET /api/runs": _SIGN_IN,
    "GET /api/skills": _SIGN_IN,
    "GET /api/search": _SIGN_IN,
    "GET /api/overview/projects": _SIGN_IN,
    "GET /api/waiting": _SIGN_IN,
    "GET /api/waiting/lines": _SIGN_IN,
    "GET /api/waiting/results": _SIGN_IN,
    "GET /api/waiting/pauses": _SIGN_IN,
    "GET /api/waiting/points": _SIGN_IN,
    "LIVE /api/live/changes": _SIGN_IN,
    # It ends the pauses that the user could end one by one.
    "POST /api/agents/go-on": _SIGN_IN,
    # A new project, a new chat, and a file that waits for a text.
    "POST /api/projects": _SIGN_IN,
    "POST /api/chats": _SIGN_IN,
    "POST /api/files/{name}": _SIGN_IN,
    # A project.
    "GET /api/projects/{project_id}": _READ,
    "GET /api/projects/{project_id}/changes": _READ,
    "GET /api/projects/{project_id}/download": _READ,
    "PATCH /api/projects/{project_id}": _OWN,
    "POST /api/projects/{project_id}/archive": _OWN,
    "POST /api/projects/{project_id}/take-back": _OWN,
    "PUT /api/projects/{project_id}/owner": _OWN_IN_PERSON,
    "GET /api/projects/{project_id}/members": _READ_IN_PERSON,
    "PUT /api/projects/{project_id}/members/{user_id}": _OWN_IN_PERSON,
    "DELETE /api/projects/{project_id}/members/{user_id}": _OWN_IN_PERSON,
    "PUT /api/projects/{project_id}/credential": _OWN,
    "DELETE /api/projects/{project_id}/credential": _OWN,
    "POST /api/projects/{project_id}/links": _OWN,
    "PUT /api/projects/{project_id}/links/{name}": _OWN,
    "DELETE /api/projects/{project_id}/links/{name}": _OWN,
    # Its files.
    "GET /api/projects/{project_id}/files": _READ,
    "GET /api/projects/{project_id}/attachments": _READ,
    "GET /api/projects/{project_id}/results": _READ,
    "GET /api/projects/{project_id}/results/download": _READ,
    "GET /api/projects/{project_id}/files/{name}": _READ,
    "GET /api/projects/{project_id}/files/{name}/content": _READ,
    "POST /api/projects/{project_id}/files/{name}": _OWN,
    "DELETE /api/projects/{project_id}/files/{name}": _OWN,
    "GET /api/projects/{project_id}/removed-files": _READ,
    "POST /api/projects/{project_id}/removed-files/{removed_id}/bring-back": _OWN,
    "DELETE /api/projects/{project_id}/removed-files/{removed_id}": _OWN,
    # Its repository. Who reads it may have it packed for a download.
    "POST /api/projects/{project_id}/repository-pack": _READ,
    "GET /api/projects/{project_id}/repository-pack": _READ,
    "GET /api/projects/{project_id}/repository-pack/folder": _READ,
    "GET /api/projects/{project_id}/repository-pack/file": _READ,
    "GET /api/projects/{project_id}/repository-pack/content": _READ,
    # Its memory, and the notes of its coordinator.
    "GET /api/projects/{project_id}/points": _READ,
    "POST /api/projects/{project_id}/points": _OWN,
    "GET /api/projects/{project_id}/notes": _READ,
    "POST /api/projects/{project_id}/notes": _OWN,
    "GET /api/projects/{project_id}/memory/directory": _READ,
    "GET /api/projects/{project_id}/memory/archive": _READ,
    "POST /api/projects/{project_id}/memory/archive/clearing": _OWN,
    "GET /api/points/{number}": _READ,
    "PATCH /api/points/{number}": _OWN,
    "POST /api/points/{number}/decision": _OWN,
    "POST /api/points/{number}/take-back": _OWN,
    "POST /api/points/{number}/block": _OWN,
    "POST /api/points/{number}/use-again": _OWN,
    "POST /api/points/{number}/undo": _OWN,
    # Its threads and its console.
    "GET /api/projects/{project_id}/threads": _READ,
    "GET /api/projects/{project_id}/threads/page": _READ,
    "POST /api/projects/{project_id}/threads": _OPERATE,
    "POST /api/projects/{project_id}/console/fold": _OPERATE,
    "GET /api/threads/{thread_id}": _READ,
    "GET /api/threads/{thread_id}/points": _READ,
    "GET /api/threads/{thread_id}/runs": _READ,
    "POST /api/threads/{thread_id}/runs": _OPERATE,
    "POST /api/threads/{thread_id}/close": _OPERATE,
    "POST /api/threads/{thread_id}/reopen": _OPERATE,
    "POST /api/threads/{thread_id}/bring-in": _OPERATE,
    "POST /api/threads/{thread_id}/leave-result": _OPERATE,
    "POST /api/threads/{thread_id}/go-on": _OPERATE,
    # A chat.
    "GET /api/chats/{chat_id}": _READ,
    "POST /api/chats/{chat_id}/runs": _OPERATE,
    "PATCH /api/chats/{chat_id}": _OWN,
    "POST /api/chats/{chat_id}/move": _OWN,
    "GET /api/chats/{chat_id}/members": _READ_IN_PERSON,
    "PUT /api/chats/{chat_id}/members/{user_id}": _OWN_IN_PERSON,
    "DELETE /api/chats/{chat_id}/members/{user_id}": _OWN_IN_PERSON,
    # A run and its agents, in a project or in a chat.
    "GET /api/runs/{run_id}": _READ,
    "GET /api/runs/{run_id}/agents": _READ,
    "GET /api/runs/{run_id}/events": _READ,
    "GET /api/runs/{run_id}/points": _READ,
    "LIVE /api/live/runs/{run_id}": _READ,
    "POST /api/runs/{run_id}/stop": _OPERATE,
    "POST /api/runs/{run_id}/take-out": _OPERATE,
    "POST /api/agents/{agent_id}/answer": _OPERATE,
    "POST /api/agents/{agent_id}/messages": _OPERATE,
    "POST /api/agents/{agent_id}/compaction": _OPERATE,
    "DELETE /api/agents/{agent_id}/compaction": _OPERATE,
    "POST /api/agents/{agent_id}/go-on": _OPERATE,
    "POST /api/agents/{agent_id}/verdict": _OWN,
    # A file of a text. While it waits, only its sender has a right to it.
    "GET /api/files/{file_id}/content": _READ,
    "DELETE /api/files/{file_id}": _OWN,
}
