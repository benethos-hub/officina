"""The links of a project: sources from outside that its agents read by name."""

from __future__ import annotations

from typing import Annotated, Final
from urllib.parse import urlsplit

from pydantic import AfterValidator, Field

from benethos_officina_common.messages import Message
from benethos_officina_common.texts import NewLinkName, PageAddress, RepositoryName

MAX_LINKS: Final = 20


def _of_a_page(address: str) -> str:
    try:
        parts = urlsplit(address)
        named = parts.hostname and parts.port != 0
    except ValueError:
        named = False
    if not named:
        raise ValueError("the address names no host")
    if parts.username is not None or parts.password is not None:
        raise ValueError("the address holds a name or a password")
    return address


# Neither a name nor a password may stand in it, since every agent reads it.
LinkAddress = Annotated[PageAddress, AfterValidator(_of_a_page)]


class ProjectLink(Message):
    """A link to a source from outside that the agents of a project read."""

    # One word. An agent gives it in place of an address.
    name: RepositoryName
    address: LinkAddress
    # Whether it may lead inside the network of the worker. A person alone says so.
    inside: bool = False


class NewLink(ProjectLink):
    """A link as a person names it. One that is stored is read as ``ProjectLink``."""

    name: NewLinkName


def _no_name_twice(links: tuple[ProjectLink, ...]) -> tuple[ProjectLink, ...]:
    if len({one.name for one in links}) < len(links):
        raise ValueError("two links have the same name")
    return links


ProjectLinks = Annotated[
    tuple[ProjectLink, ...], Field(max_length=MAX_LINKS), AfterValidator(_no_name_twice)
]
NewLinks = Annotated[
    tuple[NewLink, ...], Field(max_length=MAX_LINKS), AfterValidator(_no_name_twice)
]
