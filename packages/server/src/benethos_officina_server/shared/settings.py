"""The settings of the server, read from environment variables.

The name of each variable is ``OFFICINA_SERVER_`` and the name of the field
in capital letters.
"""

from __future__ import annotations

from pathlib import Path
from typing import Annotated

from pydantic import AfterValidator, BeforeValidator, Field, SecretStr
from pydantic_settings import BaseSettings, NoDecode, SettingsConfigDict

from benethos_officina_common.messaging.memory import PointKind
from benethos_officina_common.messaging.subjects import DEFAULT_PREFIX, all_events
from benethos_officina_server.shared.memory import KINDS_IN_USE


def _in_parts(text: object) -> object:
    if isinstance(text, str):
        return tuple(part.strip() for part in text.split(",") if part.strip())
    return text


def _is_token(prefix: str) -> str:
    all_events(prefix)  # Refuses a prefix that is no token of a subject.
    return prefix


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
    subject_prefix: Annotated[str, AfterValidator(_is_token)] = DEFAULT_PREFIX
    # The folder with the files that describe the agent types.
    config_folder: Path = Path("config")
    # The stream of the events drops the oldest ones past these limits.
    stream_max_age_hours: Annotated[int, Field(ge=1)] = 7 * 24
    stream_max_bytes: Annotated[int, Field(ge=1024 * 1024)] = 1024 * 1024 * 1024
    # A worker that is silent about its task for this many seconds loses it.
    task_confirm_within: Annotated[float, Field(ge=1)] = 30.0
    # The most agents of one run, and the most levels of its tree.
    agents_per_run: Annotated[int, Field(ge=1)] = 20
    tree_depth: Annotated[int, Field(ge=1)] = 4
    # The most requests to a model in one turn of an agent.
    requests_per_turn: Annotated[int, Field(ge=1)] = 50
    # The most characters of the summary that a run of a console leaves of itself.
    summary_of_run: Annotated[int, Field(ge=200, le=4_000)] = 1_000
    # Past this many characters of these summaries together, the oldest are folded into
    # the summary of the conversation. It has a limit of its own.
    summaries_of_runs: Annotated[int, Field(ge=200, le=20_000)] = 6_000
    summary_of_conversation: Annotated[int, Field(ge=200, le=10_000)] = 4_000
    # The same for a chat. Past so many characters its oldest texts are folded into a
    # summary, which has at most so many. More of them would not fit into one message.
    texts_of_chat: Annotated[int, Field(ge=1_000, le=60_000)] = 60_000
    summary_of_chat: Annotated[int, Field(ge=200, le=10_000)] = 4_000
    # The most points that an agent marks in one turn, and the kinds that it can take,
    # with a comma between two.
    points_per_turn: Annotated[int, Field(ge=1, le=1_000)] = 20
    point_kinds: Annotated[
        tuple[PointKind, ...],
        NoDecode,
        BeforeValidator(_in_parts),
        Field(min_length=1),
    ] = KINDS_IN_USE
    # The file with the key that encrypts the credentials for remotes. Without it the
    # server stores none.
    credentials_key_file: Path | None = None
    # The hosts whose remotes are reached over plain HTTP, each with its port and with a
    # comma between two. It is for a Git server on this machine.
    remotes_without_tls: Annotated[
        tuple[str, ...], NoDecode, BeforeValidator(_in_parts)
    ] = ()
    # Whether every path of the API asks for a user. It is there while the sign-in is
    # built and goes away with that.
    sign_in_required: bool = False
    # A session ends so many hours after its last use, and so many after its begin.
    session_unused_hours: Annotated[int, Field(ge=1)] = 8
    session_hours: Annotated[int, Field(ge=1)] = 24
    host: str = "127.0.0.1"
    port: Annotated[int, Field(ge=1, le=65535)] = 8400
