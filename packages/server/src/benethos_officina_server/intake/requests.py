"""Answer the requests of the workers."""

from __future__ import annotations

import logging
from collections.abc import Awaitable, Callable
from traceback import walk_tb

from nats.aio.client import Client
from nats.aio.msg import Msg
from pydantic import BaseModel

from benethos_officina_common.messages import (
    ContractError,
    Refused,
    from_bytes,
    to_bytes,
)
from benethos_officina_common.messaging import subjects
from benethos_officina_common.messaging.beginnings import BeginAnew
from benethos_officina_common.messaging.console import AskConsole
from benethos_officina_common.messaging.credentials import AskCredential
from benethos_officina_common.messaging.files import (
    ListFiles,
    ReadPart,
    ReportFile,
    SavePart,
)
from benethos_officina_common.messaging.giving_back import GiveTurnBack
from benethos_officina_common.messaging.memory import AskMemory
from benethos_officina_common.messaging.packs import (
    BeginPack,
    PackFailed,
    SavePackPart,
)
from benethos_officina_common.messaging.skills import LoadSkill, ReadSkillPart
from benethos_officina_common.messaging.tree import AskVerdict, SendMessage, SpawnAgent
from benethos_officina_common.messaging.turns import (
    AddStep,
    BeginTurn,
    BroughtIn,
    CopyClosed,
    FindPage,
    ReadSteps,
    StartFound,
)
from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.projects.credentials import Credentials
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.tree import Tree
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.skills import SkillsOfAgents
from benethos_officina_server.domain.turns.turns import Turns

# Servers with the same group share the requests. One of them answers each.
_GROUP = "server"

_log = logging.getLogger(__name__)


async def answer_requests(
    client: Client,
    prefix: str,
    turns: Turns,
    closing: Closing,
    results: Results,
    tree: Tree,
    messages: Messages,
    verdicts: Verdicts,
    console: Console,
    memory: Memory,
    credentials: Credentials,
    files: Files,
    skills: SkillsOfAgents,
    packs: RepositoryPacks,
) -> None:
    """Answer each request of a worker until the connection closes."""
    await _answer_each(client, subjects.begin_turn(prefix), BeginTurn, turns.begin)
    await _answer_each(
        client, subjects.give_turn_back(prefix), GiveTurnBack, turns.give_back
    )
    await _answer_each(client, subjects.copy_closed(prefix), CopyClosed, closing.closed)
    await _answer_each(
        client, subjects.brought_in(prefix), BroughtIn, results.brought_in
    )
    await _answer_each(
        client, subjects.start_found(prefix), StartFound, turns.start_found
    )
    await _answer_each(client, subjects.add_step(prefix), AddStep, turns.add_step)
    await _answer_each(client, subjects.read_steps(prefix), ReadSteps, turns.read_steps)
    await _answer_each(client, subjects.begin_anew(prefix), BeginAnew, turns.begin_anew)
    await _answer_each(client, subjects.find_page(prefix), FindPage, turns.find_page)
    await _answer_each(client, subjects.spawn_agent(prefix), SpawnAgent, tree.spawn)
    await _answer_each(
        client, subjects.send_message(prefix), SendMessage, messages.send
    )
    await _answer_each(client, subjects.ask_verdict(prefix), AskVerdict, verdicts.ask)
    await _answer_each(client, subjects.ask_console(prefix), AskConsole, console.ask)
    await _answer_each(client, subjects.ask_memory(prefix), AskMemory, memory.ask)
    await _answer_each(
        client, subjects.ask_credential(prefix), AskCredential, credentials.ask
    )
    await _answer_each(client, subjects.save_file(prefix), SavePart, files.save_part)
    await _answer_each(
        client, subjects.report_file(prefix), ReportFile, files.report_file
    )
    await _answer_each(client, subjects.list_files(prefix), ListFiles, files.list_files)
    await _answer_each(client, subjects.read_file(prefix), ReadPart, files.read_part)
    await _answer_each(client, subjects.load_skill(prefix), LoadSkill, skills.load)
    await _answer_each(
        client, subjects.read_skill(prefix), ReadSkillPart, skills.read_part
    )
    await _answer_each(client, subjects.begin_pack(prefix), BeginPack, packs.begin)
    await _answer_each(
        client, subjects.save_pack(prefix), SavePackPart, packs.save_part
    )
    await _answer_each(client, subjects.pack_failed(prefix), PackFailed, packs.failed)
    # The subscriptions are known to NATS after the second round trip. The
    # client can send the first one before them.
    await client.flush()
    await client.flush()


async def _answer_each[Request: BaseModel](
    client: Client,
    subject: str,
    kind: type[Request],
    answer_to: Callable[[Request], Awaitable[BaseModel]],
) -> None:
    async def answer(message: Msg) -> None:
        # NATS lets the server reply to any subject that a request names,
        # but for those of JetStream. A worker must not reach the events or
        # the inbox of the server that way.
        if not message.reply.startswith("_INBOX."):
            _log.warning("A request names no inbox for the reply and is dropped.")
            return
        try:
            request = from_bytes(kind, message.data)
        except ContractError:
            refused = Refused(reason="The request does not follow the contract.")
            await client.publish(message.reply, to_bytes(refused))
            return
        try:
            data = to_bytes(await answer_to(request))
        except Exception as error:
            # The worker gets no answer and asks again.
            _log.error(
                "A request was not answered: %s, %s in %s",
                kind.__name__,
                type(error).__name__,
                _place_of(error),
            )
            return
        await client.publish(message.reply, data)

    await client.subscribe(subject, queue=_GROUP, cb=answer)


def _place_of(error: Exception) -> str:
    """Name the module and the line of this project where an error came through last.

    Never its text, since that can hold data.
    """
    place = "no module of this project"
    for frame, line in walk_tb(error.__traceback__):
        module = frame.f_globals.get("__name__", "")
        if module.startswith("benethos_officina_"):
            place = f"{module}, line {line}"
    return place
