"""Tell the coordinator what its project has: a repository, folders and links.

It has no Git itself and opens no folder and no link. Without this it gives a person
advice that does not fit, and a thread a task without what the thread needs.
"""

from __future__ import annotations

from benethos_officina_common.messaging.requests_to_merge import GitServer
from benethos_officina_server.domain.bringing_in import (
    moves_start,
    server_for_requests,
)
from benethos_officina_server.shared.records import LinkFields, Project

_NO_REPOSITORY = (
    "The project has no repository. An agent whose type works on files has an empty"
    " folder there, in which it can write files and run commands. The folder is removed"
    " when the agent ends. Its answer lasts, and what it saves to the files of the"
    " project, where every later thread finds it. Do not hand a task to a"
    " thread that needs a repository. Tell the person that the project has no"
    " repository and that this is why."
)
_NO_GIT = (
    "You have no Git and run no command. The agents of the threads do. Suggest a"
    " command with Git to the person only when it fits what is said here."
)


def about_repository(project: Project) -> str:
    """Say where the repository lies, where threads start and what moves that."""
    if project.repository is None:
        return _NO_REPOSITORY
    return " ".join([*_where(project), *_start(project), _NO_GIT])


def about_places(project: Project) -> str | None:
    """Name the folders and links of a project, when it has any.

    The addresses let the coordinator tell links apart. It opens none.
    """
    names = (
        ("folders", project.folders),
        ("links to sources from outside", [_named(one) for one in project.links]),
    )
    has = [f"these {what}: {', '.join(those)}" for what, those in names if those]
    if not has:
        return None
    return (
        f"The project has {' and '.join(has)}. The agents of the threads can read them."
        " You cannot. When a task needs one, give its name in the task and say that it"
        " is a folder or a link of the project."
    )


def _named(link: LinkFields) -> str:
    """Write the name of a link with the beginning of its address."""
    address = link["address"]
    if len(address) > _ADDRESS:
        address = f"{address[:_ADDRESS]}..."
    mark = ", inside the network of the workers" if link["inside"] else ""
    return f"{link['name']} ({address}{mark})"


# The most characters of the address of a link.
_ADDRESS = 80


def _where(project: Project) -> list[str]:
    name = project.repository
    if project.makes_repository:
        whose = f"The project has the repository {name}. The system made it."
    else:
        whose = f"The project has the repository {name}. A person named it."
    lies = "It lies in a folder of the machine on which the agents work."
    if project.remote is None:
        remote = (
            "It has no remote. So there is no origin, and nothing can be fetched,"
            " pushed or cloned from a server."
        )
    else:
        remote = f"Its remote is {project.remote}."
    return [whose, lies, remote]


# What follows from a result at a Git server. The second is for one where Git alone
# makes no request to merge.
_AT_SERVER = (
    "When you close a thread and take its result, it is pushed to the remote with a"
    " request to merge it into that branch. An agent writes the text of the request."
    " Somebody decides on it at the Git server. The list of threads says what became of"
    " the push.",
    "When you close a thread and take its result, its branch is pushed to the remote. A"
    " person makes the request to merge it into that branch there. The list of threads"
    " says what became of the push.",
)


def _start(project: Project) -> list[str]:
    if project.start_branch is not None:
        branch = f"the branch {project.start_branch}"
    elif project.remote is not None:
        branch = "the branch that the remote names as its own"
    else:
        branch = "the branch that is checked out there"
    at = " of the remote" if project.remote and project.start_branch else ""
    if moves_start(project):
        moves = (
            "When you close a thread and take its result, a worker moves that branch"
            " forward to it. The branch stays when it holds work that the thread does"
            " not have. The list of threads says what became of each result."
        )
    elif (git_server := server_for_requests(project)) is not None:
        moves = _AT_SERVER[git_server == GitServer.GITHUB]
    else:
        moves = (
            "Taking the result of a thread does not move that branch. A person brings"
            " the result there."
        )
    return [
        f"A new thread starts at {branch}{at}. {moves}",
        "A new thread finds the work of another one only when that work is in this"
        " branch. Until then hand what builds on a thread to the same thread.",
    ]
