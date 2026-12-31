"""Ask the server and report to it."""

from __future__ import annotations

import asyncio
from collections.abc import Awaitable, Callable
from contextlib import suppress
from typing import Final

from nats.aio.client import Client
from nats.errors import Error as NatsError
from nats.errors import NoRespondersError
from nats.js.errors import (
    APIError,
    NoStreamResponseError,
    ServiceUnavailableError,
)
from pydantic import BaseModel, TypeAdapter

from benethos_officina_common.messages import (
    ContractError,
    Refused,
    TurnOver,
    answer_from_bytes,
    to_bytes,
)
from benethos_officina_common.messaging import subjects
from benethos_officina_common.messaging.beginnings import (
    BEGIN_ANEW_ANSWER,
    BeginAnew,
    NewBeginning,
)
from benethos_officina_common.messaging.console import CONSOLE_ANSWER, AskConsole, Done
from benethos_officina_common.messaging.credentials import (
    CREDENTIAL_ANSWER,
    AskCredential,
    CredentialGiven,
)
from benethos_officina_common.messaging.events import ID_HEADER, Event, event_to_bytes
from benethos_officina_common.messaging.files import (
    LIST_ANSWER,
    READ_ANSWER,
    REPORT_ANSWER,
    SAVE_ANSWER,
    FileSaved,
    FilesListed,
    ListFiles,
    Outdated,
    PartKept,
    PartRead,
    ReadPart,
    ReportFile,
    SavePart,
)
from benethos_officina_common.messaging.giving_back import (
    GIVE_TURN_BACK_ANSWER,
    GiveTurnBack,
)
from benethos_officina_common.messaging.memory import AskMemory
from benethos_officina_common.messaging.packs import (
    PACK_ANSWER,
    BeginPack,
    PackFailed,
    PackNoted,
    SavePackPart,
)
from benethos_officina_common.messaging.signs import RequestSign, WorkerSign
from benethos_officina_common.messaging.skills import (
    LOAD_SKILL_ANSWER,
    READ_SKILL_ANSWER,
    LoadSkill,
    ReadSkillPart,
    SkillLoaded,
    SkillPartRead,
)
from benethos_officina_common.messaging.tree import (
    TREE_ANSWER,
    Accepted,
    AskVerdict,
    NotAllowed,
    SendMessage,
    SpawnAgent,
    TreeCall,
)
from benethos_officina_common.messaging.turns import (
    ADD_STEP_ANSWER,
    BEGIN_TURN_ANSWER,
    BROUGHT_IN_ANSWER,
    COPY_CLOSED_ANSWER,
    FIND_PAGE_ANSWER,
    READ_STEPS_ANSWER,
    START_FOUND_ANSWER,
    AddStep,
    BeginTurn,
    Briefing,
    BroughtIn,
    CopyClosed,
    FindPage,
    NothingToDo,
    ReadSteps,
    StartFound,
    StepsPage,
    StepStored,
)
from benethos_officina_worker.connection.errors import ServerAwayError, broken
from benethos_officina_worker.shared.errors import ServerConnectionError, TurnOverError

# The waits between two attempts, in seconds.
_FIRST_WAIT = 0.1
_LONGEST_WAIT = 2.0


OfPack = BeginPack | SavePackPart | PackFailed
_OF_PACKS: Final[dict[type[OfPack], Callable[[str], str]]] = {
    BeginPack: subjects.begin_pack,
    SavePackPart: subjects.save_pack,
    PackFailed: subjects.pack_failed,
}


class Requests:
    """What a worker asks of the server and reports to it.

    What the server is asked is asked again for ``patience`` seconds while it
    does not answer. Every request and every event is safe to repeat.
    """

    def __init__(
        self, client: Client, prefix: str, *, timeout: float, patience: float
    ) -> None:
        self._client = client
        self._prefix = prefix
        self._timeout = timeout
        self._patience = patience

    async def begin_turn(self, request: BeginTurn) -> Briefing | NothingToDo:
        subject = subjects.begin_turn(self._prefix)
        return _accepted(await self._ask(subject, request, BEGIN_TURN_ANSWER))

    async def give_turn_back(self, request: GiveTurnBack) -> bool:
        """End a turn before its end. Return whether it is over.

        It is not while the server has not read the last event that the request names.
        """
        subject = subjects.give_turn_back(self._prefix)
        answer = _accepted(await self._ask(subject, request, GIVE_TURN_BACK_ANSWER))
        return isinstance(answer, TurnOver)

    async def copy_closed(self, request: CopyClosed) -> None:
        """Say what became of a copy that the server asked to close."""
        subject = subjects.copy_closed(self._prefix)
        _accepted(await self._ask(subject, request, COPY_CLOSED_ANSWER))

    async def brought_in(self, request: BroughtIn) -> None:
        """Say what became of a confirmed result."""
        subject = subjects.brought_in(self._prefix)
        _accepted(await self._ask(subject, request, BROUGHT_IN_ANSWER))

    async def tell_of_pack(self, request: OfPack) -> bool:
        """Say how far a pack is, or hand over a part. Return whether it is wanted."""
        subject = _OF_PACKS[type(request)](self._prefix)
        answer = _accepted(await self._ask(subject, request, PACK_ANSWER))
        return isinstance(answer, PackNoted)

    async def add_step(self, request: AddStep) -> StepStored:
        """Store a step, or raise ``TurnOverError``.

        Return what persons want from the agent and no step holds yet.
        """
        subject = subjects.add_step(self._prefix)
        answer = _accepted(await self._ask(subject, request, ADD_STEP_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def begin_anew(self, request: BeginAnew) -> NewBeginning:
        """Ask what an agent begins with now, or raise ``TurnOverError``."""
        subject = subjects.begin_anew(self._prefix)
        answer = _accepted(await self._ask(subject, request, BEGIN_ANEW_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def start_found(self, request: StartFound) -> str:
        """Say where a run starts and return the commit that the server keeps.

        Raise ``TurnOverError``.
        """
        subject = subjects.start_found(self._prefix)
        answer = _accepted(await self._ask(subject, request, START_FOUND_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer.commit

    async def read_steps(self, request: ReadSteps) -> StepsPage:
        subject = subjects.read_steps(self._prefix)
        return _accepted(await self._ask(subject, request, READ_STEPS_ANSWER))

    async def find_page(self, request: FindPage) -> bool:
        """Ask whether a search of the run found a page, or raise ``TurnOverError``."""
        subject = subjects.find_page(self._prefix)
        answer = _accepted(await self._ask(subject, request, FIND_PAGE_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer.found

    async def ask_credential(
        self, request: AskCredential
    ) -> CredentialGiven | NotAllowed:
        """Ask for the credential of a remote, or raise ``TurnOverError``."""
        subject = subjects.ask_credential(self._prefix)
        answer = _accepted(await self._ask(subject, request, CREDENTIAL_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def save_part(
        self, request: SavePart
    ) -> PartKept | FileSaved | Outdated | NotAllowed:
        """Hand over a part of a file, or raise ``TurnOverError``."""
        subject = subjects.save_file(self._prefix)
        answer = _accepted(await self._ask(subject, request, SAVE_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def list_files(self, request: ListFiles) -> FilesListed | NotAllowed:
        """Ask for the files of the project, or raise ``TurnOverError``."""
        subject = subjects.list_files(self._prefix)
        answer = _accepted(await self._ask(subject, request, LIST_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def read_part(self, request: ReadPart) -> PartRead | NotAllowed:
        """Ask for a part of a file, or raise ``TurnOverError``."""
        subject = subjects.read_file(self._prefix)
        answer = _accepted(await self._ask(subject, request, READ_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def load_skill(self, request: LoadSkill) -> SkillLoaded | NotAllowed:
        """Ask for a skill, or raise ``TurnOverError``."""
        subject = subjects.load_skill(self._prefix)
        answer = _accepted(await self._ask(subject, request, LOAD_SKILL_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def read_skill(self, request: ReadSkillPart) -> SkillPartRead | NotAllowed:
        """Ask for a part of a file of a skill, or raise ``TurnOverError``."""
        subject = subjects.read_skill(self._prefix)
        answer = _accepted(await self._ask(subject, request, READ_SKILL_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def report_file(self, request: ReportFile) -> FileSaved | NotAllowed:
        """Say which file was saved on the disk, or raise ``TurnOverError``."""
        subject = subjects.report_file(self._prefix)
        answer = _accepted(await self._ask(subject, request, REPORT_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def spawn_agent(self, request: SpawnAgent) -> Accepted | NotAllowed:
        """Ask for a child of an agent, or raise ``TurnOverError``."""
        return await self._call(subjects.spawn_agent(self._prefix), request)

    async def send_message(self, request: SendMessage) -> Accepted | NotAllowed:
        """Send a message to another agent, or raise ``TurnOverError``."""
        return await self._call(subjects.send_message(self._prefix), request)

    async def ask_verdict(self, request: AskVerdict) -> Accepted | NotAllowed:
        """Let a person decide on a command, or raise ``TurnOverError``."""
        return await self._call(subjects.ask_verdict(self._prefix), request)

    async def ask_console(self, request: AskConsole) -> Done | NotAllowed:
        """Ask what a coordinator may ask, or raise ``TurnOverError``."""
        return await self._at_once(subjects.ask_console(self._prefix), request)

    async def ask_memory(self, request: AskMemory) -> Done | NotAllowed:
        """Ask something of the memory, or raise ``TurnOverError``."""
        return await self._at_once(subjects.ask_memory(self._prefix), request)

    async def _at_once(self, subject: str, request: TreeCall) -> Done | NotAllowed:
        answer = _accepted(await self._ask(subject, request, CONSOLE_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def _call(self, subject: str, request: TreeCall) -> Accepted | NotAllowed:
        answer = _accepted(await self._ask(subject, request, TREE_ANSWER))
        if isinstance(answer, TurnOver):
            raise TurnOverError
        return answer

    async def report(self, event: Event) -> None:
        """Hand an event to JetStream and wait until it is stored.

        The message carries the id of the event. An event that is reported
        again is stored once.
        """

        subject = subjects.events_of_agent(event.run_id, event.agent_id, self._prefix)

        async def attempt() -> None:
            try:
                await self._client.jetstream().publish(
                    subject,
                    event_to_bytes(event),
                    timeout=self._timeout,
                    headers={ID_HEADER: str(event.id)},
                )
            except NoStreamResponseError:
                raise ServerAwayError("No stream stores the event.") from None
            except ServiceUnavailableError:
                # It is full until the server has read some of it.
                raise ServerAwayError("The stream takes no event now.") from None
            except APIError:
                raise ServerConnectionError("The stream refused the event.") from None
            except TimeoutError:
                raise ServerAwayError(
                    "The stream did not confirm the event in time."
                ) from None
            except NatsError as error:
                raise broken(error) from None

        await self._patiently(attempt)

    async def show_sign(self, sign: RequestSign) -> None:
        """Send a sign once. One that is lost is missed by nobody."""
        with suppress(NatsError):
            await self._client.publish(subjects.show_sign(self._prefix), to_bytes(sign))

    async def send_worker_sign(self, sign: WorkerSign) -> None:
        """Say once that the worker is there."""
        with suppress(NatsError):
            subject = subjects.show_worker(self._prefix)
            await self._client.publish(subject, to_bytes(sign))

    async def _ask[Answer](
        self, subject: str, request: BaseModel, form: TypeAdapter[Answer]
    ) -> Answer:
        async def attempt() -> Answer:
            try:
                message = await self._client.request(
                    subject, to_bytes(request), timeout=self._timeout
                )
                return answer_from_bytes(form, message.data)
            except NoRespondersError:
                raise ServerAwayError("No server answers the request.") from None
            except TimeoutError:
                raise ServerAwayError("The server did not answer in time.") from None
            except ContractError:
                raise ServerConnectionError(
                    "The answer of the server is not valid."
                ) from None
            except NatsError as error:
                raise broken(error) from None

        return await self._patiently(attempt)

    async def _patiently[Result](
        self, attempt: Callable[[], Awaitable[Result]]
    ) -> Result:
        """Try again while the server is away, until the patience ends."""
        loop = asyncio.get_running_loop()
        end = loop.time() + self._patience
        wait = _FIRST_WAIT
        while True:
            try:
                return await attempt()
            except ServerAwayError:
                if loop.time() + wait > end:
                    raise
            await asyncio.sleep(wait)
            wait = min(wait * 2, _LONGEST_WAIT)


def _accepted[Answer](answer: Answer | Refused) -> Answer:
    if isinstance(answer, Refused):
        raise ServerConnectionError(f"The server refused: {answer.reason}")
    return answer
