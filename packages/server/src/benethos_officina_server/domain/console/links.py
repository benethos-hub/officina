"""The coordinator changes the links of its project when a person asks for it."""

from __future__ import annotations

from collections.abc import Collection

from benethos_officina_common.forms_of_secrets import secret_in
from benethos_officina_common.messaging.console import AddLink, RemoveLink
from benethos_officina_common.messaging.links import MAX_LINKS
from benethos_officina_server.data.storage.database import Transaction
from benethos_officina_server.domain.console.outcome import NotDoneError, Outcome
from benethos_officina_server.domain.runs.person import Person
from benethos_officina_server.shared.projects import LinkFields, Project

LinkRequest = AddLink | RemoveLink

# The page of the console reads two things out of the answers: an earlier address, which
# stands alone in the last line, and the sentence on the network of the workers. Whoever
# changes them changes the page too.


async def do_with_links(
    data: Transaction, project: Project, person: Person, request: LinkRequest
) -> Outcome:
    """Add a link or remove one, or raise ``NotDoneError``."""
    if (why := person.why_not()) is not None:
        raise NotDoneError(why)
    # A person can change the project at the same time.
    locked = await data.projects.lock(project.id) or project
    links = {one["name"]: one for one in locked.links}
    match request:
        case AddLink():
            text = _add(links, person, request)
        case RemoveLink(name=name):
            if name not in links:
                raise NotDoneError(f"The project has no link {name}.")
            _refuse_unnamed(person, name)
            address = links.pop(name)["address"]
            text = f"The link {name} is removed. Its address was:\n{address}"
    await data.projects.change(project.id, {"links": list(links.values())})
    return Outcome(text, project_id=project.id)


def _add(links: dict[str, LinkFields], person: Person, asked: AddLink) -> str:
    before = links.get(asked.name)
    _refuse_wrong(links, before, person, asked)
    # Only a person lets a link lead into the network of the workers. The mark was given
    # to the old address.
    links[asked.name] = LinkFields(name=asked.name, address=asked.address, inside=False)
    if before is None:
        return (
            f"The link {asked.name} is added. The agents of the threads can read it"
            " now. One that works already does not know of it."
        )
    text = f"The link {asked.name} has a new address."
    if before["inside"]:
        text += (
            " It does not lead into the network of the workers any more. Only the"
            " person can allow that, in the web interface."
        )
    return f"{text} The old one was:\n{before['address']}"


def _refuse_unnamed(person: Person, name: str) -> None:
    """Refuse to take an address away that the owner did not name.

    With the owner alone in the run it is enough that the owner took part.
    """
    if person.others and (why := person.why_not_this("link", name)) is not None:
        raise NotDoneError(why)


def _refuse_wrong(
    links: Collection[str], before: LinkFields | None, person: Person, asked: AddLink
) -> None:
    if (found := secret_in(asked.address)) is not None:
        raise NotDoneError(
            f"The address seems to hold {found}. Every agent of the project reads it."
        )
    if before is not None and before["address"] == asked.address:
        raise NotDoneError(f"The link {asked.name} has this address already.")
    if not person.saw(asked.address):
        raise NotDoneError(
            f"{person.who} has not seen this address{person.where}. Ask with ask_above"
            " and name it."
        )
    if before is not None:
        _refuse_unnamed(person, asked.name)
    if before is None and len(links) >= MAX_LINKS:
        raise NotDoneError(
            f"The project has {MAX_LINKS} links, which is the limit. Ask the person"
            " which one can go."
        )
