# <img src="assets/brand/icon.svg" alt="" height="36" align="absmiddle"> Officina

[![CI](https://github.com/benethos-hub/officina/actions/workflows/ci.yml/badge.svg)](https://github.com/benethos-hub/officina/actions/workflows/ci.yml)
[![Coverage](https://img.shields.io/endpoint?url=https://raw.githubusercontent.com/benethos-hub/officina/badges/coverage.json&logo=githubactions&logoColor=white)](https://github.com/benethos-hub/officina/actions/workflows/ci.yml)
[![License](https://img.shields.io/github/license/benethos-hub/officina?logo=opensourceinitiative&logoColor=white)](https://github.com/benethos-hub/officina/blob/main/LICENSE)

[![Sponsor](https://raw.githubusercontent.com/benethos-hub/.github/main/profile/badges/sponsor.svg)](https://github.com/sponsors/BeneODev)
[![PayPal](https://raw.githubusercontent.com/benethos-hub/.github/main/profile/badges/paypal.svg)](https://paypal.me/BeneODev)

Officina is a team of AI agents that runs your digital projects.

> **Status: pre-alpha.** Everything can still change, also the form of the
> stored data. From the alpha at the earliest, and maybe only from the beta,
> data is carried over to a new version. Until then a new version can start
> with empty data.
>
> Run it on one machine, for people you trust. In the set-up that comes with
> it, the connection between the server and its workers is not encrypted. The
> commands of some agents reach the network. The
> [README of the server](packages/server/README.md) says what the server needs
> before another machine reaches it.

A person gives a task to a server. A first agent takes it, splits it and starts
further agents for the parts. Each agent uses a language model and a set of
tools: it reads files, changes them in its own copy of a repository and runs
commands in a sandbox. Before a command runs, fixed rules check it. A
command that they do not decide goes to a second model. When that model is
unsure, a person decides or the command is refused. The work
comes back as a Git branch. When the project names a remote, an engineer
can push a branch there. A web interface shows every
step of every agent as it happens. A person can stop a run, answer a
question of an agent and allow or refuse a command there. Agents can run on
several machines, and a run survives the loss of one.

A question can stand alone, in a chat. Work on files belongs to a project.
In a project, tasks that build on each other form a thread. Its runs work
one after another, and each one knows what the ones before it did. Later
threads can start with the confirmed result of an earlier one. A person can
write to an agent while it works.

Every project has a console. There a person gives a goal instead of single
tasks. An agent with a stronger model, the coordinator, splits the goal,
opens a thread for each part and checks what comes back. It asks the person
when it is unsure. It changes no file of a repository itself.

A project has a memory. An agent marks what a later one has to know: a
decision with its reason, a fact that was hard to find, a trap. The agent
above it takes that in or leaves it, and the coordinator decides what stays
for the whole project. A person sees each entry with where it came from, and
can change or block it. A project also has skills. A skill is a folder with
instructions for one kind of task, and an agent loads it when it needs it.
Three come with the system. One makes a Word document from a text and changes
one that exists. One brings the packages up to date that a repository pins.
One reviews a repository and leaves a list of what to change.

A person can give a project files, links and folders for its agents. An
agent reads texts, PDF files, Word documents and Excel tables among them, and
it looks at a picture when its model can. Files that agents make are the
results of the project. The console shows such a file as a card, with a
preview and a download.

What agents are and how they work together is set in description files, not
in code. The aim is a system that runs whole projects, in IT and in other
digital work, not only changes to code.

[docs/README.md](docs/README.md) lists the designs of the parts, with what is
built of each. [docs/DECISIONS.md](docs/DECISIONS.md) says what is decided, and
[docs/IDEAS.md](docs/IDEAS.md) collects the ideas for the rest.

## How it works

| Part | What it does |
|---|---|
| the server | starts the runs, hands out the work, stores every step in PostgreSQL and offers all of it through an API |
| a worker | takes one task after another, runs the agent and asks the language model |
| NATS | carries the messages between the server and the workers, and keeps tasks and events until they are read |
| the web interface | keeps the projects with their threads, files and settings, starts and stops runs, shows their agents and events as they arrive, and takes answers to questions and verdicts on commands |

- Several workers can run, also on other machines. A worker reaches the
  server through NATS alone and never the database. All workers share one
  user of NATS, so each can read what the server answers to the others. Run a
  worker only on a machine and for a person whom all the others can trust.
- An agent that hands work to others gives up its worker while it waits.
  One worker is enough for a whole run. More of them let agents work at the
  same time.
- When a worker dies, another one goes on after the last stored step. After
  three lost turns in a row the agent fails. A worker that is stopped with
  Ctrl+C gives its turn back, and that turn does not count as lost.
- An agent that cannot go on asks the one that spawned it. The question of
  the first agent goes to a person and stands in the web interface.
- An agent that changes files works in a clone of the repository, never in the
  folder of a person. Its work comes back as a branch.
- A shell command of an agent runs in a sandbox, a container that sees that
  clone and nothing else. Before that, fixed rules check it. What they do not
  decide goes to a judge, which is a model. Where the judge is unsure about an
  agent that changes files, a person decides. The command of an agent that only
  reads is then refused.
- The types of agents, the checks of their commands and the workflows are text
  files in the folder `config`. Its [README](config/README.md) describes them.

## Layout

| Folder | What it holds |
|---|---|
| `packages/common` | what the other packages share |
| `packages/server` | the central server, which keeps the projects, hands tasks to the workers and stores what their agents report |
| `packages/client` | a Python client of the API of the server |
| `packages/worker` | the program that runs the agents, built on Pydantic AI, a Python framework for agents on language models |
| `packages/frontend` | the web interface of the server, in TypeScript with React |
| `config` | the files that describe the types of agents, the checks of their commands, the workflows and the skills |
| `containers` | the definitions of the images and the files for Docker Compose |
| `docs` | the documentation |
| `tests` | the tests of the repository as a whole, such as those of its layout and of tasks from beginning to end |
| `trial-repository` | two small repositories, made by a script, for agents that change files |
| `assets` | the icon of the project and the pictures made from it |

The cut of the packages is provisional.

The four Python packages form one workspace of
[uv](https://docs.astral.sh/uv/), a tool that manages Python
environments and packages. The root `pyproject.toml` holds the
development tools and their configuration for all of them.

## Set-up

uv is required. It installs Python 3.11 or newer by itself. The web
interface needs Node 26, or at least 24.15 or 22.22.2 of the older lines.

```
git config core.hooksPath .githooks
uv sync
npm ci --prefix packages/frontend
```

The first line enables the hooks of the repository. They refuse a commit
or a merge that carries a secret, a private address or a path of a
machine, also in its message. Before a push they read the commits that go
out once more. The second line creates the environment with the packages and
the development tools. The third line installs the packages of the web
interface.

## Running it

PostgreSQL and NATS, the messaging system between the server and the
agents, run in containers. Docker with Compose and `openssl` are required.
The first line starts both and creates their passwords. The second line
creates the tables of the database. The third makes the first user, an
administrator. Put a name in the place of `NAME`. The line prints a password
that holds for one sign-in. The last line starts the server.

```
sh containers/development/server/setup.sh
uv run --env-file containers/development/server/secrets/server.env benethos-officina-server migrate
uv run --env-file containers/development/server/secrets/server.env benethos-officina-server users create-admin NAME
uv run --env-file containers/development/server/secrets/server.env benethos-officina-server serve
```

Who is not signed in sees the page to sign in and nothing else. No setting
takes that away, so make the first user before you use the server.

The web interface runs in a second terminal. It is then at
<http://127.0.0.1:5173>.

```
npm run dev --prefix packages/frontend
```

An agent needs a language model. Copy `.env.example` to `.env`, which Git
ignores, and enter in the part of the worker what stands behind the names
`default`, `sonnet` and `opus`. Most agents use `default`. The coordinator of a
project uses `opus`. Two types of agents use `sonnet`: the one that reviews a
repository, and the adviser that some agents ask. The file explains
the two ways to reach a model. The folder
[containers/development/gateway](containers/development/gateway/README.md)
holds a gateway to the Claude API. It refuses requests once 30 US dollars
have been spent, and its README says how to change or reset that.

Then start a worker, the process that runs the agents, in a third terminal:

```
uv run --env-file .env --env-file containers/development/server/secrets/worker.env benethos-officina-worker work
```

The second file holds the way to NATS and its password. It comes last, so
its values replace the examples in `.env`. The worker takes tasks from the
server until it is stopped with Ctrl+C.

A first run starts in the web interface as a chat. The part "Chats" in the bar at the
side has a button "New chat". Write a question there. One agent answers. It belongs to
no project and changes no file. The button "Stop the run" beside an answer that is under
way stops it. A request to a model that is under way still ends and is paid for.

Work on files and with several agents happens in a project, which the sections below
describe. The page of a run shows its agents as a tree, their events, and the agent
that is picked. A field below the events sends a message to that agent. The settings
of the server limit the agents of a run, the depth of their tree and the requests of
one turn. The file `.env.example` names them.

A program can use the API too. The package
[packages/client](packages/client/README.md) is a client for Python.

### A worker for changes and commands

The worker above only reads. For changes it needs a folder with the repositories
of the projects, a folder for the workplaces and Git 2.48 or newer. For commands it
also needs Linux, Docker and an image. On Windows it runs in the Windows Subsystem for
Linux, with Docker there. The two folders below then belong on the file system
of Linux.

The first line builds the image. The next two make the folder for the
repositories, with a small repository in it to try it on. One function is
missing there. The last line makes the folder for the copies.

```
sh containers/sandbox/build.sh
mkdir ~/repositories
uv run python trial-repository/make.py ~/repositories --as parking --name "Trial" --address trial@example.org
mkdir ~/copies
```

The variable `OFFICINA_WORKER_SANDBOX_IMAGE` in `.env` names the image. The file
`.env.example` holds the name that the script gives it. Then start the worker:

```
uv run --env-file .env --env-file containers/development/server/secrets/worker.env benethos-officina-worker work --repositories ~/repositories --copies ~/copies
```

The log says at the start whether the worker runs commands. Work on a repository
happens in a project, which the next section describes. A task there such as
"Add the function receipt that the README describes" ends as a branch whose name
begins with `officina/`. In `~/repositories/parking` the command `git branch`
lists it, and `git merge` takes it over. The [README of the
worker](packages/worker/README.md) says what a command can reach.

- An environment of uv belongs to one system. Where Windows and Linux share the
  folder of this repository, set `UV_PROJECT_ENVIRONMENT` on one of them to a
  folder outside of it.
- Every worker of a system takes every task. Do not run one that only reads
  beside one for changes.
- A command that waits for a person stands on the page of its run and on the page
  "Waiting for you", with the buttons "Allow" and "Refuse". The questions of the
  agents of all runs stand there too.
- A stop of the run does not end a command that is running, unless another worker
  is free to close the copy. The command ends after 300 seconds at the latest.

### A worker for projects

A project names a repository and holds threads. The runs of a thread follow each
other, and each of them builds on what the one before it left. The worker gets one
folder for the repositories of all projects. The name of a folder directly below it
is the name that a project gives.

The worker of the section above has that folder already, with the repository
`parking` in it.

1. Enter a project with the button "New project" on the overview, the first page of the
   web interface. Give it a name, and `parking` as its repository. With "Each thread
   gets a branch with a lasting name" one branch grows with every run of a thread.
   Without it each run leaves a branch of its own.
2. Open a thread with the button "New thread" on the page "Threads" of the
   project. The instructions on its page "Context" go to every agent of the
   project.
3. Enter the tasks on the page of the thread. More than one can wait in line. A task
   can say "Add the function receipt that the README describes", and the next one
   "Describe it in the README with one example".

- A message goes to the agent that is at work, from the page of the thread or that of
  the run. The agent reads it before its next request to the model.
- A run that failed or was stopped holds the line. The page of the thread says so and
  lets it go on.
- A project can ask for a repository of its own in place of naming one. The form for a
  new project has the field "The system makes the repository" for that, and the API
  the field `makes_repository`. A worker makes the repository when the first run
  begins.
- A project can have no repository. An agent that works on files then has an empty
  folder, which is removed when the agent ends. Its answer lasts, and what it saved to
  the files of the project.
- A project can also name a remote, with the address of its repository at a Git server.
  A run then starts at what the remote has. The page "Settings" of the project takes the
  credential for it. The engineer of the example pushes a branch when the task says so.
- A run starts at what is committed. The branch lies in the repository of the
  project. The worker does not push it by itself. In a project with a remote, a
  confirmed result can go to the Git server as a request to merge.

### What a project holds beside its repository

- **Attachments.** Persons give the project files, links and folders for its agents. They
  stand on the page "Context". Agents read them. Only the coordinator changes them, when
  a person asks for it. It also adds a link to a source whose address a person wrote.
  - A file lies at the server, or on a disk of the workers when the project says so. The
    workers then need the option `--files`.
  - A link leads to a source from outside, such as a page or a public Git repository. The
    agents read it under the name of the link.
  - A folder lies at the workers, which need the option `--folders` for it.
- **Results.** Agents save files to the project with tools, when their type names them.
  The page "Results" lists these files. A person downloads one there or looks at it.
- **The archive.** A project can be put away with all that it holds. It takes no task
  until it is taken back.

None of this needs a repository. This starts a worker for files that lie at
the server and for folders. A person can then attach the folder `handbook`:

```
mkdir -p ~/folders/handbook
uv run --env-file .env --env-file containers/development/server/secrets/worker.env benethos-officina-worker work --repositories ~/repositories --copies ~/copies --folders ~/folders
```

With `stays.csv` among the attachments and the rules for a report in that folder, a
goal can say "Make a table and a chart of stays.csv by the rules in the folder handbook,
and save both to the files of the project". The image of the sandbox holds the libraries
for that. An agent hears at its start which files, folders and links the project has,
when it or an agent that it can start opens them.

The [README of the worker](packages/worker/README.md) describes the options, and the
[README of the server](packages/server/README.md) the limits of files, folders and links.

The search opens from the bar and with Ctrl and K. It finds projects by name and
description. It finds threads and your chats by their titles.

### The coordinator of a project

Every project has a console. A person gives a goal there instead of single tasks. An
agent that is called the coordinator splits the goal, opens threads and hands out the
tasks. The console is the first page of a project. The entry "Console" in the bar
leads to it.

1. Write a goal, such as "We need a receipt for each stay, and a table of the fees for
   one week". The coordinator answers with what it began.
2. When a thread of the coordinator comes to rest, the server tells it, and that begins
   a run of the console. The coordinator compares the result with what was asked. It
   closes the thread or gives it another task. What ends in a thread in which a person
   works alone reaches it with its next run.
3. What needs a person stands on the same page: the questions of the coordinator, the
   questions and commands of all threads of the project, and the results that the
   coordinator checked and a person confirms.

- The coordinator works with a stronger model than the other agents. Every text of a
  person is a run of its own with several requests, and so is every notice on a thread
  of the coordinator. The settings of a project name another model or switch the notices
  off. The threads can be used by hand as before.
- The settings also say who confirms a result and who answers the question of a thread:
  a person, the coordinator, or the coordinator with a person when it is unsure. The last
  one holds unless the project says otherwise. Where a person confirms, the coordinator
  checks the result and puts it before the person. The person takes it, or closes the
  thread without it, on the page of the thread or among what waits for a person.
- After ten runs in a row that notices began, the console is held. It goes on when a
  person writes to the coordinator. A decision of a person on a thread of the
  coordinator sets the count back as well. It does not let a console go on that is
  held.
- A worker does one turn at a time. For threads that work side by side, start as many
  workers as threads are to work. A project lets three of them work at a time unless its
  settings say otherwise. Agents that one agent lets work side by side need a free worker
  each as well.
- The coordinator changes no file of a repository and runs no command. It saves and
  changes files of the project. When a person asks for it, it also removes such a file
  and changes the attachments and the instructions of the project.
- It reads the files and folders of the repository that the settings name as papers,
  and nothing else there.
- When a thread is closed with its result confirmed, the branch that new threads start
  from can move forward to it. In a repository that the system made it always does.
- When that branch holds other work by then, an agent brings both together. When it had to
  do more than Git does by itself, or could not run the tests, a second agent checks that.
  Nobody is asked. When it does not work, the branch stays and the thread is open again,
  with the reason. The README of the server says more.
- In a project with a remote no branch moves here. When the project names the product
  of its Git server, a confirmed result goes there as a request to merge. An agent
  writes its text, and the worker pushes. At GitHub the worker pushes the branch alone.
  Without that a person brings the branches together there.

The [README of the folder config](config/README.md) names the tools of the coordinator.

### What an agent can see

In a project an agent reads what is committed in the repository, at the commit where
the run starts. When its type has the tools for them, it also reads the attachments of
the project, which are files, folders and links, and the files that agents saved to it.
What it reads goes to the model and to the server.
Do not name a folder or a repository that holds passwords or keys, and add no such file.
The root of this repository is one, once `.env` and the folders named `secrets` are
there.

Everybody signs in at the server, also on its own machine. The server listens on the
loopback address only. The [README of the server](packages/server/README.md) says what
it needs before another machine reaches it.

## What reaches other machines

A running system is to reach only what its settings name: the model
gateway or the provider of a model. What the coordinator of a project reads,
its notes and the answers of the threads go to the model behind its name. The
one exception is the web. A search is off until a setting names a model for it. A
worker then also fetches pages that a search returned. It fetches the links that a
person entered in a project as well, when an agent reads one. A link leads inside
the network of the worker only when that person marked it for that. Two parts
would reach more by themselves, and the repository turns that off as far
as said here.

- **Pydantic AI**, the framework of the agents, shows a banner at the
  first run in a terminal. From the next run on it asks an address of
  its maker once a day whether a newer version exists. The request
  names the versions of Python and of its packages, the operating
  system, the type of processor and the tool that installed it. This
  was read in version 2.85.0. The command `benethos-officina-worker` sets
  `PYDANTIC_AI_NO_VERSION_CHECK` and `PYDANTIC_AI_NO_BANNER` at its
  start, so neither happens.
- **LiteLLM**, the model gateway, fetches lists of its own from the
  network, among them a list of models with their prices. Its container
  for development sets five variables that turn this off, and its
  settings switch off the check of passwords against known leaks. Its
  admin pages are left: while one is open, the gateway asks GitHub for
  the newest release of LiteLLM, and one page shows a picture from
  GitHub. This was read in the source of version 1.108.35. The traffic
  of the container was not measured. The [README of the
  gateway](containers/development/gateway/README.md) names the variables.

The Git server for the tests is told to load nothing from other machines and not to
look for a newer release. Its traffic was not measured.

A project can name a Git remote. The worker then fetches from that address before a
run. An agent whose type works with the remote fetches and pushes there. Its commands
can read the credential for the remote. The [README of the
worker](packages/worker/README.md) says how far that is held.

The switch for Pydantic AI holds for that command alone. Another
program on the same machine that uses Pydantic AI still makes the
request. Set `PYDANTIC_AI_NO_VERSION_CHECK=1` for the user account to
turn it off for every program. Pydantic AI also follows
`DO_NOT_TRACK=1`.

An agent whose type names the tools for it searches the web and reads
pages. It searches only when `OFFICINA_WORKER_SEARCH_MODEL` is set.
Without it, it still reads the links of the project.

- **A search** goes to the provider of that model, through the gateway
  when the model is reached that way. The provider gets the question of
  the agent and searches. Which search service it asks is its own matter.
  The agent is told to put nothing private into a question. Nothing
  checks that.
- **A page** is fetched by the worker itself. The server of the page sees
  the address of the machine of the worker, and the name and version of
  this system. The worker reads an address that a search of the same run
  returned, and the links of the project. It reads none inside a network,
  apart from a link that a person marked for that. It also asks the name
  service of its machine for the name in the address.

The [README of the worker](packages/worker/README.md) names the limits.

A command of an agent reaches no network, unless its type has the field `network` with
the value `true`. Of the types of the example `architect`, `builder`, `engineer`,
`package-integrator`, `integrator`, `integration-reviewer` and `repository-reviewer` have
it, so that they can add the packages of a project. This holds in a project without a
repository too. Such a command can send the content of the workplace out.

Installing with uv and npm reaches the registries of their packages. Building the
image of the sandbox reaches the registries of its base images, the package
servers of Debian and the package index of Python.

## Checks

```
uv run ruff format --check
uv run ruff check
uv run mypy
uv run pytest --cov
```

Some tests need a server or a container, and are skipped without them. A variable
turns each group on:

| Variable | What the tests need | Where it is described |
|---|---|---|
| `OFFICINA_POSTGRES_TESTS` | PostgreSQL | [containers/test-database](containers/test-database/README.md) |
| `OFFICINA_NATS_TESTS` | NATS | [containers/test-nats-server](containers/test-nats-server/README.md) |
| `OFFICINA_GIT_SERVER_TESTS` | a Git server | [containers/test-git-server](containers/test-git-server/README.md) |
| `OFFICINA_SANDBOX_TESTS` | Docker on Linux and the image of the sandbox | [containers/sandbox](containers/sandbox/README.md) |

Some tests of the worker need Linux, since commands of an agent run there alone. They
hold what keeps a running command from leading a tool out of its workplace. Tests that
make a link need the right to do so, which Windows gives to few users. Both are skipped
elsewhere, so a run on Windows does not test that part.

With `-n 4`, four processes share the tests, and each makes a database of its own. On
GitHub they do so without that option. With `--part 2/3` a run holds the second of
three parts of the tests. Each test carries a mark for what it starts, such as
`sandbox`, so `-m "not sandbox"` leaves those out. `pytest --markers` lists the marks.

The variable `OFFICINA_NO_SKIPS` with any value lets each skipped test fail. Set it for a
run on Linux with all the variables above, which is meant to skip nothing.

The tests ask the server as a user who is signed in. The root `conftest.py` writes that
user and a session into the database of each test. Those of the sign-in and of the users
begin without one.

The tests of a whole change in a repository and of a thread with several tasks need
PostgreSQL, NATS and the image. The test of a coordinator that leads two threads needs
the first two.

The web interface has checks of its own. They run in `packages/frontend`:

```
npm run lint
npm run typecheck
npm run test
npm run build
npm run types:check
```

The last one fails when the generated types differ from the description of
the API in `packages/server/openapi.json`.

The checks of the Python packages hold these limits:

- A line has at most 88 characters.
- A function has a complexity of at most 10, at most 12 branches and at
  most 50 statements.
- The tests cover at least 60 % of the code.
- A module in the source of a package has at most 500 lines.

GitHub runs checks for each push to `main` and each pull request. It runs the tests that
need PostgreSQL and NATS too, and three jobs share them. It leaves out those that need
the sandbox or the Git server. It also checks the locked packages for known
vulnerabilities.

A second workflow runs what the first one leaves out, after each push to `main`. Once a
night it runs every test on the lowest and the newest version of Python. No pull request
waits for it.

## License

Officina is licensed under the MIT License. The file
[LICENSE](LICENSE) holds its text.
