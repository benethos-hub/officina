"""What a person can do with a run: stop it, answer and decide."""

from __future__ import annotations

from collections.abc import Iterator
from contextlib import contextmanager
from uuid import UUID

from fastapi import Depends, FastAPI, HTTPException

from benethos_officina_common.api import (
    Answer,
    NewCompaction,
    NewMessage,
    Run,
    Verdict,
)
from benethos_officina_common.messaging.tree import Answer as AnswerToAgent
from benethos_officina_server.domain.copies import NoWorkplaceAboveError
from benethos_officina_server.domain.runs.first_agents import UnknownTypeError
from benethos_officina_server.domain.runs.reading import Reader, UnknownRunError
from benethos_officina_server.domain.runs.runs import NotWaitingError, Runs
from benethos_officina_server.domain.tree.messages import (
    MessageRefusedError,
    Messages,
    UnknownReceiverError,
)
from benethos_officina_server.domain.tree.pauses import NotPausedError, Pauses
from benethos_officina_server.domain.tree.verdicts import NoSuchCommandError, Verdicts
from benethos_officina_server.domain.tree.wishes import Wishes, WishRefusedError
from benethos_officina_server.web.answers import run_sent
from benethos_officina_server.web.asking import By
from benethos_officina_server.web.origin import refuse_other_sites
from benethos_officina_server.web.refusals import refuse_files


def add_action_routes(
    app: FastAPI,
    reader: Reader,
    runs: Runs,
    messages: Messages,
    verdicts: Verdicts,
    wishes: Wishes,
    pauses: Pauses,
) -> None:
    """Add the requests that change something."""

    @app.post(
        "/api/runs/{run_id}/stop",
        dependencies=[Depends(refuse_other_sites)],
        responses={404: {"description": "Unknown run"}},
    )
    async def stop_run(run_id: UUID, by: By) -> Run:
        """Stop a run. One that has ended stays as it is."""
        try:
            await runs.stop(run_id, by=by)
        except UnknownRunError:
            raise HTTPException(404, "There is no run with this id.") from None
        return run_sent(await reader.run(run_id, by=by))

    @app.post(
        "/api/runs/{run_id}/take-out",
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown run"},
            409: {"description": "The run does not wait"},
        },
    )
    async def take_run_out(run_id: UUID, by: By) -> Run:
        """Take a run that waits out of the line of its thread."""
        try:
            await runs.take_out(run_id, by=by)
        except UnknownRunError:
            raise HTTPException(404, "There is no run with this id.") from None
        except NotWaitingError:
            raise HTTPException(409, "The run does not wait any more.") from None
        return run_sent(await reader.run(run_id, by=by))

    _add_routes_to_agents(app, messages, verdicts)
    _add_routes_to_histories(app, wishes)
    _add_route_to_pauses(app, pauses)


@contextmanager
def refuse_unknown_type() -> Iterator[None]:
    """Refuse a run whose first agent cannot have the type that was named."""
    try:
        yield
    except UnknownTypeError:
        raise HTTPException(422, "There is no such agent type.") from None
    except NoWorkplaceAboveError:
        raise HTTPException(
            422, "An agent of this type works in the workplace of its parent."
        ) from None


def _add_routes_to_agents(app: FastAPI, messages: Messages, verdicts: Verdicts) -> None:
    @app.post(
        "/api/agents/{agent_id}/answer",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown agent"},
            409: {"description": "No question waits, or a file cannot go along"},
        },
    )
    async def answer_agent(agent_id: UUID, answer: Answer, by: By) -> None:
        to_agent = AnswerToAgent(to=agent_id, text=answer.answer)
        try:
            with refuse_files():
                await messages.send_as_person(to_agent, answer.attachments, by=by)
        except UnknownReceiverError:
            raise HTTPException(404, "There is no agent with this id.") from None
        except MessageRefusedError:
            raise HTTPException(
                409, "The agent has no question that waits for a person."
            ) from None

    @app.post(
        "/api/agents/{agent_id}/messages",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown agent"},
            409: {
                "description": "The agent takes no message, or a file cannot go along"
            },
        },
    )
    async def write_to_agent(agent_id: UUID, message: NewMessage, by: By) -> None:
        """Give an agent a message. It takes it before its next request."""
        try:
            with refuse_files():
                await messages.write(agent_id, message.text, message.attachments, by=by)
        except UnknownReceiverError:
            raise HTTPException(404, "There is no agent with this id.") from None
        except MessageRefusedError as refused:
            raise HTTPException(409, str(refused)) from None

    @app.post(
        "/api/agents/{agent_id}/verdict",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown agent"},
            409: {"description": "No such command waits for a person"},
        },
    )
    async def decide_on_command(agent_id: UUID, verdict: Verdict, by: By) -> None:
        """Allow or refuse a command that waits."""
        try:
            await verdicts.decide(
                agent_id,
                verdict.step,
                verdict.call_id,
                allowed=verdict.verdict == "allow",
                by=by,
            )
        except UnknownReceiverError:
            raise HTTPException(404, "There is no agent with this id.") from None
        except NoSuchCommandError:
            raise HTTPException(
                409, "No such command waits for a person any more."
            ) from None


def _add_routes_to_histories(app: FastAPI, wishes: Wishes) -> None:
    @app.post(
        "/api/agents/{agent_id}/compaction",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown agent"},
            409: {"description": "There is nothing to compact"},
        },
    )
    async def compact_history(agent_id: UUID, wish: NewCompaction, by: By) -> None:
        """Ask an agent to compact its history before its next request.

        A second wish takes the place of the first. It wakes no agent that waits.
        """
        with _refuse_wish():
            await wishes.ask(agent_id, wish.keep, by=by)

    @app.delete(
        "/api/agents/{agent_id}/compaction",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown agent"},
            409: {"description": "No wish waits, or the agent has begun with it"},
        },
    )
    async def take_compaction_back(agent_id: UUID, by: By) -> None:
        """Take a wish back that the agent has not begun with."""
        with _refuse_wish():
            await wishes.take_back(agent_id, by=by)


def _add_route_to_pauses(app: FastAPI, pauses: Pauses) -> None:
    @app.post(
        "/api/agents/{agent_id}/go-on",
        status_code=204,
        dependencies=[Depends(refuse_other_sites)],
        responses={
            404: {"description": "Unknown agent"},
            409: {"description": "The agent is not paused"},
        },
    )
    async def end_pause(agent_id: UUID, by: By) -> None:
        """Let a paused agent go on now and not only at its time."""
        try:
            await pauses.go_on(agent_id, by=by)
        except UnknownReceiverError:
            raise HTTPException(404, "There is no agent with this id.") from None
        except NotPausedError:
            raise HTTPException(409, "The agent is not paused any more.") from None


@contextmanager
def _refuse_wish() -> Iterator[None]:
    try:
        yield
    except UnknownReceiverError:
        raise HTTPException(404, "There is no agent with this id.") from None
    except WishRefusedError as error:
        raise HTTPException(409, str(error)) from None
