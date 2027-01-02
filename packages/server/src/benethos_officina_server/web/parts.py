"""The parts of the server that the application of the web interface is built from."""

from __future__ import annotations

from dataclasses import dataclass

from benethos_officina_server.domain.chats.chats import Chats
from benethos_officina_server.domain.chats.members import ChatMembers
from benethos_officina_server.domain.console.by_person import ConsoleByPerson
from benethos_officina_server.domain.memory.by_person import MemoryByPerson
from benethos_officina_server.domain.memory.questions import PointQuestions
from benethos_officina_server.domain.memory.stories import PointStories
from benethos_officina_server.domain.memory.written_out import MemoryWrittenOut
from benethos_officina_server.domain.places import Places
from benethos_officina_server.domain.projects.credentials import Credentials
from benethos_officina_server.domain.projects.files import Files
from benethos_officina_server.domain.projects.files_in_archive import EveryFile
from benethos_officina_server.domain.projects.histories import Histories
from benethos_officina_server.domain.projects.links import Links
from benethos_officina_server.domain.projects.listing import Lists
from benethos_officina_server.domain.projects.members import ProjectMembers
from benethos_officina_server.domain.projects.owners import Owners
from benethos_officina_server.domain.projects.packs import RepositoryPacks
from benethos_officina_server.domain.projects.projects import Projects
from benethos_officina_server.domain.projects.removed_files import RemovedFiles
from benethos_officina_server.domain.projects.results import Results
from benethos_officina_server.domain.projects.skills import SkillLists
from benethos_officina_server.domain.projects.threads import Threads
from benethos_officina_server.domain.projects.waiting_files import WaitingFiles
from benethos_officina_server.domain.runs.live import Live
from benethos_officina_server.domain.runs.reading import Reader
from benethos_officina_server.domain.runs.runs import Runs
from benethos_officina_server.domain.system import System
from benethos_officina_server.domain.tree.messages import Messages
from benethos_officina_server.domain.tree.pauses import Pauses
from benethos_officina_server.domain.tree.verdicts import Verdicts
from benethos_officina_server.domain.tree.wishes import Wishes
from benethos_officina_server.web.who_asks import SignIn


@dataclass(frozen=True, kw_only=True)
class PartsOfWeb:
    """One field for each part. The routes of the application ask them."""

    places: Places
    reader: Reader
    projects: Projects
    owners: Owners
    project_members: ProjectMembers
    credentials: Credentials
    files: Files
    removed_files: RemovedFiles
    packs: RepositoryPacks
    waiting_files: WaitingFiles
    links: Links
    threads: Threads
    chats: Chats
    chat_members: ChatMembers
    results: Results
    lists: Lists
    runs: Runs
    messages: Messages
    verdicts: Verdicts
    wishes: Wishes
    pauses: Pauses
    console: ConsoleByPerson
    points: PointStories
    written_memory: MemoryWrittenOut
    histories: Histories
    every_file: EveryFile
    point_questions: PointQuestions
    memory: MemoryByPerson
    skills: SkillLists
    system: System
    live: Live
    sign_in: SignIn
