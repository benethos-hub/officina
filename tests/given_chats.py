"""A chat of a test with something behind every id, and what is answered about it."""

from __future__ import annotations

from typing import Any
from uuid import UUID, uuid4

from httpx import AsyncClient, Response

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.states import PointLevel
from benethos_officina_server.data.storage.database import Database
from benethos_officina_server.shared.memory import NewPoint
from benethos_officina_server.shared.runs import StoredCall
from benethos_officina_server.web.who_may import THINGS

# What is sent to each path about a chat or something of one, in an order in which each
# act still finds what it is about.
OF_A_CHAT: dict[str, Any] = {
    "GET /api/chats/{chat_id}": None,
    "PATCH /api/chats/{chat_id}": {"title": "Pumps"},
    "POST /api/chats/{chat_id}/runs": {"text": "Two"},
    "GET /api/chats/{chat_id}/members": None,
    "PUT /api/chats/{chat_id}/members/{user_id}": {"access": "read"},
    "DELETE /api/chats/{chat_id}/members/{user_id}": None,
    "GET /api/runs/{run_id}": None,
    "GET /api/runs/{run_id}/agents": None,
    "GET /api/runs/{run_id}/events": None,
    "GET /api/runs/{run_id}/points": None,
    "GET /api/files/{file_id}/content": None,
    "DELETE /api/files/{file_id}": None,
    "POST /api/agents/{agent_id}/messages": {"text": "Hurry."},
    "POST /api/agents/{agent_id}/verdict": {
        "step": 1,
        "call_id": "run",
        "verdict": "allow",
    },
    "POST /api/agents/{agent_id}/answer": {"answer": "Because."},
    "POST /api/agents/{agent_id}/compaction": {},
    "DELETE /api/agents/{agent_id}/compaction": None,
    "POST /api/agents/{agent_id}/go-on": None,
    "POST /api/runs/{run_id}/take-out": None,
    "POST /api/runs/{run_id}/stop": None,
    "POST /api/chats/{chat_id}/move": {"new_project": {"name": "pumps"}},
}
# What the owner is told of a file that went along already.
WENT_ALONG = "DELETE /api/files/{file_id}"


async def store_command(database: Database, agent_id: UUID) -> None:
    """Store a command on which a person decides. Its call has the id ``run``."""
    async with database.transaction() as data:
        await data.calls.add(
            StoredCall(
                agent_id=agent_id,
                step=1,
                call_id="run",
                child_id=None,
                outcome=None,
                result=None,
                command="make",
                reason="Not sure.",
            )
        )


async def chat_that_waits(
    page: AsyncClient, work: Any, database: Database
) -> dict[str, Any]:
    """Begin a chat with a file. Its agent asks a question and waits with a command.

    Return the ids that the paths name.
    """
    sent = await page.post("/api/files/plan.csv", content=b"1;2")
    assert sent.status_code == 201, sent.text
    file_id = sent.json()["id"]
    text = {"text": "Heat pumps", "attachments": [file_id]}
    begun = await page.post("/api/chats", json=text)
    assert begun.status_code == 201, begun.text
    (run,) = begun.json()["runs"]
    family = await work(UUID(run["id"]))
    await store_command(database, family.root)
    await family.ask(family.root)
    await family.wait("ask", "run")
    chat_id = begun.json()["id"]
    return {
        "chat_id": chat_id,
        # It is stored as a thread. For a request it is none, and no project.
        "thread_id": chat_id,
        "project_id": chat_id,
        "run_id": run["id"],
        "agent_id": family.root,
        "file_id": file_id,
        # What else some paths name.
        "name": "plan.csv",
        "removed_id": uuid4(),
        "user_id": uuid4(),
    }


async def point_in(chat: dict[str, Any], page: AsyncClient, database: Database) -> int:
    """Store a point of the agent of a chat, and return its number.

    No agent of a chat has a memory today. A point names a project, so the user of
    the page enters one.
    """
    project = await page.post("/api/projects", json={"name": "parking"})
    assert project.status_code == 201, project.text
    async with database.transaction() as data:
        return await data.points.add(
            NewPoint(
                level=PointLevel.AGENT,
                project_id=UUID(project.json()["id"]),
                thread_id=UUID(chat["chat_id"]),
                agent_id=chat["agent_id"],
                turn=1,
                kind=PointKind.FACT,
                text="A pump is loud.",
                found_by=chat["agent_id"],
            )
        )


def nowhere() -> dict[str, Any]:
    """Return ids that nothing has."""
    ids: dict[str, Any] = {name: uuid4() for name in THINGS}
    rest = {"name": "plan.csv", "removed_id": uuid4(), "user_id": uuid4()}
    return ids | rest | {"number": 10**12}


def told(answer: Response) -> tuple[int, str]:
    return answer.status_code, answer.text
