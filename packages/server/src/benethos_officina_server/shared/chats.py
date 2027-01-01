"""A chat as it is stored, and what a list says about the chats."""

from __future__ import annotations

from collections.abc import Mapping
from dataclasses import dataclass
from datetime import datetime
from uuid import UUID

from benethos_officina_common.states import ChatAge
from benethos_officina_server.shared.users import Named


@dataclass(frozen=True)
class Chat:
    """A talk of a person with one agent, without a project."""

    id: UUID
    title: str
    opened_at: datetime
    opened_by_user: Named | None = None
    # The user who alone sees it.
    private_to: UUID | None = None


@dataclass(frozen=True)
class ListedChat:
    """A chat with the time of the newest text of a person."""

    id: UUID
    title: str
    last_text_at: datetime


@dataclass(frozen=True, kw_only=True)
class WantedChats:
    """Which chats a list shows."""

    # When the day of the reader began. The filters count from there.
    day_began: datetime
    age: ChatAge | None = None
    # A part of the title.
    title: str = ""
    # The user who reads. Nobody else sees the chats of this user.
    by: UUID


@dataclass(frozen=True, kw_only=True)
class ChatPage:
    """Some of the chats."""

    chats: list[ListedChat]
    # Whether others follow that got their newest text earlier.
    older: bool
    by_age: Mapping[str, int]


@dataclass(frozen=True)
class ChatHit:
    """A chat that a search found."""

    id: UUID
    title: str


@dataclass(frozen=True)
class UsedTool:
    """A call of a tool that succeeded, with its arguments as the model wrote them."""

    tool: str
    arguments: str
