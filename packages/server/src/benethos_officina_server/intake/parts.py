"""The parts of the server that answer the requests of the workers."""

from __future__ import annotations

from dataclasses import dataclass

from benethos_officina_server.domain.console.requests import Console
from benethos_officina_server.domain.memory.requests import Memory
from benethos_officina_server.domain.projects.agent_files import AgentFiles
from benethos_officina_server.domain.projects.credentials import Credentials
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.tree import Tree
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.turns.closing import Closing
from benethos_officina_server.domain.turns.skills import SkillsOfAgents
from benethos_officina_server.domain.turns.turns import Turns


@dataclass(frozen=True, kw_only=True)
class PartsOfIntake:
    """One field for each part that answers a request."""

    turns: Turns
    closing: Closing
    results: Results
    tree: Tree
    messages: Messages
    verdicts: Verdicts
    console: Console
    memory: Memory
    credentials: Credentials
    files: AgentFiles
    skills: SkillsOfAgents
    packs: RepositoryPacks
