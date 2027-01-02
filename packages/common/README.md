# benethos-officina-common

What the other packages of Officina share.

Officina is a system of AI agents that work together on IT projects and other
digital projects. The [README of the repository](../../README.md) describes it.

| Module | What it holds |
|---|---|
| `messaging/events` | the events an agent reports, and their form as a message |
| `messaging/event_data` | what an event says: the data of each kind |
| `messaging/turns` | the task for a worker, the requests of a turn and their answers |
| `messaging/beginnings` | what an agent begins with anew when its history was compacted |
| `messaging/giving_back` | how a worker that is stopped ends its turn |
| `messaging/tree` | what an agent asks of the others in its tree, and what comes back |
| `messaging/chats` | what an agent that answers in a chat gets of the talk before |
| `messaging/console` | what the coordinator of a project gets, what it asks of the server, and what comes back |
| `messaging/memory` | the points that agents keep, and what a worker asks of the memory |
| `messaging/credentials` | the request of a worker for the credential of a remote |
| `messaging/files` | the requests of a worker for the files of a project |
| `messaging/packs` | the requests of a worker that packs the repository of a project |
| `messaging/links` | the links that a project names for its agents |
| `messaging/skills` | the skills that an agent can load, and the requests for them |
| `messaging/outcomes` | how an agent says that it brought a result in or checked one |
| `messaging/pauses` | why an agent is paused |
| `messaging/requests_to_merge` | what an agent asks for at the Git server of a project, and what the worker found there |
| `messaging/signs` | the signs that a worker sends: while a model answers, and that it is there |
| `messaging/subjects` | the subjects of NATS that a worker and the server use |
| `descriptions/agent_types` | what makes an agent of a type |
| `descriptions/checks` | what a shell command of an agent has to pass |
| `descriptions/skills` | what the head of a skill can say, and which skills a type or a project allows |
| `descriptions/workflows` | what makes a workflow |
| `threads` | what the HTTP API of the server takes and sends about a thread and a chat |
| `runs` | what it takes and sends about a run and its agents, what waits for a person and what the live connection sends |
| `lists` | what that API answers for a list with filters |
| `points` | what that API answers on the memory |
| `projects` | what that API takes and sends about a project |
| `stored_events` | the events as that API sends them |
| `messages` | the form of a message, and the error for one that does not have it |
| `skills` | what that API says about the skills |
| `system` | what that API says about the server itself, its workers, the files that it read and the settings for all projects |
| `results` | what the HTTP API says about the confirmed result of a thread |
| `states` | the states of a run, a thread and an agent, and who began a run or a thread |
| `users` | what the HTTP API takes and sends for the sign-in and the tokens |
| `members` | what it takes and sends about who has access to a project or a chat |
| `texts` | texts and names of a bounded length |
| `links` | tells a link from the folder or the file that it leads to |
| `forms_of_secrets` | tells a text that has the form of a password, a token or a key, and strikes these from a text |

`messaging` holds what travels over NATS, and `descriptions` what a description
file holds. A briefing carries the type of an agent, so `messaging` imports
`descriptions` and not the other way round. Both use `messages` and `texts`.
The test `tests/test_folders.py` holds these directions.
