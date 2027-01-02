# benethos-officina-client

The Python client of the HTTP API of the server of Officina.

Officina is a system of AI agents that work together on IT projects and other
digital projects. The [README of the repository](../../README.md) describes it and says how to start
the server.

The class `Client` has one method for each request of the API:

| Method | What it does |
|---|---|
| `enter_project` | enters a project |
| `projects`, `project` | read every project or one of them |
| `change_project` | changes the description, the instructions or the settings of a project |
| `list_of_projects` | reads projects with how each one stands, chosen by state and words |
| `archive_project`, `take_project_back` | put a project into the archive in which nothing works or waits, and take it out again |
| `changes_of_project` | reads what persons did with a project itself, the newest first |
| `hand_project_over` | gives the own project to another user. It needs a session. |
| `members_of_project`, `give_access_to_project`, `end_access_to_project` | read who has access to a project beside its owner, give another user access to the own one, and end it. All three need a session. |
| `set_credential`, `remove_credential` | give the server the credential for the remote of a project, and take it away. No method returns it |
| `add_link`, `change_link`, `remove_link` | name a page that the agents of a project read, change its name or its address, and take it away from them |
| `files` | reads the newest version of each file of a project |
| `attachments`, `results` | read the files that a person gave a project, or those that its agents saved, page by page and chosen by words |
| `save_file`, `remove_file` | save a file or a new version of one, and remove a file with its versions |
| `load_file`, `versions_of_file` | load the content of a file, and read which versions it has |
| `send_file`, `drop_file`, `load_file_of_text` | send a file that goes along with a text, remove it while it waits for its text, and load it |
| `ask_for_repository_pack`, `repository_pack` | ask a worker to pack the repository of a project, and read how it stands with that |
| `repository_folder`, `load_file_of_repository`, `load_pack` | read what lies in a folder of the packed repository, load one of its files, and load all of them as an archive |
| `download_project`, `download_results` | load a project, or its results alone, as an archive |
| `removed_files`, `bring_file_back`, `delete_file_for_good` | read which files of a project were removed, bring one back and delete one for good |
| `open_thread`, `close_thread` | open a thread in a project and close it, with its result confirmed or not |
| `reopen_thread` | opens a closed thread again, so that it takes further tasks |
| `bring_in` | asks again to bring the result of a closed thread into the branch that threads start from |
| `leave_result` | leaves a result that did not arrive on the branch of its thread |
| `threads`, `thread` | read every thread of a project or one thread |
| `page_of_threads` | reads the threads of a project page by page, chosen by state and title |
| `enter_run` | enters a run at the end of the line of a thread, and lets a held line go on when it is told to |
| `runs_of_thread` | reads the runs of a thread in their order, with their answers and why one failed |
| `take_run_out` | takes a run that waits out of its line |
| `let_line_go_on` | lets the line go on after a run that failed or was stopped |
| `begin_chat`, `write_into_chat` | begin a chat with its first text, and enter the next one |
| `chats`, `chat` | read the chats page by page, and one of them with all its runs |
| `rename_chat` | gives a chat another title |
| `move_chat` | takes a chat into a project, where it goes on as a thread. There is no way back |
| `members_of_chat`, `give_access_to_chat`, `end_access_to_chat` | read who has access to a chat beside its owner, give another user access to the own one or change it, and end it. All three need a session. |
| `runs`, `run` | read a page of the runs, of all or of one project, or every run at work, and one of them |
| `agents` | reads the agents of a run with their state and their tokens |
| `events` | reads what the agents of a run reported, page by page |
| `waiting` | reads every question and every command that waits for a person, from all runs or from one project |
| `points` | reads the points of the memory that the agents of a run kept |
| `points_of_thread` | reads the points of the memory of a thread |
| `points_of_project` | reads the points of the memory of a project page by page, chosen by state, kind, thread and words |
| `point` | reads one point and what it was made from, down to the first one |
| `point_questions` | reads the points for the memory of a project that a person decides on, from all projects or from one |
| `decide_on_point` | takes such a point into the memory, or leaves it out |
| `write_entry` | writes an entry into the memory of a project |
| `change_entry` | changes the words, the kind or the pin of an entry |
| `block_point` | keeps a point of a project from every agent |
| `use_entry_again` | puts an entry back to use that is out of date |
| `undo_decision` | takes back the newest decision on a point of a project |
| `memory_directory` | reads what an agent gets of the entries of a project right now |
| `memory_archive`, `clear_memory_archive` | read how full the archives of the memory are, and remove points from them for good |
| `notes`, `write_note`, `take_back_note` | read the notes of the coordinator, write one for it and take one back |
| `held_lines` | reads the threads whose line is held while runs wait in it, from all projects or from one |
| `waiting_pauses` | reads the agents that are paused until a person acts, from all projects or from one |
| `waiting_results` | reads the results on which a person decides, from all projects or from one. The coordinator checked them, or somebody took them and they did not arrive. |
| `stop_run` | stops a run |
| `end_pause`, `end_every_pause` | let one paused agent go on, or all that are paused for the same reason |
| `answer_agent` | answers the question of the first agent of a run |
| `write_to_agent` | gives an agent a message that it takes before its next request |
| `compact_history`, `take_compaction_back` | ask an agent to compact its history, and take that back while it has not begun |
| `fold_console` | has the conversation of a console summed up |
| `decide_on_command` | allows or refuses a command that waits for a person |
| `search` | searches projects by name and description, and threads and chats by title |
| `settings`, `set_settings` | read the settings for all projects, and set all of them |
| `configuration`, `skills` | read the agent types, the shared parts, the workflows and the checks of the server, and its skills |
| `state` | reads how the server stands, its workers and what none of them can do |
| `session` | says who is signed in |
| `sign_in`, `sign_out` | begin a session with a name and a password, and end it |
| `change_password` | chooses a new password for the own user |
| `tokens`, `make_token`, `remove_token` | read the tokens of the own user, make one for a program and end one |
| `show_second_factor` | takes the second step of a sign-in |
| `second_factor` | reads what the own user has as a second factor |
| `begin_app`, `add_app`, `remove_app` | add an app that shows codes, and remove one |
| `begin_device`, `add_device`, `remove_device` | add a device with a passkey, and remove one |
| `ask_device_for_sign_in`, `ask_device_for_proof` | read what a device has to sign for the second step, or for a `Proof` |
| `make_recovery_codes` | makes recovery codes in place of the old ones |
| `own_user`, `write_own_text` | read the own user, and change the text for the own agents |
| `own_sessions`, `end_own_session`, `end_other_sessions` | read where the own user is signed in, and end it there |
| `own_sign_ins` | reads what happened to the own user |
| `active_users` | reads the names of the active users, for every user |
| `users`, `make_user` | read every user, and make one with a one-time password |
| `rename_user`, `give_role`, `switch_user_off`, `switch_user_on` | change the name of a user, the role, or whether they can sign in |
| `give_one_time_password` | gives another user a one-time password |
| `take_second_factor_of` | takes every second factor of another user away |
| `end_sessions_of`, `end_tokens_of`, `remove_user` | end what lets another user in, or remove them. Somebody has to get the projects of a user who is removed |
| `sign_ins` | reads the record of what happened to the users |

Those about other users need the session of an administrator, but for `active_users`.
What outlasts a session takes a `Proof` with the password, and with a `code`, a
`recovery_code` or a `passkey` for a user who has a second factor.

A program takes a token of a user, as in `Client(address, token=value)`. It needs no
session then. A user makes the token on their own page, or with `make_token`. It reaches
what its user may do in the projects, and nothing about users, passwords and tokens.

Each of the examples below needs a token or a sign-in first. Without one every method but
those of the sign-in raises `RefusedError` with the status 401.

The client keeps a session in its memory and sends it with each request. The server then
changes something only for a request that names the server as its `Origin`. The client
does so by itself. A program without it has to send this header, such as
`Origin: http://127.0.0.1:8400`.

```python
import asyncio

from benethos_officina_client import Client


async def main() -> None:
    async with Client("http://127.0.0.1:8400") as client:
        chat = await client.begin_chat("What speaks for a heat pump?")
        print(chat.id, chat.title)


asyncio.run(main())
```

A project with a thread and two tasks, of which the second one waits for the first:

```python
project = await client.enter_project(NewProject(name="parking", makes_repository=True))
thread = await client.open_thread(project.id, "Receipts")
for task in ("Add the function receipt.", "Describe it in the README."):
    await client.enter_run(thread.id, task)
```

A file goes into the project and comes back as bytes:

```python
await client.save_file(project.id, "fees.csv", Path("fees.csv").read_bytes())
content = await client.load_file(project.id, "fees.csv")
```

It is an attachment then. A file that an agent saved is a result. It gets a new version
from a person when `save_file` is told `FileSide.RESULTS`.

A file goes along with a text when it is sent first and the text names its id:

```python
plan = await client.send_file("plan.png", Path("plan.png").read_bytes())
chat = await client.begin_chat("What does this plan show?", [plan.id])
```

`write_into_chat`, `enter_run`, `write_to_agent` and `answer_agent` take such ids too.

`NewProject` comes from the module `benethos_officina_common.projects`, and `FileSide` from
`benethos_officina_common.messaging.files`.

A method that fails raises `RefusedError`, with the reason that the server gave,
`ServerAwayError`, or `AnswerError` when the answer cannot be read. All three are a
`ServerError`. An `AnswerError` does not say what the answer was, since that can hold a
secret.

The answers are the models of the package `benethos_officina_common`, most of them in the
modules `lists`, `points`, `projects`, `runs`, `system`, `threads` and `users`. The
client does not follow a run live. For that the server has a WebSocket, which the web
interface uses.
