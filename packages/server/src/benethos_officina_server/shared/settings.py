"""The settings of the server, read from environment variables.

The name of each variable is ``OFFICINA_SERVER_`` and the name of the field
in capital letters.
"""

from __future__ import annotations

import ipaddress
import re
from pathlib import Path
from typing import Annotated, Self

from pydantic import AfterValidator, BeforeValidator, Field, SecretStr, model_validator
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.subjects import (
    DEFAULT_PREFIX,
    prefix_of_subjects,
)
from benethos_officina_common.messaging.turns import MAX_CHAT_SUMMARY
from benethos_officina_server.shared.memory import KINDS_IN_USE


def _in_parts(text: object) -> object:
    if isinstance(text, str):
        return tuple(part.strip() for part in text.split(",") if part.strip())
    return text


def _more_than_notes(kinds: tuple[PointKind, ...]) -> tuple[PointKind, ...]:
    if not set(kinds) - {PointKind.NOTE}:
        raise ValueError("name a kind that an agent can mark, and not note alone")
    return kinds


def _none_when_empty(text: object) -> object:
    return None if text == "" else text


_ADDRESS = re.compile(r"(https?)://([a-z0-9.-]+|\[[0-9a-f:]+\])(:[0-9]{1,5})?/?")


def _is_an_address(text: str) -> str:
    """Return the address as a browser names it in ``Origin``."""
    parts = _ADDRESS.fullmatch(text.lower())
    if parts is None:
        raise ValueError("write it like https://agents.example.org, without a path")
    scheme, name, port = parts.groups()
    if scheme == "http" and not is_own_machine(name):
        raise ValueError("only the page at a name of this machine goes without https")
    if port in (None, {"http": ":80", "https": ":443"}[scheme]):
        port = ""
    return f"{scheme}://{name}{port}"


def _are_networks(texts: tuple[str, ...]) -> tuple[str, ...]:
    for text in texts:
        # This refuses a name too. Nothing would match it.
        if ipaddress.ip_network(text).prefixlen == 0:
            raise ValueError("a network of all addresses names no proxy")
    return texts


def is_own_machine(name: str) -> bool:
    """Say whether only this machine reaches a name or an address."""
    if name == "localhost":
        return True
    try:
        return ipaddress.ip_address(name.strip("[]")).is_loopback
    except ValueError:
        return False


class Settings(BaseSettings):
    model_config = SettingsConfigDict(
        env_prefix="OFFICINA_SERVER_",
        frozen=True,
        # The text of an error would hold the values of other settings.
        hide_input_in_errors=True,
    )

    database_url: SecretStr
    nats_address: str
    nats_user: str
    nats_password: SecretStr
    subject_prefix: Annotated[str, AfterValidator(prefix_of_subjects)] = DEFAULT_PREFIX
    # The folder with the files that describe the agent types.
    config_folder: Path = Path("config")
    # The stream keeps each event until the server has read it. At this size it takes no
    # further one, and the workers wait.
    stream_max_bytes: Annotated[int, Field(ge=1024 * 1024)] = 1024 * 1024 * 1024
    # A worker that is silent about its task for this many seconds loses it.
    task_confirm_within: Annotated[float, Field(ge=1)] = 30.0
    # The most agents of one run, and the most levels of its tree.
    agents_per_run: Annotated[int, Field(ge=1)] = 20
    tree_depth: Annotated[int, Field(ge=1)] = 4
    # The most questions that an agent asks the one above it. Those to a person do not
    # count.
    questions_per_agent: Annotated[int, Field(ge=1)] = 10
    # The most requests to a model in one turn of an agent.
    requests_per_turn: Annotated[int, Field(ge=1)] = 50
    # An agent whose provider is away pauses and goes on by itself. After so many hours
    # without an answer it fails. With 0 it fails at once.
    pause_hours: Annotated[int, Field(ge=0)] = 24
    # The most characters of the summary that a run of a console leaves of itself.
    summary_of_run: Annotated[int, Field(ge=200, le=4_000)] = 1_000
    # Past this many characters of these summaries together, the oldest are folded into
    # the summary of the conversation. It has a limit of its own.
    summaries_of_runs: Annotated[int, Field(ge=200, le=20_000)] = 6_000
    summary_of_conversation: Annotated[int, Field(ge=200, le=10_000)] = 4_000
    # The same for a chat. Past so many characters its oldest texts are folded into a
    # summary, which has at most so many. More of them would not fit into one message.
    texts_of_chat: Annotated[int, Field(ge=1_000, le=60_000)] = 60_000
    # The record of a thread takes no more of it, see ``MAX_CHAT_SUMMARY``.
    summary_of_chat: Annotated[int, Field(ge=200, le=MAX_CHAT_SUMMARY)] = 4_000
    # The most points that an agent marks in one turn, and the kinds that it can take,
    # with a comma between two.
    points_per_turn: Annotated[int, Field(ge=1, le=1_000)] = 20
    point_kinds: Annotated[
        tuple[PointKind, ...],
        NoDecode,
        BeforeValidator(_in_parts),
        AfterValidator(_more_than_notes),
    ] = KINDS_IN_USE
    # The file with the key that encrypts the credentials for remotes. Without it the
    # server stores none.
    credentials_key_file: Path | None = None
    # The hosts whose remotes are reached over plain HTTP, each with its port and with a
    # comma between two. It is for a Git server on this machine.
    remotes_without_tls: Annotated[
        tuple[str, ...], NoDecode, BeforeValidator(_in_parts)
    ] = ()
    # A session ends so many hours after its last use, and so many after its begin.
    session_unused_hours: Annotated[int, Field(ge=1)] = 8
    session_hours: Annotated[int, Field(ge=1)] = 24
    host: str = "127.0.0.1"
    port: Annotated[int, Field(ge=1, le=65535)] = 8400
    # The folder with the built pages of the web interface. Without it the server
    # answers its API alone.
    pages_folder: Annotated[Path | None, BeforeValidator(_none_when_empty)] = None
    # What a person types to reach the page, when a proxy stands in front of it.
    public_address: Annotated[
        Annotated[str, AfterValidator(_is_an_address)] | None,
        BeforeValidator(_none_when_empty),
    ] = None
    # The addresses or networks of that proxy, with a comma between two. The server
    # believes them alone for whom they ask.
    proxies: Annotated[
        tuple[str, ...],
        NoDecode,
        BeforeValidator(_in_parts),
        AfterValidator(_are_networks),
    ] = ()

    @model_validator(mode="after")
    def _keeps_passwords_off_the_network(self) -> Self:
        """The server speaks no TLS itself. So somebody has to say who does."""
        if not is_own_machine(self.host) and self.public_address is None:
            raise ValueError(
                "OFFICINA_SERVER_HOST lets other machines in. Then"
                " OFFICINA_SERVER_PUBLIC_ADDRESS has to name the address of the page."
            )
        return self
