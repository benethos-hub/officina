"""Search the web and read its pages for one agent in one turn."""

from __future__ import annotations

from collections.abc import Awaitable, Callable, Collection

from pydantic_ai.exceptions import ToolFailed
from pydantic_ai.models import Model

from benethos_officina_common.messaging.events import WebSearched
from benethos_officina_common.messaging.links import ProjectLink
from benethos_officina_common.texts import is_page_address
from benethos_officina_worker.turns.reporting import Reporter, searched
from benethos_officina_worker.web.pages import Page, PageError, fetch, without_mark
from benethos_officina_worker.web.search import Searched, SearchError, search

# The most searches in one turn. A search costs about as much as a small run.
MAX_SEARCHES = 3
# The most pages that are fetched in one turn. Reading on in one is no new page.
MAX_READ = 5

# Says whether a search of the run found the page with an address.
FindPage = Callable[[str], Awaitable[bool]]
# Tells which links the project names at this moment.
FindLinks = Callable[[], Awaitable[Collection[ProjectLink]]]


async def _no_links() -> Collection[ProjectLink]:
    return ()


class WebOfAgent:
    """Searches with the model that the settings of the worker name.

    Without one it reads the links of the project alone. The links are asked for with
    every use, since a person can add and remove one.
    """

    def __init__(
        self,
        searcher: Model | None,
        reporter: Reporter,
        find: FindPage,
        find_links: FindLinks = _no_links,
    ) -> None:
        self._find_links = find_links
        self._searcher = searcher
        self._reporter = reporter
        self._find = find
        # What the searches of this turn found. The server hears of it a little later.
        self._found = set[str]()
        # By name and address, so that a link that leads elsewhere now is fetched anew.
        self._pages = dict[tuple[str, str], Page]()
        self._reads = 0
        self._searches = 0

    async def search(self, call_id: str, question: str) -> Searched:
        if self._searcher is None:
            raise ToolFailed(
                "This worker does not search the web. Do without it, or say that the"
                " task needs it."
            )
        if self._searches == MAX_SEARCHES:
            raise ToolFailed(
                f"You have searched {MAX_SEARCHES} times. More is not possible now."
                " Work with what you have, and say what stays open."
            )
        # Counted first, since several calls of one answer run at the same time.
        self._searches += 1
        failure = "It returned no page."
        try:
            result = await search(self._searcher, question)
        except SearchError as error:
            result, failure = Searched(), str(error)
        # Reported when it failed too. The question has left the system.
        await self._reporter.add(WebSearched, searched(call_id, question, result))
        if not result.found:
            raise ToolFailed(f"The search gave nothing. {failure}")
        self._found |= {without_mark(one.address) for one in result.found}
        return result

    async def read(self, address: str) -> Page:
        try:
            address = without_mark(address)
        except ValueError:
            raise ToolFailed("The address is not valid.") from None
        link = await self._link(address)
        key = ("", address) if link is None else (link.name, link.address)
        if key in self._pages:
            return self._pages[key]
        if link is None and not await self._is_known(address):
            raise ToolFailed(
                "No search of this run returned a page with this address, and it is no"
                " name of a link of the project. Only such a page can be read. Write"
                " the address as the search gave it, or the name of a link."
            )
        if self._reads == MAX_READ:
            raise ToolFailed(
                f"You have read {MAX_READ} pages. More is not possible now. Work with"
                " what you have, and say what stays open."
            )
        self._reads += 1
        try:
            page = await _page_behind(link) if link else await fetch(address)
        except PageError as error:
            raise ToolFailed(f"The page cannot be read. {error}") from None
        self._pages[key] = page
        return page

    async def _link(self, name: str) -> ProjectLink | None:
        # The name of a link is one word, so an address is none.
        if is_page_address(name):
            return None
        links = await self._find_links()
        return next((one for one in links if one.name == name), None)

    async def _is_known(self, address: str) -> bool:
        if address in self._found:
            return True
        return is_page_address(address) and await self._find(address)


async def _page_behind(link: ProjectLink) -> Page:
    """Fetch the page of a link. The agent knows it by the name."""
    page = await fetch(link.address, inside=link.inside)
    return Page(f"the link {link.name} of the project", page.lines)
