# The documents

This folder holds the decisions, the designs and the ideas of Officina.

- [DECISIONS.md](DECISIONS.md) says what is decided today and what is
  open.
- [IDEAS.md](IDEAS.md) collects the ideas, with the state of each.
- The designs below say how a part was planned and built. A slice is
  one step in which the system grew.
- The folder `ui-draft` holds drafts of the web interface with made-up
  data. The web interface of today followed the page `sidebar.html`.

## The designs

A section of a design beyond its first is no decision for the project.
[PROJECT_LEVEL.md](PROJECT_LEVEL.md) is a proposal as a whole.

The READMEs in the last column describe how the system behaves today. A
run is a trial of the part against a real model, and the table names its
day.

| Design | Subject | State | Runs | Today |
|---|---|---|---|---|
| [FIRST_SLICE.md](FIRST_SLICE.md) | One agent works on a small task and reports its steps. The server stores them, and the web interface shows them. | built | | [README](../README.md#how-it-works) |
| [SECOND_SLICE.md](SECOND_SLICE.md) | The layers of the server. A free worker takes a run, and the run survives a lost worker. Agents spawn others, ask the level above and can be stopped. Their types and the workflows are files. | built | | [server](../packages/server/README.md), [config](../config/README.md) |
| [THIRD_SLICE.md](THIRD_SLICE.md) | An agent changes files in a working copy and runs commands in a container. Rules, a judging model and a person check a command. The work comes back as a branch. | built | 2026-12-29 | [worker](../packages/worker/README.md#workplaces-and-working-copies) |
| [FOURTH_SLICE.md](FOURTH_SLICE.md) | Projects, and threads as lines of runs that build on each other. A person writes to an agent that works. | built | 2026-12-29 | [README](../README.md#a-worker-for-projects), [server](../packages/server/README.md) |
| [FIFTH_SLICE.md](FIFTH_SLICE.md) | The console of a project. A coordinator takes a goal, opens threads, hands them tasks and reads what comes back. | built | 2026-12-29 | [README](../README.md#the-coordinator-of-a-project), [config](../config/README.md#the-coordinator-of-a-project) |
| [SIXTH_SLICE.md](SIXTH_SLICE.md) | The files of a project, the workplace of an agent, folders and links, a provisional search of the web, and libraries for documents, tables and charts. | built | two on 2026-12-30 | [server](../packages/server/README.md#the-files-of-a-project), [worker](../packages/worker/README.md#the-files-of-a-project) |
| [SEVENTH_SLICE.md](SEVENTH_SLICE.md) | The memory of a project and its skills. An agent marks what a later one has to know, and the coordinator decides on it. | built | 2026-12-30 | [server](../packages/server/README.md#the-memory-of-a-project), [config](../config/README.md#skills) |
| [EIGHTH_SLICE.md](EIGHTH_SLICE.md) | Agents that work with Git and with a remote. | built in part: the remote of a project with its credential, and a confirmed result as a request to merge. The rest is a proposal. | first part 2026-12-29, second part two on 2026-12-31 | [worker](../packages/worker/README.md#the-remote-of-a-project), [server](../packages/server/README.md#when-the-project-names-its-git-server) |
| [NINTH_SLICE.md](NINTH_SLICE.md) | The history of an agent that works for long is compacted. | built | 2026-12-31, with two models | [server](../packages/server/README.md#a-long-history-of-an-agent), [worker](../packages/worker/README.md#a-history-that-has-become-long) |
| [TENTH_SLICE.md](TENTH_SLICE.md) | An architect designs a large change and compares the result with the design. An engineer has large parts built side by side. | built | both ways on 2026-12-30 | [config](../config/README.md) |
| [ELEVENTH_SLICE.md](ELEVENTH_SLICE.md) | Chats without a project, files that go along with a text, and settings for all projects. | built | 2026-12-31 | [server](../packages/server/README.md#the-chats) |
| [TWELFTH_SLICE.md](TWELFTH_SLICE.md) | Users, the sign-in, a second factor, tokens for programs, and who did what. | built | none against a model. The pages were walked with two users on 2026-12-31, before the sign-in was required. A passkey was not tried with a real device. | [server](../packages/server/README.md#the-users) |
| [THIRTEENTH_SLICE.md](THIRTEENTH_SLICE.md) | Attachments and results of a project. An agent looks at pictures and reads documents. The console shows a saved file as a card. An agent changes a Word document in place. | built | 2026-12-30 | [worker](../packages/worker/README.md#pictures-and-documents), [web interface](../packages/frontend/README.md#the-attachments-and-the-results-of-a-project) |
| [FOURTEENTH_SLICE.md](FOURTEENTH_SLICE.md) | A writer, a product owner, a keeper of the memory, and an engineer that prepares a release. | built | each way on 2026-12-30 | [config](../config/README.md) |
| [MEMORY_DIRECTORY.md](MEMORY_DIRECTORY.md) | The directory of the memory that an agent gets with its task. | built | 2026-12-31 | [server](../packages/server/README.md#the-directory-by-subject) |
| [SANDBOX.md](SANDBOX.md) | What the sandbox of an agent is, and how it could last and belong to a project. | the first step, the name, is built. From section 4 on it is a proposal. | | [sandbox](../containers/images/sandbox/README.md), [worker](../packages/worker/README.md#commands) |
| [PROJECT_LEVEL.md](PROJECT_LEVEL.md) | The picture of a project, and where its parts end. | a proposal | | |

One part has no design of its own. The branch that new threads start
from takes in a confirmed result, and an agent brings other work together
with it. One run of it was made on 2026-12-30. The [README of the
server](../packages/server/README.md#the-result-of-a-thread) describes it.
