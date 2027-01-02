# benethos-officina-server

The central server of Officina. It keeps the projects and hands tasks to the
workers, the programs that run the agents. It stores in PostgreSQL what the
agents report, and it passes on what a person decides. The web interface and
other programs reach it through an API.

Officina is a system of AI agents that work together on IT projects and other
digital projects. The [README of the repository](../../README.md) describes it.

The command `benethos-officina-server` has three parts. `migrate` brings the database
to the newest revision of the tables. `serve` starts the server. `users` makes the
first user, and lets one back in who lost the password or the second factor.

`serve` and `users` look at the tables first. They end with one sentence when the database
cannot be reached, has no tables, or has tables that are older than the server or belong to
another version of it. They do so too when the database holds an agent type, a workflow or
a check that this server cannot read. A database that goes away later does not end the
server.

Before the alpha no data is carried over to another version. So `migrate` refuses a
database of another version as well, and a new one is needed. The
[README of the development services](../../containers/development/server/README.md) says
how to remove the data of the database for development. That removes the data of NATS too.

The server has three layers. The top one has two folders, one for each side
it faces.

| Layer | Folder | What it does | What it must not know |
|---|---|---|---|
| top | `web` | takes HTTP and WebSocket in and out | SQL, NATS |
| top | `intake` | takes the events of the workers in and answers their requests | HTTP, SQL |
| middle | `domain` | decides what an event means for an agent and its run, when a turn begins and what is passed on as news | HTTP, SQL, NATS |
| bottom | `data` | reads and writes PostgreSQL and the streams of NATS | HTTP, and any rule |

- `web` and `intake` call `domain`, and `domain` calls `data`. Nothing
  calls upwards.
- `intake` uses the folder `data/messaging` directly and no other part of
  `data`.
- A decision that needs several writes opens one transaction of `data` and
  calls its reads and writes inside.
- A transaction holds back other writers in one order: the project first, then
  the thread, then the run. To lock a thread locks its project too, and to lock
  a run locks both. This holds for every event that is stored as well. So the
  writes of one project follow each other, and two of them never wait for each
  other. What has to hold a user as well holds the user before all of these.

Two layers have folders of their own. `web` and `intake` are flat.

| Folder | What it holds | Which neighbours it may import |
|---|---|---|
| `domain/chats` | begin a chat, write the next text into it, put together what was said before, say who has access to it, take it into a project, stop what works in the chats of a user who is removed or switched off, and give the projects of a removed one to another user | `projects`, `runs` |
| `domain/console` | do what the coordinator of a project asks: open a thread, give it a task, read it, write to it, answer it, let it go on and close it. Change the links, the instructions and the files of the project when a person asked for it. What the coordinator gets at the start of a run | `memory`, `projects`, `runs`, `tree` |
| `domain/memory` | the points that agents keep: mark one, word it anew and take it back, search and list them, take in or leave what a child hands up, the notes of a coordinator, read points for a person, what a person decides on, how far an agent reads, how a point is written for it, and the refusal of a text that has the form of a secret | `points`, `runs`, `tree` |
| `domain/points` | what happens to points without a request: a run hands them on, a thread offers them to its project, and an entry that loses its place takes the point of its thread along. How much is pinned, how a decision is taken back, how an entry is written in one line, whether the work that it speaks of is missing, and the directory of the lines | none |
| `domain/projects` | enter a project, read the projects and change one, say who has access to one, hand one over to another user, keep the credential for its Git remote and hand it to a worker, keep the files of a project and those that wait for a text, bring a removed one back, let a worker pack the repository, change its links one by one, open a thread in it and open a closed one again, the console, enter runs in the line of a thread, write the record of a thread, and hand a project out as an archive with the histories of its threads | `points`, `runs` |
| `domain/runs` | start and stop a run, read the runs, the rules of the states, the line in which the runs of a thread follow each other, the notices for the console of a project, the news for open connections, the signs of answers on their way, the run that writes the directory of a memory by subject, and the one that makes a request to merge | `points` |
| `domain/tree` | spawn an agent, pass on a question, an answer, a message of a person or a verdict on a command, what an agent waits for, and the end of a pause | `runs` |
| `domain/turns` | begin a turn, store its steps and take its events in | `chats`, `console`, `memory`, `projects`, `runs`, `tree` |
| `domain/users` | make, change and remove a user, give one a one-time password, hash a password and compare one, begin and end a session, check a second factor and a proof, make a token for a program, keep the record of the sign-ins, and slow down who guesses | `chats` |
| `data/storage` | PostgreSQL: the tables with their revisions, the reads and the writes | none |
| `data/messaging` | NATS: the connection, the stream of the events and the queue of the tasks | none |

The modules beside these folders are for all of them: in `domain` the `catalog` of the
types, checks and workflows, the `parts` that types share, the `ways_out` on which the
work of a type can reach a network, the `workers` that are there, the `system` with how
the server stands, the `skills`, the `tasks` for the workers, the `copies` in which
agents work, `bringing_in` for what follows from the result of a thread and what
shortens `texts`, the `errors` that several folders raise, the `rights` that say what a
user may do, the `places` that find the project or the chat behind an id and ask for a
right there, what a text in the `archives` of a download looks like, the zone of the
`times` there, and what does work again and again, `repeating`. In `data` they are the
reading of the `description_files` and the `skill_folders`, and the `sealing` of what is
stored encrypted.

The test `tests/test_layers.py` holds these rules.

`data/storage/project_access.py` says which projects a user reads, in which the user
lets agents work, and which are the user's own. The lists over several projects ask for
the first: the projects, the overview, the search, the runs, the state, the skills and the
live news. So does `after` in the runs. [What waits for a person](#what-waits-for-a-person)
asks for the second, or for the third where the owner alone decides. The counts of it do
the same. The request that ends every pause asks for the second, since it acts on what it
finds.
[Who has access to a project](#who-has-access-to-a-project) says who has which.
`tests/test_project_access.py` names for each list which of the three it asks, leaves one
project out and wants it in none of them. A new list without the id of a project is
entered there.

`data/storage/members.py` stores to whom an owner gave access, for reading or for
writing. It works with each table of `tables/members.py`, and whoever uses it names the
table. `project_members` holds the accesses to the projects, one row for each project and
user, and `chat_members` those to the chats. An owner needs no row there and can have one.
The rows of a user go when the user is removed.

`data/storage/chat_access.py` says the first two things of the chats: which ones a user
reads, and in which the user writes. The search, the runs and the skills ask for the
first. What waits for a person and the request that ends every pause ask for the second.
The third one, for what is the user's own, holds for a project and a chat alike.
[Who has access to a chat](#who-has-access-to-a-chat) says who has which.

Two modules stand above the layers: `command` holds the command, and `service`
connects the parts to one process.

The folder `shared` holds what several layers use and what belongs to none of
them, such as `settings`, which reads the settings from environment variables,
and `projects` and `runs`, which describe what is stored of projects with their
threads and of runs with their agents. Every layer may import it. It imports no
other part of the server and knows no HTTP, no SQL and no NATS.

While a model answers, its worker sends signs of how far the answer is. The server
hands each one on to the open pages and stores none. The next sign makes the one
before it worthless a few seconds later, and the event at the end of the request holds
what was used. The server keeps the newest sign of each agent in memory for a page that
is opened now, for 30 seconds at most. After a restart it has none until the next one
arrives.

## How the server stands

- `GET /api/config` shows the agent types, the shared parts, the workflows and the checks
  that the server read when it started, with their texts. A part names the types that get
  it. The skills have `GET /api/skills`. The text on the system is not shown.
- `GET /api/state` says when the server started, which revision the tables have and which
  one the server was built for, whether NATS answers, and how many tasks wait for a worker
  or are at work.
- Each worker sends a sign every 30 seconds that it is there and what it can do. The
  server keeps the newest one in memory and drops it after 90 seconds. A worker that
  stops says so and is gone at once.
- `missing` names what no worker can do, with the types and the projects that need it: a
  model, the search of the web, commands or a repository.
  Projects in the archive do not count.
  - It is `null` in the first 45 seconds after a start, since a worker may not have been
    heard yet.
  - Each thing is looked at by itself. A task needs all of its things at one worker, and
    the server does not check that.
  - A repository counts as missing when no worker has a folder for repositories.
  - That a worker names a model does not say that the model answers.
- None of these answers holds a key, an address of a provider, a path or the name of a
  machine.

The agent types, their shared parts, the checks, the workflows and the skills are files.
The server reads them at its start from the folders `agent-types`, `parts`, `checks`,
`workflows` and `skills` below the folder that `OFFICINA_SERVER_CONFIG_FOLDER` names. The
[README of the folder `config`](../../config/README.md) describes them. A file
that is wrong stops the start with a sentence that names it. A skill that is wrong does
not. The section on skills says more.

A type that reads from outside and has a way out stops the start too. The sentence names
the file, the tool and the way. Take the tool out of the file, or the way. The README of
the folder `config` says [what counts as one](../../config/README.md#the-links-of-a-project).

`openapi.json` describes the API. After a change to the API the script
`scripts/write_openapi.py` writes it anew. The models of the API are in the package
`benethos_officina_common`, such as in its modules `threads`, `runs` and `projects`,
because the Python client uses them too.

## The pages of the web interface

The server can hand out the built pages of the
[web interface](../frontend/README.md), at its own address and beside the API. The image
of the server does so. `OFFICINA_SERVER_PAGES_FOLDER` names the folder with them. Without
it the server answers its API alone, and another program has to serve the pages.

```
npm run build --prefix packages/frontend
```

This line writes them into `packages/frontend/dist`. The server reads the files once, at
its start. A folder without `index.html` and `assets` stops the start with a sentence that
names it.

- The page opens at `/`. The address of each further page stands behind the `#`, and a
  browser sends nothing of that. So no other path leads to a page.
- `/api` and every path below it belong to the API, also a path that it does not know. No
  answer there is a page.
- The pages are open to everybody who reaches the server, since a person signs in there.
  They hold the program and nothing of what the server stores.
- Only a file that lay in the folder at the start is handed out. A path that names no such
  file gets 404. So no path leads out of the folder, and no folder is listed. A link in it
  that leads to a place outside is left out.
- A page is read with `GET` and `HEAD`. Every other method gets 405.
- Under a name that is not one of [the server's own](#when-another-machine-reaches-the-server)
  the pages get 400, as the API does.

| Header | What a page gets |
|---|---|
| `Cache-Control` | `max-age=31536000, immutable` for a file in `assets` with a hash in its name. Another content has another name, so a browser may keep it for a year. `no-store` for the rest, so the first page is asked anew each time. |
| `Content-Security-Policy` | Scripts, styles, workers and requests go to the server alone. A picture can also have an address of the form `data:` or `blob:`, which the page makes itself. A frame has a `blob:` alone, in which the browser shows a PDF. No page can lie in a frame of another one. |
| `X-Content-Type-Options`, `Referrer-Policy` | the same as every other answer |

A browser runs no script and no style that stands in `index.html` itself. The test
`tests/test_policy_of_the_page.py` of the repository holds that there is none. The server
does not compress a page.

The pages were tried under this policy on 2027-01-02, with Chrome 159, Edge 159 and
Firefox 162: the sign-in, a live connection, a picture, a long text, a PDF in the viewer
of the browser, and the picture for a second factor.

## The day

Every agent is told at its start which day it is, in a line right before its task:
`Today is Monday, 2026-12-28 (UTC+01:00).` It is the day on the machine of the server, in
the zone that is set there. The server does not know the zone of a person, so the line
always names its own. The line is written once and stored with the first step. An agent
that works past midnight keeps its first day. The agent of a chat has the line in its
instructions.

## A turn that does not begin or does not end

A worker that is gone leaves a turn open. The next worker then begins another one. An
error in the server can also keep a turn from beginning. The worker gets no answer then
and asks again. The server counts both for the agent. At the third in a row without an
end the agent fails. A person reads which of the two it was, `WorkerLost` or
`TurnNotBegun`, and for the second the name of the error. While the database is away
nothing is counted.

A worker hands its events to a stream of NATS, which keeps each one until the server has
read it. When the stream has reached the size that `OFFICINA_SERVER_STREAM_MAX_BYTES`
names, it takes no further one, and the workers wait. The server looks at this setting at
each start.

The tasks for the workers lie in a stream too. When the server finds that stream new at its
start, NATS has lost what was in it. The server then hands out each turn once more that has
not ended.

The server stores the events of the workers one after another, so an event that cannot be
stored holds up all others. It comes again each second. At the tenth failure in a row the
server drops it, and the agent fails with `EventNotStored` and the name of the error. A
failure of the database itself does not count, and the event waits until the database is
back. A start of the server begins to count anew.

For each request without an answer the log names the kind of the request, the error, and
the module and line of this project where it came through last. It never holds the text
of the error, since that can hold data. The same holds for each event that was not stored.

## A pause

An agent pauses when its model cannot answer, since there is trouble with the provider or
with the gateway. The worker ends the turn with the event `agent_paused`, which holds the
reason and the error, and is free for other agents. The README of the worker says what
counts for each reason.

- The agent has the state `paused`. Its run stays `running` and its thread keeps its place.
  The agent above goes on waiting.
- `POST /api/agents/{agent_id}/go-on` lets it go on now. The server refuses it with the
  status 409 for an agent that is not paused.
- The next turn goes on after the last stored step, with `pause_over` as its reason. The
  whole history is sent once more.
- A stop, and all else that ends an agent, holds during a pause too. A message is kept for
  the next request.
- An agent carries `pause_reason` and `paused_since` until the model answers. The time
  counts for one reason alone and begins anew with another one. `went_on_by_user` is the
  user who last ended a pause.
- The overview that the coordinator gets of its threads says that an agent is paused and
  why. The coordinator gets no notice, since that would begin a run that pauses as well.

With the reason `provider_away` the pause ends by itself:

- The server lets the agent go on after 10, 20 and 40 minutes and then once an hour. Up to
  a minute comes on top, so that not all agents come back at once. The server looks once a
  minute who goes on. `goes_on_at` says when. The times are stored, so a restart loses none.
- The worker repeats a request for one minute only in the next turn.
- When the provider was away for 24 hours, the next pause becomes a failure with the last
  error. `OFFICINA_SERVER_PAUSE_HOURS` changes that time, and with 0 an agent fails at once.

With the reasons `money`, `key` and `model` it waits for a person:

- It has no `goes_on_at`, and it never becomes a failure. `OFFICINA_SERVER_PAUSE_HOURS`
  does not count for it. Its thread keeps its place all the time.
- `GET /api/waiting/pauses` lists such agents, and the lists of the projects and of the
  threads count them as `pauses_waiting`.
- `POST /api/agents/go-on` with a `reason` lets every agent go on that is paused for it,
  in the projects and the chats in which the user lets agents work. An agent that still
  gets no answer pauses again after one request.

## A stop

A stop ends the agents of a run in the database, and none of them gets another turn. The
same holds for the agents below one that came to its end. After that the server tells the
worker that has such an agent, on a subject that names the agent. The worker lets go of it
at once. NATS keeps no copy of this message. A worker that misses it learns of the stop
with its next request, which the server refuses.

A person who sets up NATS allows the user `server` to publish below
`officina.workers.` and the user `worker` to subscribe there. Without that right a stop
waits for the next request of the worker, and nothing else changes.

## Work that still lies in a copy

An agent with a working copy of its own stores its work as a branch in its last turn. One
that fails or is stopped does not, and neither can one whose copy has an open one below
it. A worker then stores the work when it closes the copy, after those below it. Until
then two things wait:

- The result of the agent. It goes to the agent above once the copy is closed, and names
  the branch.
- The next run of the thread. It begins once no run before it has such a copy. The thread
  keeps its place among those that work side by side.

An agent that changed nothing has no branch either. The server cannot tell the two apart,
so this copy is waited for as well.

So that nobody waits for good, a worker gives up after three attempts. The work then stays
in a folder that an event names. A task to close a copy that did not end within ten
minutes is handed out once more, since the queue can have lost it. The same holds for a
task to bring a result in, since the next result of the project waits for it.

## The owner of a project

Each project belongs to one user. That is who entered it, also by taking a chat into a new
project.

- `owner` of a project names the user.
- A user who was removed or switched off while the request came in enters no project.
  The answer is 401.
- `PUT /api/projects/{id}/owner` with a `user_id` gives the project to another user. Only
  the owner does this, and no administrator does it for them. A token does not reach it.
- The next owner has to be active. A project in the archive can be given too.
- No two projects of one owner have the same name, unless one is in the archive. So two
  users can give their projects the same name. When the next owner has a project with the
  name, the one that comes gets a number behind it, as in `cars-2`. The act `handed_over`
  names it in `about`.
- A project in the archive keeps its name when it is given. The name can be taken when the
  next owner takes the project back. The request then has to give another one.
- The credential for the remote is removed with it, since the owner before gave it. The
  next run of a private repository fails until somebody gives a new one.
- The act `handed_over` names both, the one who did it and in `about_user` the one who got
  the project. Giving a project to the own user changes nothing.
- The owner before keeps an access to write in the project. Who had an access before keeps it
  too. An access of the next owner goes, since an owner needs none.
- A user who is switched off keeps the projects. Nothing else happens to them.
- A user who owns a project is removed only together with a next owner for it.
  [Managing the users](#managing-the-users) says how.

## Who has access to a project

A project is private. It is for its owner, and for the users to whom the owner gave an
access.

- An access is to read the project, or to write in it. Who writes can read, and lets the
  agents there work. The owner alone changes the project itself.
- A command of an agent can read the credential for the remote, so who writes can get hold
  of it. Give a credential that reaches this one repository alone.
- Who reads can have the repository packed anew for a download. A project has one pack,
  and the new one takes the place of the one that was there.
- An administrator has no more than others. Who has no access gets the answer of a project
  that is not there.
- A project says in `access` what the one who asks has there: `owner`, `write` or `read`.
  `shared` says whether anybody has an access beside the owner.
- The table `project_members` holds one row for each project and user who has an access.
  `project_changes` keeps who gave, changed or ended one, with the name of the user.
- Two modules hold this rule. `access_at` in `domain/rights.py` says what a user has at one
  project, and `data/storage/project_access.py` says it for a list.
- When an access to a project ends, every live connection of its user closes with the code
  1000. The web interface joins again and loads what it shows anew. A run that the user no
  longer sees then closes with 4404. No news could tell the page, since a user gets none of
  a project that they do not read.

| Request | What it does |
|---|---|
| `GET /api/projects/{id}/members` | lists who has access to the project beside its owner, in the order of the names |
| `PUT /api/projects/{id}/members/{user_id}` | gives a user access. `access` is `read` or `write`. |
| `DELETE /api/projects/{id}/members/{user_id}` | ends the access of a user |

Everybody with access reads the list, and gets 403 for the other two. In all else the three
are like those about [a chat](#who-has-access-to-a-chat). A project in the archive can be
shared too.

## The archive

`POST /api/projects/{id}/archive` puts a project into the archive.

- Nothing is removed, and all of it can still be read. The project takes no thread, no
  task and no message, and the same holds for its console. A thread can be closed there,
  but its result cannot be taken.
- It is refused while a run works or waits in a line, or while something waits for a
  person. A result that a worker or an agent still brings into the start of new threads
  counts as open work too. The answer counts what is open. A run that writes the
  directory of the memory by subject is no open work. It is stopped.
- `GET /api/projects` leaves archived projects out. With `archived=true` they are among
  the others.
- The name is free for another project of its owner. `POST /api/projects/{id}/take-back`
  takes the project out again. When its owner has a project with that name by then, the
  request has to give another one.
- The settings, the files and the credential of an archived project can still be
  changed.

## The list of projects with their state

`GET /api/overview/projects` lists projects with how each one stands.

- A project needs a person when a question or a command waits for one, when an agent is
  paused until a person acts, when the line of a thread is held while runs wait in it, or
  when a person decides on a result. It works when a run is at work, and it is at rest when
  neither holds. One that needs a person can work too. Its `standing` names the first of
  them.
- `state` is `needs_person`, `working`, `at_rest` or `archived`. Without it the list holds
  all projects that are not in the archive.
- `text` is a part of the name or of the description.
- Each project comes with the numbers behind its state. They count its console too, and
  of what waits they count [what waits for the one who asks](#what-waits-for-a-person).
- `by_state` says how many projects each filter would show under the same text.

`GET /api/projects` lists the projects without all this.

## The result of a thread

A thread is closed with `POST /api/threads/{id}/close`. The body `{"take_result": true}`
says that its result is confirmed. A worker then moves the branch that the threads of the
project start from forward to it. That code merges nothing.

- The branch moves only when it holds nothing that the result does not. Otherwise agents
  bring both together first, as described below.
- It moves in every repository without a remote, which is one that began empty. The files
  that are checked out there go along. It stays when that would write over a file that
  somebody changed there and did not commit.
- With a remote the threads start at the branch there. No worker moves it. An agent makes a
  request to merge instead, when the project names its Git server, as described below.
- A result is not taken while a run of the thread works or waits. The answer is 409 then.
- The setting `results` of a project says who confirms a result. With `manual` a person
  does it, and the server takes none from the coordinator, as
  [described below](#a-result-that-a-person-confirms).
- The results of a project are brought in one after the other.

The field `result` of a thread says what became of it. It is missing for an open thread,
unless its result stayed out. A thread that
[was opened again](#a-thread-that-is-opened-again) has the one before in `taken_before`.

| State | Meaning |
|---|---|
| `not_asked` | nobody confirmed the result, nothing follows from it in the project, or a person left it on its branch |
| `waiting` | the work is not stored yet, or a worker is to bring it in |
| `joining` | the branch holds other work, and agents bring both together |
| `brought_in` | new threads start with it |
| `beside` | the branch holds other work, and both could not be brought together |
| `in_use` | the branch is checked out where a person works, or files there are changed |
| `nothing` | the thread left no commit |
| `failed` | no worker could do it |
| `requesting` | an agent writes the text of the request, and the worker pushes the result to the Git server |
| `requested` | a request to merge was made there |
| `pushed` | its branch was pushed there, and a person makes the request |
| `not_requested` | neither of the two could be done |

The field `confirmed_by_user` keeps who confirmed the result when somebody else asks for it
once more. It is null when the coordinator confirmed it.

The field `taken` of the result says whether somebody confirmed it.

`POST /api/threads/{id}/bring-in` asks again for a closed thread. It takes an open one too
whose result stayed out, and closes it. In a project that brings results in, asking confirms
a result that was not taken before. In a project that names its Git server the answer is 409
then, since a request to merge leaves the system and has to be confirmed as such.

`POST /api/threads/{id}/leave-result` leaves a confirmed result that did not arrive on the
branch of its thread. The result stays confirmed, and its state is `not_asked` from then
on. So `bring-in` can still send it. The answer is 409 when the result is none of those
that [wait for a person](#what-waits-for-a-person).

### A thread that is opened again

`POST /api/threads/{id}/reopen` opens a closed thread again, so that it takes further tasks.
No run begins with it, nothing is sent and no branch moves.

- A result that was taken and is where the project wants it stays taken. The thread has it in
  `taken_before`, and `counts_to` there is the place of the last run that it counts for. When
  a thread was opened again more than once, that is the newest one. It holds the work of
  those before it.
- What a later run leaves has to be taken anew, as in any other thread.
- A result that nobody took or that did not arrive is forgotten. Whoever takes the next one
  takes that work with it.
- While a result is on its way, the answer is 409. Nobody can call it back. An archived
  project opens no thread again either.
- When the thread is closed and no run came since, what was taken before counts again. That
  holds when it is closed without its result too.
- At the Git server the next result goes to the same branch. A request that is open there
  moves to the new commit. Otherwise a second one is made, and with `github` a person does
  that. When no run left a commit since, nothing is sent and no agent runs.
- A line that is held stays held. The coordinator gets no notice. Its list of the threads
  says what was taken before, and so does the record that the next run gets.
- The coordinator opens a closed thread again when it enters a task in it. The same holds
  then.

The next run begins with the work of the thread. Once the branch that threads start from
holds that work, it begins there.

### A result that a person confirms

With `results` on `manual` the coordinator checks a result and asks to close the thread with
it, as in every other project. The server does not close it. The thread is marked, and its
result stands among [what waits for a person](#what-waits-for-a-person).

- `checked_at` of the thread says when that was, and `checked_in` names the run of the
  console. The answer of that run says what the coordinator checked.
- The person closes the thread, with its result or without it. What a person writes in the
  console confirms nothing.
- The next task of the thread takes the mark away, whoever enters it.
- The coordinator can still give a thread up by itself. That takes no result.
- The coordinator gets a notice once it is settled what became of the result, as
  [described below](#the-line-of-the-console). So it goes on with what builds on it.

### When the branch holds other work

The server enters a run at the end of the line of the thread. Its agent merges the branch
into the work, solves the conflicts and runs the tests. A worker then lets Git merge the
same two commits, without touching a file, and compares.

- Git comes to the same: the branch moves to the commit of the agent.
- The agent did something else, so there was a conflict or it changed a file on its own: the
  server enters a second run. Its agent reads the code and checks it. The branch moves only
  after a "yes", and only to the commit that was checked. The same happens when the project
  has tests and they could not run.

Each run says in the field `purpose` what it is for: `joining` for the first one, `check`
for the second. The run for the directory of a memory says `directory`, and the one for a
request to merge says `request_to_merge`. Every other run has no word there.

The thread stays closed meanwhile, and the other results of the project wait. Neither a
person nor the coordinator is asked. The comparison needs Git 2.38 or newer at the worker.

When it does not work, the branch stays. The thread is open again and nothing holds its
line. The state is `beside`, the field `reason` says why, and `said` holds what the agent
said. The coordinator gets a notice. A new task sets the result back, and its run goes on
with the work of the thread, not with what the agents made of it.

| Reason | Meaning |
|---|---|
| `no_agent` | the folder of the types has no workflow `bring-together`. The thread stays closed. |
| `not_finished` | an agent failed, was stopped or did not say how it went |
| `gave_up` | the agent could not bring both together |
| `tests_failed` | a test failed after the merge |
| `work_missing` | the commit of the agent does not hold the work of the thread |
| `refused` | the second agent found something wrong |
| `unsure` | the second agent could not say |
| `moved_again` | the branch moved again during each of two attempts |

### When the project names its Git server

A project gets its remote when it is entered, with the field `remote`. The address can be
changed and not taken away.

The field `git_server` of a project says which product runs at its remote: `forgejo`,
`gitea`, `gitlab` or `github`. A project without a remote has none. When the address of the
remote changes, the product goes unless the same request names one. A wrong product can
take a push and make no request, without an error.

A confirmed result becomes a request to merge there. The server enters a run at the end of
the line of the thread, with the purpose `request_to_merge`. The workflow
`request-to-merge` names the type of its agent. The agent spawns nobody, and nothing that it
changes counts.

- It reads the copy of the repository and writes the text of the request. The worker does the
  push. The README of the worker package describes that.
- It has the tool `run_command` alone, whatever its type names, since its text leaves the
  system. A command sees no file of the project. The agent has no network, no
  memory and no skills. For the same reason it gets no record of the thread, nobody can
  write to it while it works, and it asks nobody.
- The request goes to the branch `start_branch` of the project. Without one it goes to the
  branch that the remote named as its own when the work began. A name that no command is to
  hold is refused.
- A result goes only to the server that the project named when somebody confirmed it. When
  the remote or the product changes while the result waits, no run begins. A run that has
  not begun yet pushes nothing then. A person can ask for the request on purpose.
- The branch that is pushed has the lasting name of the thread, also in a project without
  lasting branches. That name holds the one of the project. When the project gets another
  name between two attempts, a second request can come of it.
- The worker looks at the remote what is there. The server compares the commit with the
  confirmed one and the address with the remote of the project.
- With `github` Git makes no request. The branch is pushed, and a person does the rest.
- When a person gives the project another remote while the agent works, the request counts
  as failed. That can also refuse a push that was right, when the address was changed back
  or the agent began a new turn after the change. Asking once more loses nothing.
- Several requests are made side by side.

The field `request_to_merge` of the result holds the number and the address. Nobody looks
what became of the request later.

A run claims no request that it did not make. When the Git server had one at the confirmed
commit before, the reason is `made_before`, and `request_to_merge` names that one. This can
be the request of an earlier run that pushed and was lost before it could say so. With
`gitea` every later attempt ends as `made_before` then. `forgejo` names the request in its
answer to the second push, so that attempt ends as `requested`.

When it does not work, the thread stays closed. The state is `not_requested`, `reason` says
why, and `said` holds what the agent said. The coordinator gets a notice, and the result
stands among [what waits for a person](#what-waits-for-a-person). `bring-in` tries it once
more. It also makes the request for a thread whose result was taken before the project named
its product. `leave-result` leaves it on its branch.

| Reason | Meaning |
|---|---|
| `no_agent` | the folder of the types has no workflow `request-to-merge`, or its type has no workplace of its own |
| `not_finished` | the agent failed, was stopped or did not say how it went |
| `no_request` | the Git server shows no request that holds the result |
| `not_pushed` | the branch at the Git server is not at the commit of the result |
| `remote_silent` | the Git server did not answer |
| `made_before` | a request at the commit of the result was there already, and this run made none |
| `confirmed_before` | the result was confirmed before the project named this Git server |
| `target_refused` | the branch to merge into has a name that no command is to hold. When the server knows that name, no run begins. |

## The console of a project

Every project has a console, a thread in which one agent works, the coordinator. The
[README of the folder `config`](../../config/README.md#the-coordinator-of-a-project)
says which type it has and which tools are for it alone. Whatever its type says, it starts
no agent and has no workplace, no network and no remote. It loses the tools that need a
workplace, such as `run_command`, and `read_page` and `search_web`. In a project without
papers it loses `read_file` and `list_folder` too.

### What a run of the console gets

- The summaries of the runs before it, the newest answer of the coordinator whole, the
  threads of the project with their state, and the list of the notes.
- Whether the project has a repository. The address of the remote or that there is none,
  the branch at which new threads start, and whether a confirmed result moves that
  branch.
- The papers, when the project names some. These are files and folders in the
  repository. The coordinator reads them with `read_file` and `list_folder`, when its
  type names these tools, and nothing else of the repository. It reads the state at the
  branch that the project names. What a thread changed there it sees once that work is
  in the branch.
- At most 100,000 characters in all. When it would be more, the oldest runs are named
  and not told.

### The line of the console

The texts of a person and the notices of the server share the line of the console. A
text goes before the notices that wait there. It does not break off a run that works.

The coordinator does not wait for a thread. When one of its threads comes to rest, the
server enters a notice into the line, and that becomes a run of the coordinator. Its threads
are those that it opened, those in which it entered a task, and those whose result it
checked.

- A thread rests when its line is empty or held.
- A thread that a person closed becomes a notice once it is settled what became of its
  result. When it is closed without its result, that is at once. A result that is to go into
  the start of new threads or to the Git server has to arrive there first.
- A taken result that no worker could bring in becomes a notice too, and the thread stays
  closed.
- The question of a first agent becomes a notice in every thread, unless a person answers
  every question of the project.
- Notices that wait together become one run.
- After ten runs that notices began, the console is held until a person writes to it or
  lets it go on. A notice of a thread that a person closed begins that count anew.
- A project can switch the notices off.

In all other threads persons work without the coordinator. No run begins for what happens
there. The next run of the console takes it along, whoever began that run.

- That is the end of a run that brought the thread to rest, or a result that did not arrive.
  Who closed such a thread is no news. The list of the threads says it.
- Of each thread the newest notice waits, with at most 500 characters of an answer.
- The points that such a thread offers to the memory wait for the same run.
- A run that folds takes nothing along.
- `wakes` at a notice says whether the coordinator was woken for it.

A notice can be past when its run begins. The line that it calls held goes on by then, the
result that did not arrive is on its way again, or the closed thread is open again. The
coordinator is not told of it any more. A run that was to begin for it and has nothing else
to tell ends as `stopped`, without a request to a model.

### Who decides in a project

A project says for two matters who decides: the confirmation of a result, and the answer
to the question of a thread.

| Mode | Who decides |
|---|---|
| `manual` | a person, in every case |
| `auto` | the coordinator, which asks a person when it is unsure. This holds unless the project says otherwise. |
| `ai` | the coordinator, in every case |

The worker writes the mode into the instructions of the coordinator. The server itself
holds two parts of it. With `manual` no question reaches the coordinator, and an answer
of it is refused. With `manual` no result is taken from it either. The modes do not cover a
command that waits for a verdict.

### What needs a person in the run

The coordinator changes links, instructions and attachments, and it removes
files. It does so only in a run in which the owner of the project took part. The owner
began the run, wrote to the coordinator or answered a question of it.

- **What another user writes counts for nothing here.** The coordinator is told that only
  the owner can have it changed. When others took part in the run too, the owner has to have
  named a link that goes or gets another address, and an attachment that is saved. What the
  owner named in an earlier run does not count then.
- **The newest answer counts when it was for the owner alone.** A short yes can mean
  something else when the answer was for another user. An answer to notices was for
  everybody who took part until then, in the console and in the threads that the notices
  tell of. The server does not store for whom the coordinator entered a run in a thread.
- **What opens something new, or cannot be taken back, takes more.** A new address has
  to stand in what the owner wrote, or in a question or the newest answer that the
  owner got. The same holds for the name of a file that is to go. With the owner alone in
  the run a text of an earlier run counts as well. When others took part too, it has to be
  one of this run. The newest answer is one when the owner began the run.
- **The instructions of the project reach every agent of every later run.** So the exact
  words have to have stood before the owner in this very run, those that come and those
  that go: in what the owner wrote, in a question that the owner answered, or in the
  answer that the task of the run replies to. What goes is made of whole sentences or
  whole lines, and a sentence that goes over several lines counts as one. The coordinator
  gets the earlier text back. It stands in the timeline of the run and nowhere else.
- **A link cannot lead into the network of the workers through the coordinator.** One
  that gets a new address loses the mark for that.

### Summaries and notes

The coordinator writes the summary of a run together with its answer, with at most 1,000
characters. `OFFICINA_SERVER_SUMMARY_OF_RUN` sets another limit. A model cannot count
characters, so the server takes up to a quarter more. It refuses a longer one and cuts
none. When a run left no summary, its text and its answer stand in for it.

When these texts pass 6,000 characters together, the server enters a run of the console
that folds the oldest into the summary of the conversation. It does so when nothing
waits in the console.

- In that run the coordinator first writes its notes and marks points for the memory of
  the project. These points are only offered, and its next run decides on them.
- Then it writes the summary, with at most 4,000 characters and the same quarter. The
  later runs get it in front of the summaries that stayed. Until then they get every
  summary.
- A fold that fails holds nothing up. It is tried again after the next run.
- `OFFICINA_SERVER_SUMMARIES_OF_RUNS` and `OFFICINA_SERVER_SUMMARY_OF_CONVERSATION` set
  other limits.

The notes are points of the memory that the coordinator keeps for its later runs. It
writes one with `write_note`. It reads a note, words it anew and takes it back with the
tools for points, by its number. A run gets the list of the notes with the first line of
each, and the one that was changed last comes first. A project has up to 30 of them. One
has at most 8,000 characters, and all together have at most 60,000. A person can read
and change them too. No other agent gets them.

## What waits for a person

| Path | What it lists |
|---|---|
| `GET /api/waiting` | the questions and the commands of the agents |
| `GET /api/waiting/lines` | the threads whose line is held while at least one run waits in it, with the run that holds it, why, how many runs wait and since when |
| `GET /api/waiting/pauses` | the agents that are paused until a person lets them go on, with the reason and since when |
| `GET /api/waiting/results` | the results on which a person decides. No run waits for them. |
| `GET /api/waiting/points` | the points for the memory of a project that a person decides on. No run waits for them. |

Each holds what waits for the one who asks.

- A question, a pause, a line that is held and a result wait for everybody who lets the
  agents of the project or the chat work. That is the owner, and who has an access to write.
- A command waits for the owner alone. So does a point, which is about a project.

Who only reads a project or a chat has nothing of it in these lists. The list of the
projects counts by the same rule, and so do its filter `needs_person` and the filter
`waiting` of the threads. What a thread and a run say themselves is the same for everybody
who reads them. So the numbers at a thread count what waits there, whoever decides on it,
and an agent names its question or its command.

Each begins with what waits longest, and each takes a `project`. The live connection of
the lists sends one change, `waiting`, for the first four, and `memory` for the last.
The line of a console counts too, also when it is held since too many runs began with
notices. A line that is held with no run behind it is in no list, since it holds nobody
up.

A result waits for one of two reasons, and `result_state` names it.

- `to_confirm`: the coordinator checked it, and [a person confirms
  it](#a-result-that-a-person-confirms). The thread is open. The person closes it, with its
  result or without it. `checked_in` is the run of the console in which it was checked.
- `not_requested`, `in_use`, `failed` or `beside`: somebody took it, and it did not arrive.
  The thread is closed. `reason` says why, and `said` what the agent said. `bring-in` asks
  for it once more, and `leave-result` leaves it on its branch. Both take it off the list. A
  result with the reason `made_before` does not wait, since the Git server has its request.
  Neither does one of a project in which nothing follows from a confirmed result.

`moves_work` says whether work goes somewhere when the person takes the result. It goes to
the Git server that `git_server` names, or into the branch that threads start from. No result
of a project in the archive waits. The list of the projects says how many wait, in
`results_waiting`.

## A long history of an agent

A worker compacts the history of an agent when it has become long. The README of the
worker package says how. A person can ask for it earlier:

- `POST /api/agents/{agent_id}/compaction` asks the agent. The field `keep` says in at
  most 1,000 characters what the summary has to hold. It can be left out. It holds for
  every later summary of the agent too, until a person asks again. Asking without it takes
  the old words away.
- `DELETE /api/agents/{agent_id}/compaction` takes that back.
- The agent does it before its next request to its model. The wish wakes no agent that
  waits. A second wish takes the place of the first.
- The server refuses it with the status 409 for an agent at its end, for a run that folds
  the talk of a console, and for an agent that did nothing since its beginning or since
  its history was compacted. It refuses to take a wish back that the agent has begun with.
- An agent carries the wish as `compaction_wish`. Its field `begun` says whether the agent
  is at it. `compacts_at` is the size of the context at which it compacts by itself.
- When the agent ends before, the event `compaction_not_done` says so.

The coordinator folds the summaries of a console by itself when they have become long,
as [above](#summaries-and-notes).
`POST /api/projects/{project_id}/console/fold` has it done now, also when they are short.
It takes the same field `keep` and answers with the run that folds. That run carries
`entered_by` as `person` and the field `keep`. The server refuses it with the status 409
while a run of the console works or waits, for a project in the archive, and when no run
is left that was not folded. A line that a failed run holds goes on with it.

## The points of the memory

The memory has three levels: an agent, a thread and a project. An agent writes into its
own alone. The [README of the folder `config`](../../config/README.md#the-memory) names
the tools for it and says how far each type reads.

- When an agent ends, the one that spawned it gets its points beside the answer and
  decides on each. What it takes in becomes a point of its own and names the one that it
  was made from. What it leaves stays stored and goes no further. An agent hands its
  points up once.
- An agent that is about to end is reminded once of the points that it did not decide
  on.
- At every end of a run, also when it failed or was stopped, the points of its first
  agent go into the memory of the thread. A thread that comes to rest offers its points
  to the project.
- A point has a number. An agent that may not read it gets the same answer as for a
  number that does not exist.
- A point has at most 600 characters, a reason 400 and a line 120. An agent marks at
  most 20 points in one turn. `OFFICINA_SERVER_POINTS_PER_TURN` sets another limit.
- `OFFICINA_SERVER_POINT_KINDS` names the kinds that are in use. The kind `question`,
  for a question that stays open, is in use only when it stands there.
- A text that has the form of a password, a token or a key is refused. A secret of
  another form is not recognized.
- What an agent gets of the points of others is marked as information. That does not
  keep every model from following it.

| Path | What it returns |
|---|---|
| `GET /api/runs/{id}/points` | the points of all agents of a run, the oldest first, also those that went no further |
| `GET /api/threads/{id}/points` | the points of a thread, the oldest first, also those whose place another one took |
| `GET /api/projects/{id}/notes` | the notes in use of the coordinator, the one changed last first. No other list has them. |
| `GET /api/points/{number}` | one point, and in `originals` what it was made from, down to the first one |

- Each point has `steps`: what was done with it, by whom, in which run, when and why. A
  step that changed the words has the earlier ones in `words_before`.
- Settled findings do not go along, neither to the agent above nor to the thread. A
  point that corrects one of the thread takes its place there.
- `above` says what the level above did with a point that it was handed. An agent has
  `taken_in` it, `left` it or is `undecided`. The first agent of a run has its points
  `handed_on`. It is missing when the point was not handed up.
- `taken_in_as` is the number of the point that was made from it one level above. Of
  several the newest one counts.
- The lists of a run and of a thread are whole without `most`. With it at most so many
  come, and `after` is the number of the last point that the reader has. When as many
  come as `most` says, more can follow.

## The memory of a project

A thread that comes to rest offers its points to its project. The coordinator decides on
them, or a person when the project has `memory` on `manual`. The coordinator can leave a
single one to a person.

| Request | What it does |
|---|---|
| `GET /api/projects/{id}/points` | lists the points of a project in pages, the newest first |
| `GET /api/projects/{id}/memory/directory` | says what an agent gets of the entries right now |
| `POST /api/projects/{id}/points` | writes an entry, which is in use at once |
| `POST /api/points/{number}/decision` | takes an offered point in or leaves it out |
| `PATCH /api/points/{number}` | changes the words, the kind or the pin of an entry in use, or the words of a note |
| `POST /api/points/{number}/block` | keeps a point from every agent |
| `POST /api/points/{number}/use-again` | puts a point to use that is out of date or was left out |
| `POST /api/points/{number}/undo` | takes the newest decision on a point or a note back |
| `POST /api/projects/{id}/notes` | writes a note for the coordinator |
| `POST /api/points/{number}/take-back` | takes a note back, which stays stored |

- The list takes `state`, `kind`, `pinned`, `thread_id` and `text`. `by_state` and
  `by_kind` count under the other filters of the request.
- The first decision on an offered point holds. A later one gets the status 409 and reads
  what was decided, by whom and why.
- A finding of a thread that a later run settled or dropped is not offered. An offer
  that nobody decided on yet is taken back.
- The coordinator gets the offers with its run. What it marks itself goes into use at
  the end of its run. A person decides on it when it has the words of a point that a
  person left out or still decides on. What it marks while it folds the conversation, or
  in a run that failed or was stopped, is only offered.
- `entries` holds the entries whose place a point takes when a person puts it to use. They
  are out of date after `take` or `use-again`, unless `both_hold` is set. A point that
  waits for a person has it, and so has the answer for a single point.
- `line` says in at most 120 characters what a later agent needs an entry for. A person
  gives it with an entry, a change or a decision. It can be empty. A note has none.
- `took_place_of` holds the numbers of the points of its level whose place a point took.
- What is blocked or out of date in the project is so in its thread too.
- An undo takes back everything that the decision did. It is refused when one of the
  points changed once more since. What became of a finding in its thread does not count,
  and it stays. A point that is offered again waits for a person. An entry that a person
  wrote is left out then.
- `characters` is what an entry takes of the `pinned_size` of its project, and
  `pinned_characters` of the list what all pinned ones take. A pin or a change beyond that
  is refused, and so is a smaller `pinned_size`. An entry that takes the place of a pinned
  one gets the pin when it fits.
- A later run of a thread can settle or drop a finding that is an entry of the project
  already. The entry stays as it is, since no agent of a thread changes one. Each run of
  the coordinator that does not fold is told of it until the entry is out of date.
- `work_missing` says that the result of the thread of an entry is `not_in` yet, or that
  the thread was `given_up`. An agent that gets the entry is told the same in words.
- The pinned entries come with the task of every agent whose type reads the project, as
  many as fit into `pinned_size` characters. Behind them comes a directory of the other
  entries in use, the newest first, up to `directory_size` characters. It has the number,
  the kind and the `line` of each. The points of its thread come in the same way, up to
  `thread_points_size` characters. A point without a line shows the first line of its
  text. The text says how many more there are, and how many points the agents above hold.
  The event `agent_started` keeps it in `from_memory`.
- `memory/directory` holds the lines of that directory with the `size` they take and the
  `most` they may take. `whole` counts the pinned entries that come in full, and `left_out`
  the entries that did not fit. The points of a thread are not in it.

### The directory by subject

When the lines of the directory do not fit into `directory_size` characters, the server
lets an agent sort them by subject.

- The server enters a run with the `purpose` `directory` when the entries in use changed,
  their lines do not fit, and no such run works or waits. It looks after each act of a
  person on an entry and at the end of each run of the project. What a run changed counts
  once that run has ended, so ten changes of one run cause one run. A smaller
  `directory_size` alone enters none.
- The type of its agent is `directory-writer`. The server takes from it every tool, the
  network, the workplace, the skills and the memory, whatever the file of the type says.
  Without that type nobody writes a directory, and the log says so.
- A run that failed or was stopped is not tried again by itself. The next change enters a
  new one.
- The agent gets the lines of all entries and the directory before when it begins, and
  its task names the size. A change that came until then enters no further run.
- It ends its run with `subjects`. Each has a name, a sentence and either the numbers of
  its entries or words that find them. The server refuses numbers that are not in use,
  words that find nothing, the form of a secret and a text above `directory_size`, and
  names up to 15 faults in one answer. For a text that is too long it says how many
  characters are too many and how long each subject is. The agent can try again four times.
- Once in a run the server also refuses subjects only because they leave entries out. It
  says how many entries belong to no subject and names at most twenty of them. It does not
  do so after three refusals, so that the agent keeps a try. A text that is too long is
  refused anyway, and the answer then names such entries each time. When the directory is
  written without them, the answer of the run says so. An entry that came or changed since
  the agent began does not count. While a subject has a fault of its own, nothing is said
  of this.
- The server writes the text from the subjects and keeps both. From then on an agent gets
  this text in place of the lines. Below it stand the lines of the entries that came or
  changed since, up to `directory_size` characters once more, then the number of the
  others and the entries of the text that are no longer in use.
- When a person blocks an entry that the writer was told of, the text counts no more,
  since it can hold the words of the entry. The agents get the lines until the next text is
  there, and its writer does not get the one before.
- When the lines fit again, an agent gets the lines. With a `directory_size` of 0 there is
  no directory, and no run is entered. A smaller size does not shorten a text that is
  there. It holds from the next one on.
- `memory/directory` shows it as `by_subject`, with the run that wrote it, its model and
  its tokens. The server knows no prices. The requests of the run carry the mark of the
  project, so the gateway counts their costs there. `lines` and `left_out` then speak of
  what changed since. `out_of_use` names the entries of the text that are gone,
  `being_written` says that a new one is on its way, and `failed_run_id` names the newest
  run when it failed or was stopped.
- The runs stand in a thread of the kind `upkeep`, which the project gets with the first
  one. No list of threads or runs, no search and no overview shows it, and the counts of a
  project leave it out. A run is read under its own address. When the project is archived,
  the server stops the run that waits or works. The directory that was there stays. Nobody
  enters a run there or closes the thread. It takes no place among the threads at work,
  its line is never held, the coordinator is not told of its end, and nothing of it is
  offered to the memory.

### The archives

| Request | What it does |
|---|---|
| `GET /api/projects/{id}/memory/archive` | says how full the archives are and what each clearing would remove |
| `POST /api/projects/{id}/memory/archive/clearing` | removes that. It cannot be undone. |

- The archives hold every point of an agent that ended, the points of closed
  threads, and the notes that were taken back. The entries of the project are not among them.
- `size` counts bytes: the words of a point, its reason, what it rests on, the question
  about it, and what is kept of every step with it. The earlier wordings are among that.
- The archives are `full` when `size` reaches the `archive_size` of the project. That
  stops nothing. `archive_full` says so in the list of projects.
- `unreferenced` removes the points of agents that no chain of references leads to, and
  the notes that were taken back.
  `with_originals` also removes the originals that only an entry out of use or the
  memory of a closed thread refers to. What loses its original says so in
  `original_removed`.
- Nothing goes that an entry in use or an offered point was made from, over all steps.
  Nothing goes of a thread that is open, that has a run which did not end, or whose
  result is on its way. The console is never closed, so nothing of it goes but notes
  that were taken back.
- A point of a closed thread that no entry was made from stays.
- A person can ask later once more to bring the result of a closed thread in. An agent that
  does so finds what the clearing left of the memory of that thread. The work itself lies
  in the branch.
- `seen` names the points that would go. The clearing takes it back. When other points
  would go by then, nothing is removed and the answer has the status 409.
- An undo skips a removed original. The decision before it can be taken back, and the
  entry stays without its original.

## What a later run of a thread gets

The first agent of a later run gets a record of the runs before it in the thread, in
front of its task. The server writes the record, and no model shortens it.

- It holds what each run was asked and answered, the files that it saved and the branch
  in which its work lies.
- The newest answer and the newest task of a person or a coordinator are in it whole, up
  to 4,000 characters each, as far as the record has room. The middle of a longer one is
  left out.
- When the record gets too long, the oldest runs are left out. It says how many.
- With the tool `read_run` the agent reads an earlier run whole.
- A run of a console gets the summaries of its coordinator in its place, as
  [above](#the-console-of-a-project). A run that makes a request to merge and one that
  writes the directory of a memory get none.

## Threads in pages

`GET /api/projects/{id}/threads/page` lists the threads of a project without its console,
the one that was opened last first.

- `state` is `open`, `closed`, `working`, `waiting` or `outside`. A thread can fit more than
  one of them.
- `waiting` leaves the threads in which something waits
  [for the one who asks](#what-waits-for-a-person). That is a question, a command or a
  pause, a line that is held while runs wait in it, or a result. The `standing` of a thread
  with such a line is `held`. That of a thread whose result the coordinator checked is
  `to_confirm`. How a thread stands is the same for everybody.
- `outside` leaves the threads whose work new threads do not start with, and that nobody is
  bringing in. That is a closed thread that left a commit, unless its result is brought in
  or on its way. A commit that was brought in before the thread was opened again does not
  count. An open one is there when its result stayed out. Only a project that moves its
  start has such threads. The list of the projects says how many, in `threads_outside`.
- `opened_by` is `person` or `coordinator`, and `title` is a part of the title.
- `most` says how many threads the answer holds at most, 20 without it. `after` is the id
  of the last thread that the reader has. The older ones follow.
- Each thread comes with how it stands, its last run and the numbers of its runs and of
  what waits in it.
- `by_state` and `by_opener` say how many threads each filter would show under the other
  filters of the request.

`GET /api/projects/{id}/threads` lists all of them, the console included.

`GET /api/runs` lists the runs in pages too, the newest first. `most` is from 1 to 200, and
without it at most 100 come. `after` is the id of the last run that the reader has. With
`at_work` all runs that work or begin next come when `most` is missing.

## The search

`GET /api/search?text=...` finds projects by name and description, and threads and chats by
title. It does not look into tasks or into what agents wrote.

- The answer has a group for each kind, `projects`, `threads` and `chats`. A group holds
  its `hits` and says with `more` whether there are others.
- `most` says how many hits a group holds at most, 10 without it.
- Each user finds what they have access to, the chats of others included.
- What belongs to the archive is found too. It comes last and says `archived`.
- The console of a project is no hit.

## The settings for all projects

- `GET /api/settings` shows them and `PUT` on the same path sets all of them at once. What
  the request leaves out goes back to its first value.
- `writing_rules` has at most 4,000 characters, as the instructions of a project. Every
  agent gets them behind the text of its type and in front of the instructions of its
  project. It is told that the project counts where the two differ. The server does not
  compare them.
- `answer_language` is a short text, such as "German", with at most 60 characters. Only an
  agent whose type says `talks_to_person` gets it. An agent keeps the type with which it
  began, so a change of that file counts for later ones.
  The agent is told that this language comes before what the text of its type says about
  the language.
- An agent gets a changed text with its next turn.
- A user can write a text for the own agents, see [the sign-in](#the-sign-in). It stands
  behind the writing rules and in front of the instructions of the project, which count
  where the two differ. Every agent of a run gets it that this user started. A run that the
  coordinator or the server started has none, and no name of a user goes to a worker.
- `new_project` holds the values with which the form of a new project begins: `results`,
  `questions`, `memory`, `pinned_size`, `thread_points_size`, `directory_size`, `archive_size`, `skills`,
  `coordinator_model`, `notices`, `threads_at_work` and `lasting_branches`. They mean what
  they mean in a project. The server gives them to none by itself. A project that is
  entered over the API keeps the values of the request, and one that exists its own.
- Every user reads them, and so does a token. Only an administrator changes them, and no
  token does.
- `by_user` and `changed_at` say who changed them last and when.

## The chats

A chat is a talk of a person with one agent, without a project. In the store it is a thread
of the kind `chat`, and it is the only thread without a project.

- A chat belongs to the user who began it, and that user can
  [give others access](#who-has-access-to-a-chat). For everybody else it does not exist,
  and neither do its runs, its files, its points and what waits in it. Each request for
  one of them answers as for an id that nobody has. An administrator sees no more than
  others.
- A list, a count and a search leave out what is of a chat that the user does not read.
  So does a live connection, which knows who asks.
- A chat that moved into a project is there for all who read the project, with all its
  runs and files.
- Each text of a person is a run in the line of the chat. A text that comes while the agent
  works waits. The next run begins when the one before it has ended, also when that one
  failed or was stopped. A chat is never held.
- The type `chat-partner` answers. Without it the server does not start. The agent works
  alone. It has no workplace, no memory and no commands, whatever the file of its type says.
- The agent gets the texts of the chat with every turn, the oldest first. A text that got no
  answer is among them. One that was taken out of the line before an agent began is not.
- With an answer goes a line on what the agent used for it: the names of the tools whose
  calls succeeded, how often it called each, and the names of the files of the chat that it
  read. The server writes it from the stored events. It names at most ten tools and ten
  files. No other argument of a call stands in it, and no result.
- When the texts together have more than 60,000 characters, the server enters a run that
  folds the oldest half into a summary of at most 4,000 characters. It does so when nothing
  waits in the line. The later runs get the summary and the texts behind it. `runs` holds
  every text, and the run that folded names with `folds_to` the last run that it folded and
  with `conversation` the summary. When it fails, the chat goes on with all texts, and the
  next answer has another run fold them.
- One turn carries at most 100,000 characters and 1,000 texts of a talk. Of a longer one the
  oldest are left out, and the agent is told so.
- An agent of a chat can read a page that a search in any run of the chat returned.
- Nobody writes to the agent of a chat beside the line. The next text belongs into the chat.
- The first line of the first text becomes the title, with at most 80 characters.

| Request | What it does |
|---|---|
| `GET /api/chats` | lists chats in pages, the one with the newest text of a person first |
| `POST /api/chats` | begins a chat with its first text |
| `GET /api/chats/{id}` | returns a chat with all its runs, the oldest first |
| `PATCH /api/chats/{id}` | gives a chat another title |
| `POST /api/chats/{id}/runs` | enters the next text |
| `POST /api/chats/{id}/move` | takes the chat into a project |
| `GET /api/chats/{id}/members` | lists who has access to the chat beside its owner, in the order of the names |
| `PUT /api/chats/{id}/members/{user_id}` | gives a user access, or changes it. `access` is `read` or `write`. |
| `DELETE /api/chats/{id}/members/{user_id}` | ends the access of a user |

- `whose` says whose chats the list holds. That is `own`, also without it, or `shared` for
  the chats of others to which the reader has access. `by_whose` counts both under the
  title that was given, of every age. `opened_by_user` names the owner of each chat.
- `age` filters the list by the newest text: `today`, `week` or `older`. A week is the last
  seven days, today included. The answer counts what each filter would show under the title
  that was given.
- `day_began` says when the day of the reader began, as a time with a zone. Without it the
  day of the server counts.
- `after` is the last chat that the reader has. One that got a new text meanwhile stands at
  the front again, so a reader that goes through all pages can miss it there.
- For the requests of threads a chat does not exist. The search finds it by its title, in a
  group of its own.

A chat goes on in a project when a person moves it there. It is a thread of the project from
then on, with the same id, the same title and all its runs. There is no way back.

- The request names a project with `project_id`, or a new one with `new_project`. A new one
  has a name. `makes_repository` asks for an empty repository, and `remote` for one from a
  Git server. A project with an empty one gets no remote later. The project and the move
  are one step, so none stays behind when the chat cannot go.
- The user has to own the project, or to write in it. For one that the user only reads the
  answer is 403.
- Every access to the chat ends with the move. Those to the project say from then on who
  reads it.
- The server refuses it with 409 while a run of the chat works or waits, for a project in the
  archive, for a name that another project of the user has and when the project cannot take
  the files of the chat.
- The thread gets a short form from the title that is free in the project. `from_chat` says
  after which run it left the chats, and when.
- The agents of the next run get the instructions, the repository and the memory of the
  project. The first one gets the record of the thread as in every thread. The record says that
  the thread began as a chat. When the chat was folded, its summary takes the place of the runs
  that it sums up. It has up to 6,000 characters of its own.

### Who has access to a chat

A chat is private. It is for its owner, and for the users to whom the owner gave an
access.

- An access is to read the chat, or to write in it. Who writes can read too, enters the
  next text, stops a run and ends a pause of the agent. That counts for the runs of the
  other users as well. The owner alone decides on a command, renames the chat, moves it
  and shares it.
- A chat says in `access` what the one who asks has there: `owner`, `write` or `read`.
- The agent does not tell the texts of two users apart yet. A run names in
  `entered_by_user` who wrote its text, and no agent learns that.
- Everybody with access reads the list of the users who have one. A token reaches none of
  the three requests about them.
- The server refuses with 409 to give access to the owner, and to a user who is not there
  or is switched off.
- A user who is switched off later keeps the access. The owner can end it.
- While the owner of a chat is switched off, the chat is out of sight for the others. Once
  the owner is removed it stays so.
- `shared_at` says since when the user has access. It stays when `access` changes.
- It changes nothing to give the access that is there, or to end one that is not there.
- Nothing keeps who had access before.
- A new access, another one and the end of one are news for those who read the chat. Each
  sends the change `thread` with the id of the chat.
- A user who does not see the chat any more gets no such news. Every live connection of
  the user closes, as with [a project](#who-has-access-to-a-project).

## The files of a project

A project has files beside its repository. What a person gives is an attachment, and what
an agent saves is a result. The coordinator adds and changes an attachment too, when the
owner of the project asks for it. The server keeps both in PostgreSQL.

- A name is one word with an ending, such as `fees.csv`. Saving under a name that
  exists makes a new version, and the earlier ones stay.
- A new name that differs from one of the project in capital letters alone is refused.
  Many machines take the two for one file.
- The first version of a name decides on which side all of them are. The field
  `belongs_to` of a file says `attachments` or `results`, and each version holds it. A name
  that was removed is free for both.
- `POST /api/projects/{id}/files/{name}` saves the body of the request. `GET` on the
  same path lists the versions, and `/content` behind it hands one out. `DELETE` removes
  the file with all versions. `GET /api/projects/{id}/files` lists the newest version of
  each file, of both sides together.
- `GET /api/projects/{id}/attachments` and `GET /api/projects/{id}/results` give the newest
  versions of one side in pages. All of their parameters can be left out:
  - `text` holds words that all have to stand in the name, in any order. Upper and lower
    case are the same. For a result the title of the thread that saved it counts too.
  - `group` is `picture`, `document`, `table`, `text` or `other`. The ending of the name
    decides.
  - `order` is `newest` or `name`. Without it what was saved last comes first.
  - `skip` says how many files to pass over, and `most` how many to return. That is 20
    without it and at most 100.

  The answer says in `more` whether others follow. `total` counts all files of the side.
  `by_group` counts those that hold the words, for every group.
- A person removes a file. The coordinator of the project can do so when the owner took
  part in its run and the name of the file stood before the owner.
- A removed file is kept for 30 days with all its versions. No agent sees it, and its name
  is free for another one.
  - `GET /api/projects/{id}/removed-files` lists them in pages, the one removed last first.
    `belongs_to` leaves those of one side. `text`, `skip` and `most` mean the same as above.
    `total` counts those that fit. `name_taken` says that a file has the name by now, and
    `gone_at` until when it can come back.
  - `POST /api/projects/{id}/removed-files/{removed_id}/bring-back` brings one back with all
    its versions, on the side where it was. The body can give it another `name`. The answer
    is 409 when the name is taken.
  - `DELETE /api/projects/{id}/removed-files/{removed_id}` deletes it for good.
  - No tool of an agent does any of this.
  - The server deletes what is older at its start and once an hour.
- The coordinator saves an attachment, or gives one a new version, when the owner took part
  in its run. The field `by_coordinator` of a version says that it did. The name of a
  result it cannot take for that.
- With `belongs_to=results` the `POST` gives a result a new version. Without it the file is
  an attachment. The answer is 409 when the name belongs to the other side, and 404 when a
  person means a result that is not there.
- The server hands no file to an agent whose type names no tool for it, and takes none
  from it. Which files there are it tells every agent of the project.
- No other agent changes an attachment. A worker that saves under the name of one is
  refused, also when a person was faster between two parts of its file.
- A result can be a copy of a file in the repository. The field `copy_of` of a version
  holds the path there. An agent saved it from its working copy then. The two do not
  follow each other. What a person saves has no path, and neither has a text that an agent
  wrote.
- No text of an agent becomes the next version of a copy, since the change would not reach
  the repository. A worker says of each file whether it lay in the workplace of the agent.
  Such a file can become the next version. Anything else is refused, also when the copy was
  faster. A person can give a copy a new version.
- A file has at most 20 megabytes. All versions of all files of a project have at most
  1000 megabytes together. Removed files count until they are deleted.
- A file is handed out as a download of plain bytes, whatever is in it. So no browser
  runs a script in it as a page of this server. A picture has its media type, so that a
  page can show it: PNG, JPEG, GIF, WebP and SVG. It is a download all the same.
- `GET /api/projects/{id}/download` hands out the project as a ZIP archive. It holds the
  newest version of each file, in the folders `attachments` and `results`. The file
  `project.md` in it holds the description, the links and the instructions.
  - The earlier versions of a file are in `older-versions`, in the folder of its side and
    in one of its name, as `version-<number>` with the ending of the file. A file that was
    removed is in `removed/<number>-<name>` with all its versions, as long as it can be
    brought back. `files.md` lists every version with its size, who saved it, when, and its
    place in the archive. Of a removed file it says who removed it and until when it can
    come back. A file goes along as it is, and nothing in it is struck.
  - `project.json` holds every setting of the project, in the form of
    `GET /api/projects/{id}` for the one who takes it along. It says whether there is a
    credential for the remote and who set it. The credential itself is in no file.
    `changes.md` tells what persons did with the project itself, as
    `GET /api/projects/{id}/changes` does, the first change first.
  - The memory is in the folder `memory`, with a Markdown file for each point. These are
    the entries of the project and the points of its threads and of single agents, in every
    state, and the notes of the coordinator. A file says at its top whose the point is and
    whether it is in use. At its end stands what was done with it, with the earlier words.
    `memory/directory.md` is the directory by subject. What a clearing removed is gone.
  - The histories are in the folders `threads`, `console` and `upkeep`. A thread has the
    folder `threads/<short name>_<id>`. `thread.md` in it holds what was said. For each run
    that is the task, what the server told it, the messages of persons and what became of
    them, and the answer or why it failed. It names the files that came with the task and
    those that the run saved, and the users who did something. `console/console.md` and
    `upkeep/upkeep.md` hold the same for the console and for the runs that keep the project
    in order.
  - Each run has two more files there. `run-<number>.md` tells its steps in words, with a
    call and its result in one line. `run-<number>.jsonl` holds every event, one in each
    line, in the form of `GET /api/runs/{id}/events`. What an agent sent to its model, word
    for word, is not in the archive.
  - Nothing looks for a secret in an event when the server stores it. What has the form of
    a password, a token or a key is struck in the histories on their way into the archive,
    and a mark stands in its place. `project.md`, `project.json` and `changes.md` are
    treated in the same way. What is stored stays as it was. A secret of another form is
    not known and goes along.
  - The files of the repository are in the folder `repository` when a pack of it is ready.
    A link stays a link, and a file that can be run stays one. `project.md` names the
    branch, the commit and its day then. Otherwise it says that the repository is not in
    the archive.
  - The archive is packed while it is sent. The server holds one or two parts of a file at
    a time, and no header says how large the archive is.
  - Of the histories the server holds a hundred events at a time, and the steps of one run
    in words. In a trial with 120,000 events in 200 runs, about 150 megabytes, that took
    about 6 megabytes of memory and a minute. With 900 megabytes of files beside them it
    took about 14 megabytes and a minute and a half. One run with 24,000 events took about
    25 megabytes.
  - The days and the times of the files are in the zone of the machine of the server. In a
    container that is the zone of `TZ`. The files of the repository keep the times of the
    pack, and a time with `UTC` behind it is in UTC. A time in the histories names its zone,
    such as `(UTC+01:00)`. The files with every event have their times in UTC.
  - The server holds the list of the files in the archive as a whole. In a trial with
    100,000 files in the repository that took about 120 megabytes of memory.
  - A file that is removed during a download is still in the archive. When one is deleted
    for good, the download breaks off. The archive then lacks its end with the list of its
    files.
  - An archived project can be downloaded too.
- `GET /api/projects/{id}/results/download` hands out the results alone as a ZIP archive, in
  the folder `results`. It is packed while it is sent as well. Without results it is empty.
- `POST /api/projects/{id}/repository-pack` asks a worker to pack the repository of a
  project, and `GET` on the same path tells how it stands. It is `waiting`, `packing`,
  `ready` or `failed` with a `reason`. Without a pack the answer is `null`.
  - A pack holds files without their history. Without a body these are the files at which a
    new thread would start. With `{"kind": "branch", "name": "main"}` a person chooses
    another state. `kind` is `branch`, `tag` or `commit`. The name of a commit is its hash,
    or at least the first 7 characters of it. `wanted` in the answer says what was chosen.
  - For a project with a remote every state is the one that an agent fetched last, which can
    be older than the remote. No worker gets the credential of a project for a pack.
  - `states` names the branches and the tags that can be chosen, at most 200 of each, the
    newest first, and how many more there are. Each worker that packs the repository tells
    them before it packs, also when the pack fails then. `told_at` is that time. Until the
    first pack it is `null`.
  - A branch and a tag have to stand in that list. Otherwise the answer is 409. Whether
    there is a commit is found by the worker, and a pack without one is `failed`.
  - While one state is being packed, the answer to a request for another one is 409.
  - `left_out` names what of the commit is not in it. That is a repository inside of this
    one, a link that leads out of it, or a name that is not safe to unpack.
  - The server reads the names in a pack when its last part arrives. With a name that would
    not land in the folder `repository` the whole pack is `failed`. That holds also when an
    entry carries a second name, and when the pack cannot be read. A worker writes no such
    pack, so then something is wrong with it.
  - The answer is 409 without a repository, and before the first run of the project.
  - A project has one pack. A new one takes the place of one that ended. A download of the
    one before breaks off then.
  - A pack has at most 200 megabytes, and its files at most 2 gigabytes before they are
    packed. It lies in the database in two tables of its own, and does not count among the
    files of the project. It is deleted after 24 hours.
- `GET /api/projects/{id}/repository-pack/folder?path=<path>` tells what lies in a folder of
  the pack that is ready, one level alone. Without `path` it is the top. The answer has the
  commit, its day and the branch, and it is `null` when no pack is ready.
  - At most 1000 entries of a folder are named, the folders first. `more` counts the others.
  - A file has its name, its `kind`, its size and `link`. A link is named and not handed out.
- `GET /api/projects/{id}/repository-pack/file?path=<path>&commit=<commit>` hands out one
  file, in the same way as a file of the project. Only the parts of the pack in which the
  file lies are read. The commit is the one that the folder names. So an address stands for
  the same bytes at any time. The answer is 404 when another commit is packed by now.
- `GET /api/projects/{id}/repository-pack/content?commit=<commit>` hands out the pack as a
  ZIP archive, as the worker made it. The files lie at its top, without a folder around them.
  The name of the archive has the project, the branch or the tag, and the beginning of the
  commit, such as `parking-main-0123456.zip`.
  - A worker that is lost leaves its task to another one. After three attempts, or three
    hours after it was asked for, a pack has failed. A pack of which nothing was heard for
    30 minutes waits again.
  - To ask for a pack needs the right to read the project, and so does the download. So who
    reads a project can take the files of its repository along.
- A worker hands a file over in parts of 500 kilobytes, one request for each, and reads
  one in the same way. It can do so for the project of an agent whose turn it has. A
  file whose last part is missing is seen by nobody. The next save in the project
  removes it after an hour.
- A worker can say from which version it made a new one. The file is saved only when that
  is the newest version still. With 0 the worker says that the name is new. Then the file
  is saved only when the project has none of that name.
- A worker is told of at most 500 files. It can ask for one file by its name, and that one
  is found however many there are.
- The kind of a file follows from the ending of its name. Nobody looks inside.
- Each run of a thread says what it saved. When the console hears that a thread has ended,
  the notice says what the thread saved since the end before. A run that another one follows
  in the line ends without a notice, so its files come with the next one. A file that was
  removed is missing at both.

## Files that go along with a text

A person sends files together with a text: the task of a run in a thread or in the console,
a text of a chat, a message to an agent and the answer to a question. The files come first,
one request each, and the text names their ids in `attachments`.

| Request | What it does |
|---|---|
| `POST /api/files/{name}` | takes the body as a file that waits for its text, and returns its id |
| `DELETE /api/files/{id}` | removes a file that still waits |
| `GET /api/files/{id}/content` | hands a file out by its id, also after its text took it |

- At most ten files go along with one text, each once. A file has at most 20 megabytes.
- The text and its files are one step. When one of them cannot go along, the text is not
  entered, and the answer is 409 with the reason. So it is for an id that waits no more.
- In a project the files become attachments. In a chat they belong to the chat alone.
- A name that is taken gets a number in front of its ending, such as `fees-2.csv`. One that
  differs in capital letters alone counts as taken. It never
  becomes a new version of what is there. `named_before` says which name the person gave.
- `attachments` of a run names the files of its task, in the order of the text. The task
  itself stays as the person wrote it. For an agent the names stand behind the text, also
  when a later run reads it. A file that was removed is not named any more.
- The agent of a chat reads the files of its chat with `read_project_file`, and no others.
- Behind a message and an answer the names are part of the text, and the page shows them
  there.
- When a chat moves into a project, its files become attachments of the project. A file
  keeps its name when it is free there. Otherwise it gets one that no file of the chat had.
- The files of a chat have at most 1000 megabytes together, and so do the files of one user
  that wait.
  In a project the limit for its files holds.
- A file that waits belongs to the user who sent it. For everybody else its id is one that
  nobody has. Once a text took it along, it is for those who read the chat or the project.
- A file that no text took is deleted after a day. The server looks at its start, once an
  hour and whenever a file comes.

## The links of a project

A project names what its agents can read beside its files.

- A link leads to a source from outside, such as a page or a public Git repository. A
  project has up to 20. A link has a name, an address and the mark `inside`. The server
  fetches none of them. The address holds no user and no password.
- A link cannot have the name of a part of a workplace, such as `temp`. The tools for
  files take the name of a link in the place of a part.
- A new project can bring links along. After that each one is changed by itself, so that
  nobody undoes what somebody else did meanwhile.

| Request | What it does |
|---|---|
| `POST /api/projects/{id}/links` | adds a link |
| `PUT /api/projects/{id}/links/{name}` | changes a link. It keeps its place in the list, also under a new name |
| `DELETE /api/projects/{id}/links/{name}` | removes a link |

A name that is taken and one too many are refused with 409.

## Skills

The server reads the skills from the folder `skills` of its configuration, once at its
start. The README of the folder `config` says what a skill is.

- `GET /api/skills` returns what the server read. Each skill comes with what its programs
  need and with the types whose agents can use it. `refused` names each folder that holds
  no skill which can be used, with the reason. `newest_load` says how it went when an agent
  loaded the skill last, and what the image of the sandbox lacked. `missing` names each
  skill that a type or a project names and that is not there. Projects in the archive are
  left out.
- A refused skill is a line in the log and does not stop the server. The same holds for a
  name in a type for which there is no skill.
- An agent gets the names and the descriptions of its skills with its task. They have at
  most 8,000 characters together. A skill that does not fit stands there with its name
  alone.
- The setting `skills` of a project says which skills its agents may use: `all`, or a
  list of names. It begins with `all`. An agent may use what its type and its project
  both allow. A skill that needs a network is left out for a type without one.
- A worker asks for the instructions of a skill and for its files over NATS. A skill that
  the agent may not use gets the same answer as one that is not there.
- An agent under way gets what the server read at its newest start. The setting of the
  project counts at once.

## The users

A user has a name, a password and a role: administrator or user. Three commands work on
the machine of the server:

| Command | What it does |
|---|---|
| `benethos-officina-server users create-admin NAME` | makes an administrator |
| `benethos-officina-server users set-password NAME` | puts a new password in place of the one of a user |
| `benethos-officina-server users reset-second-factor NAME` | takes every second factor of a user away |

- The first two print a one-time password. It is the only thing on the standard output, and it is
  shown once. It holds for one sign-in and for seven days.
- A name has up to 60 characters. Upper and lower case make no second name, and neither
  does another way to store the same letter.
- The database holds a password as a hash made with Argon2id, with 64 MiB of memory and
  two passes. The server works on two of them at a time at most.
- A user who is switched off gets no password.
- The last two end the sessions and the tokens of that user, since somebody else can have
  them. A change of the own password leaves the tokens.
- Taking the second factor away leaves the password. When somebody else took a user over,
  give that user a new password too.
- In a container run the commands with `--rm`. The output of a container that stays is kept
  in its log, and with it the password.

### The sign-in

Every path asks for a user, except those that a person signs in with. That holds on the
own machine too, and no setting takes it away. The command above makes the first user
before the server is used. A script or a trial needs a user as well. It signs in, or it
sends a token of a user.

| Request | What it does |
|---|---|
| `GET /api/session` | says who is signed in and whether there is any user. It always answers. |
| `POST /api/session` | takes a name and a password and sets a cookie |
| `POST /api/session/second-factor` | takes the second step of a sign-in: `code`, `recovery_code` or `passkey` |
| `POST /api/session/second-factor/passkey` | returns what the browser asks a device for the second step |
| `DELETE /api/session` | signs out |
| `GET /api/me/tokens` | lists the tokens of the own user, also those that ended |
| `POST /api/me/tokens` | makes a token that ends after 1 to 365 days. It needs `proof`. |
| `DELETE /api/me/tokens/{id}` | ends a token at once |
| `GET /api/me` | reads the own user. A token reaches it too. |
| `PATCH /api/me` | changes `text`, which is for the own agents and has up to 10,000 characters |
| `GET /api/me/sessions` | lists where the own user is signed in |
| `DELETE /api/me/sessions/{id}`, or without an id | ends one, or all but the one that asks |
| `GET /api/me/sign-ins` | reads the own part of the record |
| `PUT /api/me/password` | takes a new password of 15 to 256 characters. `proof` holds the one until now. |

- With a second factor the state after the password is `second_factor_due`, and `ways`
  names what the user can show. Nothing else opens before. The sign-in ends after five
  minutes or five wrong tries, and the answer is 401 then.
- After a one-time password the state is `password_due`. Nothing else opens before a new
  password was chosen, and `proof` is left out for it. The one-time password is used up by
  then. Whoever closes the browser before choosing needs another one.
- One place in front of all paths of the API looks who asks. Without a session every path
  but those of `/api/session` answers 401, and nothing else gives that status. What a user
  may not do gets 403. The [built pages](#the-pages-of-the-web-interface) are open when the
  server has them.
- A request of the sign-in has at most 64 kilobytes, and every other one at most 2
  megabytes. A larger one gets 413, and the server reads no more of it. A request that
  sends a file has the limit of a file.
- Every answer of the API carries `Cache-Control: no-store`, so that a browser keeps none
  of them after the sign-out. It also carries `X-Content-Type-Options`, `Referrer-Policy`
  and a `Content-Security-Policy` that lets nothing in it run. A file has a policy of its
  own, and so have the built pages.
- At most 60 passwords are checked or wait for it at the same time, from all addresses
  together. The next one gets 429. That counts as no wrong try.
- A wrong name, a wrong password, a user who is switched off and a one-time password that
  is over get the same answer after the same work.
- Ten wrong tries from one address within 15 minutes close the sign-in for that address,
  for 15 minutes. Ten for one name, from any address, let that name wait for a minute. The
  status is 429 then, and `Retry-After` holds the seconds. A right sign-in clears no wrong
  tries. A restart clears them all.
- The database holds a hash of the session, not what the cookie holds. A session outlasts
  a restart of the server.
- A session ends 8 hours after its last use, and after 24 hours in any case. Two settings
  change that. A request with the header `Officina-Follows` is no use, and neither is a
  live connection. The web interface sends the header when no person caused a request.
- A user has at most ten sessions. A new one ends the one whose last use is the longest
  ago. A new password ends all of them and begins a new one.
- A request that changes something is refused when its `Origin` names another site. That
  holds for the sign-in too, and for every other path. One that comes with a session has to
  name the server as its `Origin`.
- A live connection closes with the code 4401 without a session, and within a minute after
  its session ended. It also closes when five looks at the session failed in a row.
- A token lets a program in for its user. The program sends it in the header
  `Authorization: Bearer`, over a live connection too, and names no origin.
- The value of a token begins with `ofct_` and holds 32 random bytes. The answer that makes
  it shows it once. The database holds its SHA-256. That is enough for a value that nobody
  can guess, and so it is for a session.
- A token does not reach the users, the record of the sign-ins, the list of those with
  access to a project or a chat, or what lies below `/api/me`. Only `GET /api/me` is open
  to it. It reads the settings for all projects and does not change them.
- What was changed about the access to a project stands in the changes of the project. A
  token reads them as its user does.
- A wrong token gets 401. After ten of them from one address within 15 minutes a wrong one
  gets 429 for 15 minutes, and a right one passes all the same. They are counted apart from
  the wrong passwords. So a program with an old token locks out nobody on its machine.
- A user has at most 50 tokens that have not ended. One that ended is listed for 30 days
  more.
- The name of the cookie holds the port of the server, since a browser does not keep the
  cookies of two ports apart. Over HTTPS it begins with `__Host-`. The server of a
  neighbouring name cannot set such a cookie, and so nobody works in the session of
  somebody else.

### The right that a path needs

One check in front of all paths asks whether the user may do what the path is for.
`web/paths.py` lists every path with the right that it needs, and says whether a token
reaches it. A new path is entered there. Without an entry the test `tests/test_paths.py`
fails. The server refuses such a path with 403 and writes an error into its log.

| Right | What it is for | Who has it today |
|---|---|---|
| `NOTHING` | the sign-in | everybody |
| `SIGN_IN` | the own user, the lists over all projects, a new project and a new chat | every user |
| `ADMINISTER` | the users, the record of the sign-ins, a change of the settings for all projects | an administrator |
| `READ` | read a project or a chat and what belongs to it | its owner, and who has an access |
| `OPERATE` | let the agents there work: give them a task, write to them, stop them | its owner, and who has an access to write |
| `OWN` | change the project or the chat itself | its owner |

- The last three are about one project or one chat. One query finds it from the id in the
  path, also when that is the id of a thread, a run, an agent, a point or a file. It gives
  the owner and the access of the one who asks along. A file that waits for its text is for
  the one who sent it.
- A project is [private until its owner shares it](#who-has-access-to-a-project), and so is
  [a chat](#who-has-access-to-a-chat).
- A list over several projects needs `SIGN_IN` alone. `data/storage/project_access.py`
  says what of it its reader gets.
- To share a project and to hand it over takes its owner. The domain asks for that once
  more while it holds the project.
- A user who does not see the project or the chat gets 404, in the same words as for an id
  that nothing has. `domain/rights.py` tells that apart from a user who sees it and may not
  do this, which is 403.
- Nothing of a body is read before the check. So the answer is the same whatever was sent.
- `HEAD` needs what `GET` needs.
- A live connection is accepted and closed at once, with the status and 4000 more as its
  code, such as 4404. A browser is not told the code of one that was never accepted.
- The check is a layer in front of the application, in `web/who_may.py`, and no dependency
  of the framework. The framework reads the body before it asks a dependency. So it would
  first judge what a stranger sends, and wait for all of it. A dependency would also refuse
  a live connection before it is accepted.
- What a person does in a chat, with a run or with an agent asks for the right once more,
  inside its own transaction. What it changes is held by then. So an access that ended
  since the check counts as well. The answer is 404, or 403 for a user who still reads
  there.

### When another machine reaches the server

The server speaks no TLS. A proxy in front of it does. Without one the server stays on
the loopback address of its machine.

| Variable | What it holds |
|---|---|
| `OFFICINA_SERVER_PUBLIC_ADDRESS` | the address of the page, such as `https://agents.example.org` |
| `OFFICINA_SERVER_PROXIES` | the addresses or networks of the proxy, with a comma between two |
| `OFFICINA_SERVER_HOST` | the address that the server listens on, `127.0.0.1` without it |

- The public address has HTTPS, or names the own machine, such as
  `http://localhost:8400`. The server does not start on another address than the loopback
  one without it.
- The server answers under the public address and under the names of the own machine.
  Every other name gets 400, the public one with another port included.
- The proxy has to pass on the name that the browser asked for in `Host`, with its port
  when there is one. From that name follow the origin of the page, the passkeys, and that
  the browser sends the cookie over HTTPS alone.
- The proxy has to add the address of the browser to `X-Forwarded-For`, and to let
  WebSockets through. The server believes this header from the addresses in
  `OFFICINA_SERVER_PROXIES` alone. Without that variable everybody counts as the proxy, and
  ten wrong tries of one person close the sign-in for all.
- The proxy has to send a request to port 80 on to HTTPS, and to set
  `Strict-Transport-Security`. The server takes every request for the public name as one
  over HTTPS, also when `X-Forwarded-Proto` says `http`. So the proxy alone keeps a
  password off plain HTTP.
- Caddy does all of this by itself but for `Strict-Transport-Security`, which needs a line
  `header`. The whole way through it was tried on 2026-12-31, in a container with a
  certificate of its own.
- Name no network there that others can ask from. Each of them could choose the address
  that the brakes count. The server refuses a network of all addresses.
- Let nobody but the proxy reach the port of the server, with a firewall or with a network
  of the containers. A request that goes around the proxy with the public name in `Host`
  counts as one over HTTPS, and the server cannot tell. A program that reaches the port can
  also ask for `localhost` over plain HTTP. The way from the proxy to the server has no
  encryption either.
- A server that moves behind HTTPS gets another name for its cookie. Everybody signs in
  once more then.

### When a worker runs on another machine

All workers share one user of NATS. So each of them can read what the server answers to
the others, credentials for remotes included. This is a known limit. Each worker needs a
user of its own there, and an inbox that no other one reads, before somebody runs a worker
whom the others do not trust. That is not built. The connection to NATS has no encryption
in the set-up for development either.

### The second factor

A user can have up to ten apps that show codes, as RFC 6238 describes them, and up to ten
devices with a passkey, as WebAuthn describes it.

| Request | What it does |
|---|---|
| `GET /api/me/second-factor` | reads the devices, the apps, how many recovery codes are left, and whether the server can keep a second factor |
| `POST /api/me/second-factor/apps/begin` | makes a secret for an app and a picture of it. It needs `proof`. |
| `POST /api/me/second-factor/apps` | stores the app under a `name` with its first `code`, within 15 minutes and in the same session |
| `DELETE /api/me/second-factor/apps/{id}` | removes an app. It needs `proof`. |
| `POST /api/me/second-factor/devices/begin` | returns what the browser asks a device to make a passkey. It needs `proof`. |
| `POST /api/me/second-factor/devices` | stores the device under a `name` with the `passkey` it made, within five minutes and in the same session |
| `DELETE /api/me/second-factor/devices/{id}` | removes a device. It needs `proof`. |
| `POST /api/me/second-factor/passkey` | returns what the browser asks a device whose answer goes into a `proof` |
| `POST /api/me/second-factor/recovery-codes` | makes new recovery codes. It needs `proof`. |

- The key for credentials seals the secret of an app. Without `OFFICINA_SERVER_CREDENTIALS_KEY_FILE`
  nobody can add an app or a device. When the key is lost, the codes no longer work and
  the passkeys do. A user without a passkey cannot sign in then before the command took
  the second factor away.
- A passkey belongs to the name of the server in the address of the page. `ways` names it
  only there. Browsers make one under a name with HTTPS and under `localhost`, and none
  under an address in numbers such as `127.0.0.1`. The status is 409 there.
- `passkey` holds what `toJSON()` of the browser gives for the answer of the device. The
  device has to check its user. An answer counts once and within five minutes, and only
  the newest question of a session has one. A counter that did not grow is refused.
- Passkeys were tried with the virtual device of a browser on 2026-12-31, and with none of
  a person so far.
- With the first app or device come ten recovery codes. Each stands in for the second
  factor once.
  The database holds a hash of each that nobody can check without the key. They go with
  the last one.
- A code counts once, and so do the one before and the one after the current one.
- A `proof` of a user with a second factor holds the password and `code`,
  `recovery_code` or `passkey`. A wrong password uses none of them up.
- Five wrong codes let the user wait for a minute, and each further five twice as long, up
  to a day. A passkey and a recovery code work meanwhile. A new password of the user ends
  the wait, the own choice and the one that an administrator gives. The command that puts a
  new password in place cannot end it, since the running server keeps the count. A restart
  of the server clears it.
- Adding or removing an app or a device ends the other sessions of the user.
- The answers that show a secret, a picture or recovery codes show them once.

### The names of the users

`GET /api/users/active` gives the id and the name of every active user, and nothing else
of them. Every user who is signed in reads it, to choose whom a project goes to. A token
does not reach it.

### Managing the users

An administrator does this. Everybody else gets 403, and so does a token.

| Request | What it does |
|---|---|
| `GET /api/users` | lists every user with the state, the number of open sessions and of projects, and the names of the tokens |
| `POST /api/users` | makes a user. It needs `proof`. |
| `PATCH /api/users/{id}` | changes one thing: `name`, `role` or `switched_off`. All but switching off needs `proof`. |
| `POST /api/users/{id}/password` | gives a one-time password and ends the sessions and the tokens. It needs `proof`. |
| `DELETE /api/users/{id}/second-factor` | takes every second factor away and ends the sessions and the tokens. It needs `proof`. |
| `DELETE /api/users/{id}/sessions` and `/tokens` | ends all of them |
| `DELETE /api/users/{id}` | removes a user for good. It needs `proof`, and `next_owner` when the user owns projects. |
| `GET /api/sign-ins` | reads the record, of all users or of the one in `user` |

- What opens a way in or changes one needs `proof`. What only closes one does not:
  switching off, and ending the sessions or the tokens.
- `domain/rights.py` answers whether a user may do something. The role is read with
  each request, so a change of it counts at once.
- The answer that makes a one-time password shows it once.
- Nobody changes the own user this way, except for the name. An administrator is looked up
  once more while all of them are held. So one is left, also when two of them change each
  other at the same time.
- A one-time password ends the sessions and the tokens of the user. Taking the second
  factor away does so too, and it leaves the password. When somebody else took a user
  over, give a one-time password as well.
- A user who is switched off or removed loses the sessions and the tokens. Switching on
  brings none of them back.
- Every run in the chats of a user that works or waits is stopped in the step that removes
  the user or switches the user off. When one of them cannot be stopped, the user stays as
  before and nothing is stopped. A text that comes at the same moment is stopped too, or it
  is refused. The user gets 401, and somebody with an access to the chat 404.
- Those who had an access to one of these chats do not see it any more, and every live
  connection of them closes. They see it again once its owner is switched on.
- The projects of a user who is removed go to the active user whom `next_owner` names,
  those in the archive included. All of them go to one user, in the step that removes the
  other one. Each loses its credential, as when its owner hands it over, and its changes
  say which administrator gave it to whom. Without a `next_owner` the request is refused
  with 409, and the answer counts the projects.
- `projects` of a user in `GET /api/users` counts the same projects. An administrator
  learns no name of one there.
- A model request or a search that is on its way comes to its end. The worker learns at
  its next request that the turn is over, and nothing takes the result.
- The runs that the user started in projects go on.
- The record holds what happened to the users, with the time, the address and who did it.
  It repeats no name that nobody has, since that can be a password in the wrong field. A
  wrong token is not in it. An entry is removed after 90 days. The name of a user goes with
  the user, and the id stays.

### Who did what

The server stores which user did something in a project. It takes the user from the
session or the token of the request. No request names one.

| What | Where it stands in the answer |
|---|---|
| a thread or a chat was opened | `opened_by_user` |
| a thread was closed | `closed_by_user` |
| a result was confirmed | `confirmed_by_user` of `result` |
| a task or a text was written | `entered_by_user` of the run |
| a run was stopped or taken out | `stopped_by_user` of the run |
| an agent got a message, an answer or a verdict on a command | `by_user` of the event, and of a message that waits |
| an agent was asked to compact its history | `by_user` of `compaction_wish` |
| a pause of an agent was ended | `went_on_by_user` of the agent, for the newest one |
| a file was saved or removed | `by_user`, `removed_by_user` |
| an entry of the memory was written, decided on or changed | `by_user` of the step |
| the credential was set | `credential_by_user` of the project |
| the settings for all projects were changed | `by_user` and `changed_at` |

- A user has an `id` and a `name`. The name is null once the user is removed.
- The field is null when no person did it.
  `opened_by` and `entered_by` say whether it was a person, the coordinator or the server.
- The table `project_changes` holds what a person changed in the project itself: that it
  was entered, changed, archived or taken back, its links and credential, a file
  that was removed, brought back or deleted for good, a cleared archive of the memory, a
  chat that was taken in, a repository that was packed, a result that somebody asked for
  or left on its branch, a closed thread that was opened again, that it was handed over,
  and who got an access to it, another one or none any more. It names the thing, the
  fields, the user or the access, and never the value of a field. A change that changes
  nothing leaves no row.
- The act `result_asked_for` stands for a use of `bring-in`: somebody asked once more for a
  confirmed result, or asked for one that nobody had confirmed, which confirms it. The act
  `result_left` stands for a use of `leave-result`.
- `GET /api/projects/{id}/changes` reads that table in pages, the newest first. `after` is
  the number of the last one of a page.
- What the coordinator changes stands in the events of its run.
- An agent can give two calls of one run the same id. An event of the earlier one then
  names the user who answered the later one, or decided on it. This is a known limit.
- Settings for all projects that are saved without a difference keep the user and the time
  from before.
- A new name of a chat and an access to one leave no trace, and neither does letting a line
  go on.
- No agent and no worker learns the name or the id of a user. They read "a person".
- The settings for all projects are for an administrator alone. A chat and a file that
  waits for its text belong to one user.
- The chats of a user who was removed are seen by nobody. They stay in the store. This is
  a known limit.

## The credential for a Git remote

A project can name the address of its repository at a Git server. A person can
give the server a credential for it.

- `PUT /api/projects/{id}/credential` stores one and `DELETE` removes it. No
  request returns it. A project says only whether it has one.
- PostgreSQL holds it encrypted with AES-GCM. The variable
  `OFFICINA_SERVER_CREDENTIALS_KEY_FILE` names the file with the key. Without a
  key the server stores no credential.
- It is bound to its project and to the address of the remote. A project whose
  address changes loses it.
- A worker asks for it over NATS. It gets the one of the project whose agent it
  works for, while it has the turn. For the agent itself it gets it only when
  the type of the agent has the remote. The connection to NATS has no
  encryption in the set-up for development.
