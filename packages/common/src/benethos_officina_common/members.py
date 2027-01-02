"""What the HTTP API takes and sends about who has access to a project or a chat."""

from __future__ import annotations

from datetime import datetime

from pydantic import BaseModel, ConfigDict

from benethos_officina_common.users import Access, NamedUser


class Member(BaseModel):
    """A user to whom the owner gave access."""

    user: NamedUser
    access: Access
    # Since when the user has access. It stays when the access changes.
    shared_at: datetime


class MemberList(BaseModel):
    """Who has access beside the owner, in the order of the names."""

    members: list[Member]


class GivenAccess(BaseModel):
    """What the owner gives to one user."""

    model_config = ConfigDict(extra="forbid")

    access: Access
