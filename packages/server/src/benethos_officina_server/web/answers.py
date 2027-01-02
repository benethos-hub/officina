"""Turn what is stored into what the API sends."""

from __future__ import annotations

from collections.abc import Sequence
from dataclasses import asdict, replace
from typing import Any, Literal
from uuid import UUID

from benethos_officina_common import lists
from benethos_officina_common import projects as project_forms
from benethos_officina_common import runs as api_runs
from benethos_officina_common import threads as api_threads
from benethos_officina_common.messaging.files import kind_of
from benethos_officina_common.messaging.signs import RequestSign
from benethos_officina_common.stored_events import Event
from benethos_officina_common.users import NamedUser
from benethos_officina_server.domain.chats import chats
from benethos_officina_server.domain.errors import UnknownProjectError
from benethos_officina_server.domain.memory.clearing import is_full
from benethos_officina_server.domain.projects import files, listing, projects, threads
from benethos_officina_server.domain.rights import access_at
from benethos_officina_server.domain.runs import reading
from benethos_officina_server.shared.files import GivenFile
from benethos_officina_server.shared.places import Place
from benethos_officina_server.shared.runs import StoredCall
from benethos_officina_server.shared.users import Named


def user_sent(user: Named | None) -> NamedUser | None:
    return None if user is None else NamedUser(id=user.id, name=user.name)


def project_sent(project: projects.Project, by: UUID) -> project_forms.Project:
    """Return a project as ``by`` gets it, or raise ``UnknownProjectError``."""
    return project_forms.Project(**_of_project(project, by))


def _of_project(project: projects.Project, by: UUID) -> dict[str, Any]:
    """Return the fields of a project, with what ``by`` has there.

    Raise ``UnknownProjectError`` when the access of ``by`` ended a moment ago.
    """
    given = project.accesses
    place = Place(
        project_id=project.id, owner_id=project.owner_id, access=given.get(by)
    )
    access = access_at(by, place)
    if access is None:
        raise UnknownProjectError(str(project.id))
    shared = any(user_id != project.owner_id for user_id in given)
    return asdict(project) | {"access": access, "shared": shared}


def file_sent(file: files.StoredFile) -> project_forms.ProjectFile:
    return project_forms.ProjectFile(
        name=file.name,
        version=file.version or 1,
        size=file.size,
        kind=kind_of(file.name),
        belongs_to=file.belongs_to,
        saved_at=file.saved_at,
        run_id=file.run_id,
        thread_id=file.thread_id,
        thread=file.thread,
        by_coordinator=file.by_coordinator,
        copy_of=file.copy_of,
        by_user=user_sent(file.by_user),
    )


def run_sent(run: reading.Run) -> api_runs.Run:
    return api_runs.Run(**asdict(run))


def run_of_thread_sent(run: threads.RunOfThread) -> api_runs.RunOfThread:
    lists = {
        "notices": [_notice(one) for one in run.notices],
        "files": [file_sent(one) for one in run.files],
        "attachments": [_file_of_text(one) for one in run.attachments],
    }
    bare = replace(run, notices=(), files=(), attachments=())
    return api_runs.RunOfThread(**asdict(bare) | lists)


def _file_of_text(file: GivenFile) -> api_runs.FileOfText:
    return api_runs.FileOfText(
        id=file.id,
        name=file.name,
        version=file.version or 1,
        kind=kind_of(file.name),
        size=file.size,
        named_before=file.named_before,
    )


def _notice(notice: threads.Notice) -> api_runs.Notice:
    return api_runs.Notice(
        thread_id=notice.thread_id,
        thread=notice.thread,
        opened_by=notice.opened_by,
        run_id=notice.about,
        reason=notice.reason,
        text=notice.text,
        wakes=notice.wakes,
        time=notice.time,
        files=[file_sent(one) for one in notice.files],
    )


def thread_sent(thread: threads.Thread) -> api_threads.Thread:
    return api_threads.Thread(**asdict(thread))


def chat_sent(
    chat: chats.Chat, runs: Sequence[threads.RunOfThread]
) -> api_threads.Chat:
    return api_threads.Chat(
        **asdict(chat), runs=[run_of_thread_sent(one) for one in runs]
    )


def chat_page_sent(page: chats.ChatPage) -> lists.ChatPage:
    return lists.ChatPage(
        chats=[lists.ChatInList(**asdict(one)) for one in page.chats],
        older=page.older,
        by_age=lists.ChatsByAge(**page.by_age),
    )


def project_list_sent(found: listing.ProjectList, by: UUID) -> lists.ProjectList:
    return lists.ProjectList(
        projects=[_listed_project(one, by) for one in found.projects],
        by_state=lists.ProjectsByState(**found.by_state),
    )


def _listed_project(one: listing.ListedProject, by: UUID) -> lists.ProjectInList:
    counted = asdict(one)
    size = counted.pop("archive_bytes")
    del counted["project"]
    return lists.ProjectInList(
        **_of_project(one.project, by),
        **counted,
        archive_full=is_full(size, one.project.archive_size),
        standing=listing.standing_of_project(one),
    )


def found_sent(found: listing.Found) -> lists.Found:
    projects = [
        lists.ProjectHit(
            id=one.id,
            name=one.name,
            description=one.description,
            archived=one.archived_at is not None,
        )
        for one in found.projects
    ]
    threads = [lists.ThreadHit(**asdict(one)) for one in found.threads]
    return lists.Found(
        projects=lists.ProjectHits(hits=projects, more=found.more_projects),
        threads=lists.ThreadHits(hits=threads, more=found.more_threads),
        chats=lists.ChatHits(
            hits=[lists.ChatHit(**asdict(one)) for one in found.chats],
            more=found.more_chats,
        ),
    )


def thread_page_sent(page: listing.ThreadPage) -> lists.ThreadPage:
    return lists.ThreadPage(
        threads=[_listed(one) for one in page.threads],
        older=page.older,
        by_state=lists.ThreadsByState(**page.counts.by_state),
        by_opener=lists.ThreadsByOpener(**page.counts.by_opener),
    )


def step_page_sent(page: listing.ProjectStepPage) -> lists.ProjectStepPage:
    return lists.ProjectStepPage(
        steps=[project_forms.ProjectStep(**asdict(one)) for one in page.steps],
        older=page.older,
        total=page.total,
    )


def _listed(one: listing.ListedThread) -> lists.ThreadInPage:
    last = one.last_run
    return lists.ThreadInPage(
        **asdict(one.thread),
        standing=listing.standing_of(one),
        runs=one.runs,
        in_line=one.in_line,
        working=one.at_work > 0,
        last_run=None if last is None else lists.LastRun(**asdict(last)),
        questions_waiting=one.questions_waiting,
        commands_waiting=one.commands_waiting,
        pauses_waiting=one.pauses_waiting,
        work_branch=one.thread.branch or one.last_branch,
    )


def agent_sent(agent: reading.Agent) -> api_runs.Agent:
    return api_runs.Agent(
        id=agent.id,
        parent_id=agent.parent_id,
        type=agent.type.name,
        model=agent.type.model,
        task=agent.task,
        state=agent.state,
        turn=agent.turn,
        input_tokens=agent.input_tokens,
        output_tokens=agent.output_tokens,
        context_tokens=agent.context_tokens,
        context_window=agent.context_window,
        compacts_at=agent.compacts_at,
        compaction_wish=agent.wish
        and api_runs.CompactionWish(
            keep=agent.wish.keep,
            time=agent.wish.time,
            begun=agent.wish_begun,
            by_user=user_sent(agent.wish_by_user),
        ),
        pause_reason=agent.pause_reason,
        paused_since=agent.paused_since,
        goes_on_at=agent.goes_on_at,
        went_on_by_user=user_sent(agent.went_on_by_user),
        question=agent.question,
        commands=[_command(one) for one in agent.commands],
        messages=[
            api_runs.WaitingMessage(
                id=one.message.id,
                text=one.message.text,
                time=one.message.time,
                by_user=user_sent(one.by_user),
            )
            for one in agent.messages
        ],
        working_copy=_working_copy(agent),
        branch=agent.branch,
        created_at=agent.created_at,
    )


def sign_sent(sign: RequestSign) -> api_runs.RequestAtWork:
    return api_runs.RequestAtWork(
        run_id=sign.run_id,
        agent_id=sign.agent_id,
        phase=sign.phase,
        seconds=sign.seconds,
        tokens=sign.tokens,
    )


def _command(call: StoredCall) -> api_runs.WaitingCommand:
    return api_runs.WaitingCommand(
        step=call.step,
        call_id=call.call_id,
        command=call.command or "",
        reason=call.reason or "",
    )


def waiting_sent(one: reading.WaitingForPerson) -> api_runs.WaitingForPerson:
    command = None if one.command is None else _command(one.command)
    return api_runs.WaitingForPerson(
        **asdict(replace(one, command=None)) | {"command": command}
    )


def pause_sent(one: reading.PausedForPerson) -> lists.PausedForPerson:
    return lists.PausedForPerson(**asdict(one))


def held_line_sent(one: reading.HeldLine) -> lists.HeldLine:
    return lists.HeldLine(**asdict(one))


def waiting_result_sent(one: reading.WaitingResult) -> lists.WaitingResult:
    return lists.WaitingResult(**asdict(one))


def _working_copy(agent: reading.Agent) -> Literal["own", "shared"] | None:
    if agent.workplace is None or not agent.workplace.has_copy:
        return None
    return "own" if agent.workplace.owner == agent.id else "shared"


def event_sent(stored: reading.StoredEvent) -> Event:
    fields = {**stored.event.model_dump(), "position": stored.position}
    if stored.event.kind in _TELLS_OF_A_USER:
        fields["by_user"] = user_sent(stored.by_user)
    return Event.model_validate(fields)


# The kinds of events that say what came of a message, an answer or a verdict.
_TELLS_OF_A_USER = frozenset(
    {"message_taken", "message_not_taken", "tool_returned", "command_checked"}
)
