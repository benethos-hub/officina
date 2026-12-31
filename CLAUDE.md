# Working guidelines for Claude

How to work in this repository. Read this before making changes.

## State of the project

Officina is planned as a general-purpose agent system with coding
abilities, for running IT projects and other digital projects. Several
agents work together in stages. A server collects what they report and
shows it.

The first slice is built: one agent works on a small task and reports
its steps, the server stores them, and the web interface shows them.
The decisions listed below are settled. Everything else is open. The
ideas collected so far, with the state of each, are in
[docs/IDEAS.md](docs/IDEAS.md). The design of the slice is in
[docs/FIRST_SLICE.md](docs/FIRST_SLICE.md). The second slice is
designed in [docs/SECOND_SLICE.md](docs/SECOND_SLICE.md) and built.
The server is sorted into its layers. A run starts at the server, a
free worker takes it, and it survives a lost worker. Agents spawn
others, ask the level above and can be stopped. Their types and the
workflows are files in the folder `config`. The client package holds
the Python client of the HTTP API.

The third slice is designed in
[docs/THIRD_SLICE.md](docs/THIRD_SLICE.md) and built. An agent
changes files in a working copy of a repository and runs commands in
a container. A command passes fixed rules, a judging model and a
person. The work comes back as a branch. One run of it against a
real model was made on 2026-12-29.

The fourth slice is designed in
[docs/FOURTH_SLICE.md](docs/FOURTH_SLICE.md) and built. The server
has projects. A thread is a line of runs that build on each other.
A person writes to an agent that works. The web interface has a
frame with pages for projects, threads, runs and what waits for a
person. One run of it against a real model was made on 2026-12-29.

The fifth slice is designed in
[docs/FIFTH_SLICE.md](docs/FIFTH_SLICE.md) and built. Every project
has a console. A coordinator works there with a strong model. It
takes a goal, opens threads, hands them tasks, reads what comes
back and asks a person. One run of it against a real model was
made on 2026-12-29.

The sixth slice is designed in
[docs/SIXTH_SLICE.md](docs/SIXTH_SLICE.md) and built. A project has
files of its own beside its repository. An agent works in a workplace
of its own, with a place for work in between, also in a project
without a repository. A project names folders and links that its
agents read. An agent can search the web with a provisional tool. The
image of the sandbox has libraries for documents, tables and charts.
Two runs of the whole against a real model were made on 2026-12-30.

A confirmed result of a thread comes into the branch that new threads
start from. Where other work came first, an agent brings both
together. A second agent checks a conflict that was solved. The
README of the server package describes it. One run of it against a
real model was made on 2026-12-30.

The seventh slice is designed in
[docs/SEVENTH_SLICE.md](docs/SEVENTH_SLICE.md) and built. An agent
marks what a later one has to know. That goes up to its thread and
from there to the project. The coordinator decides on it and asks a
person in two cases. Its own notes lie in the memory too and stay
private. An agent loads a skill when it needs one. One run of it
against a real model was made on 2026-12-30.

The thirteenth slice is designed in
[docs/THIRTEENTH_SLICE.md](docs/THIRTEENTH_SLICE.md) and built. What
a person gives a project and what its agents make stand on two
pages. An agent is told at its start what a person gave. It looks at a
picture and reads a document. The console shows a file that a thread saved as a
card with a preview. One run of it against a real model was made on
2026-12-30. An agent changes a Word document that exists in place.

The tenth slice is designed in
[docs/TENTH_SLICE.md](docs/TENTH_SLICE.md) and built. An architect
designs a large change, has an engineer build it and compares the
result with the design. An engineer has the large parts of a change
built side by side, and an agent of its own brings them together.
Runs of both ways against a real model were made on 2026-12-30.

The fourteenth slice is designed in
[docs/FOURTEENTH_SLICE.md](docs/FOURTEENTH_SLICE.md) and built. A
writer makes documents, tables and charts. A product owner writes
down what is needed and compares the result with it. A keeper reads
through the memory of a project and offers what should change
there. An engineer prepares a release. Runs of each way against a
real model were made on 2026-12-30.

The ninth slice is designed in
[docs/NINTH_SLICE.md](docs/NINTH_SLICE.md) and built. The history of
an agent that works for long is compacted: a model sums up what
came before, and the agent goes on from the summary. A person can
ask for it. Runs of it against two real models were made on
2026-12-31.

The eleventh slice is designed in
[docs/ELEVENTH_SLICE.md](docs/ELEVENTH_SLICE.md) and built. A person
talks with one agent in a chat, without a project. A chat can move
into a project and goes on there as a thread. A person attaches
files to a text. Settings for all projects hold writing rules, the
language of answers and the values that a new project begins with.
A run belongs to a chat or to a project, and none stands alone. One
run of it against a real model was made on 2026-12-31.

The twelfth slice is designed in
[docs/TWELFTH_SLICE.md](docs/TWELFTH_SLICE.md) and built. The server
has users. A person signs in with a password and can add a second
factor, a code from an app or a passkey. A program proves who it is
with a token. A mark makes a user an administrator. The server keeps
which user did what, and the pages name that user. The sign-in is
required, and a user sees the own chats alone. The pages were walked
with two users against a server of its own on 2026-12-31, before
the sign-in was required. A passkey was not tried with a real
device.

[docs/PROJECT_LEVEL.md](docs/PROJECT_LEVEL.md) draws the larger
picture of a project and proposes where its parts end.
[docs/EIGHTH_SLICE.md](docs/EIGHTH_SLICE.md) proposes agents that
work with Git and with a remote. Of it a first part is built: a
project names a remote, the server keeps its credential, and an
engineer fetches and pushes on the command line. One run of it
against a real model was made on 2026-12-29. A second part is
built: when a project names the product of its Git server, a
confirmed result goes there as a request to merge. An agent writes
its text, and the worker pushes. Two runs of it against a real
model were made on 2026-12-31. Both documents began as proposals.
[docs/MEMORY_DIRECTORY.md](docs/MEMORY_DIRECTORY.md) designs the
directory of the memory that an agent gets with its task. It is
built: an entry of the memory has a line that says what it is for,
and an agent gets the list of these lines with its task. When the
lines do not fit, an agent sorts the entries by subject. Runs of it
against a real model were made on 2026-12-31.

[docs/SANDBOX.md](docs/SANDBOX.md) says what the sandbox of an agent
is today and proposes how it could last, belong to a project and be
kept by one place. Its first step gives the sandbox its name in the
code and is built.

Drafts of the web interface are in the folder `docs/ui-draft`. Each
is one page with made-up data. The rework of the web interface
followed the page `sidebar.html` and is built.

## Golden rules

1. **English in the repo.** Code, comments, docstrings, documentation
   and commit messages are English. Conversation with the user may be
   German.
2. **A proposal is not a decision.** Only what the user confirmed is
   settled. Do not build on a proposal as if it were decided. Do not
   word a proposal as a fixed rule, with "always" or "never", before the
   user decided it. Do not read a priority or a decision into an
   ambiguous remark. Ask when it is unclear whether something is
   settled.
3. **Secrets never travel.** No password, token or key in a versioned
   file, a log line or a response. This holds from the first commit,
   also while the repository is local. One exception was decided on
   2026-12-30 and stands in the decisions of that day: the response
   that makes a secret for a person shows it once.
4. **The repo stands on its own.** No references to the author's other
   repositories, local filesystem paths or email addresses in versioned
   files.

## Writing

These rules hold for every text someone reads in the repository:
documentation, code comments, docstrings, commit messages, and the texts
of the user interface and the command line.

- Short, simple sentences. One statement each, few nested clauses.
- No semicolons in running text. Write two sentences instead.
- Few dashes as sentence breaks. Use a full stop or a plain clause.
- Professional tone. No filler and no stock phrases.
- Factually correct. State only what the code or a checked source says.
  Mark anything unverified as such.
- Names are plain English words that say what a thing is. No `Manager`,
  `Helper`, `Utils` or `Base` unless it is one. A module is named for
  its subject, not for a pattern it uses.
- A text for someone outside the project explains every name of this
  project it uses, or leaves the name out.

## Recording decisions

- A decision from a conversation stands in a versioned file in words of
  its own, in English, with its date.
- Never the user's wording, in no language, and never who proposed what.
- Record as decided only what the user decided. Give no reason the user
  did not give.

## Git

- The pre-commit hook in `.githooks/` refuses staged settings, keys and
  state files, and staged lines that look like a credential. It also
  refuses an address on a domain other than those reserved for examples
  and tests (RFC 2606, RFC 6761), a path of a machine and a character
  nobody sees. Examples use `example.org` and `.example`.
- The hook is enabled once per clone with
  `git config core.hooksPath .githooks`.
- A line that must show such a form ends with
  `pragma: allowlist secret`.
- The hook is committed as an executable file, with
  `git add --chmod=+x .githooks/pre-commit`. Windows does not keep that
  bit by itself.
- `.gitattributes` stores every text file with LF line endings.

## Layout and checks

- The Python packages are under `packages/` and form one uv workspace.
  The root `pyproject.toml` holds the development tools and their
  configuration. `packages/frontend` is not a member.
- `uv sync` creates the environment.
- The checks are `uv run ruff format --check`, `uv run ruff check`,
  `uv run mypy` and `uv run pytest --cov`.
- The tests that need PostgreSQL or NATS are skipped without the
  variables `OFFICINA_POSTGRES_TESTS` and `OFFICINA_NATS_TESTS`. The
  checks before a commit run with both set. The folders
  `test-database` and `test-nats-server` under `containers/` say how.
- The tests that need a Git server are skipped without the variable
  `OFFICINA_GIT_SERVER_TESTS`. It names a file that the set-up in
  the folder `containers/test-git-server` writes.
- The tests that run a command in the sandbox are skipped without
  the variable `OFFICINA_SANDBOX_TESTS`. It names the image that
  the folder `containers/sandbox` describes. They need a container
  runtime on the machine that runs them.
- The tests ask the server as a user who is signed in. A test with
  the mark `nobody_signed_in` begins without one.
- The folder `trial-repository` holds a script that makes one of two
  small repositories. Tests and runs of agents that change files use
  them.
- The folder `config` holds the agent types, the workflows and the
  checks for commands, each as a file.
- The web interface has checks of its own, run in `packages/frontend`:
  `npm run lint`, `npm run typecheck`, `npm run test`,
  `npm run build` and `npm run types:check`.
- After a change to the API,
  `uv run python packages/server/scripts/write_openapi.py` writes its
  description anew, and `npm run types` in `packages/frontend` the types.
- `tests/test_layout.py` holds the layout. A new package is entered
  there and in the lists of the root `pyproject.toml`.
- The server package has four folders for its three layers: `web` and
  `intake` at the top, `domain` in the middle, `data` at the bottom.
  `packages/server/tests/test_layers.py` holds the direction of the
  imports. A new module belongs to one of the folders. `data` has the
  folders `storage` and `messaging`, `domain` the folders `chats`,
  `console`, `memory`, `points`, `projects`, `runs`, `tree`, `turns`
  and `users`. The
  folder `shared` is no layer. Every layer may import it, and it
  imports none.
- The worker package has the folders `tools`, `turns`, `connection`,
  `copies`, `commands`, `files`, `reading`, `web` and `shared`.
  `packages/worker/tests/test_folders.py` holds which
  folder may import which. A new tool is a module in `tools`, a line
  in its table and a name in the shared list of tools.
- The common package has the folders `messaging` and `descriptions`.
  The modules beside them are `api`, `forms_of_secrets`, `lists`,
  `points`, `projects`, `results`, `skills`, `stored_events`,
  `states`, `system`, `users`, `messages` and `texts`.
  `packages/common/tests/test_folders.py` holds which part may import
  which.
- A folder `shared` holds what at least two folders of its package
  use. What one folder uses stays in that folder.
- The web interface has the folders `api`, `blocks`, `live` and
  `views` under `packages/frontend/src`. `blocks` holds the building
  blocks that the pages in `views` are made of. It imports none of
  the other three, and `packages/frontend/src/folders.test.ts` holds
  that. No test holds the imports of the other folders.

## Decisions so far

Decided 2026-12-28, unless a section names another date.

### The agents

- The agents are built on Pydantic AI.
- Agents can use models, MCP servers and skills.
- The first model gateway is LiteLLM. The gateway stays replaceable,
  and the system must also work without one.
- The gateway follows the long-term support line of LiteLLM, not its
  newest release.
- Embedding models are used where they help.
- There is no fixed workflow. Workflows are stored as description
  files, one per kind of problem. A dispatching agent picks one and
  spawns the agents in stages.
- An integration agent merges the results of the workers.
- A small coding model that has a question asks a larger model first.
  A further question goes to the agent that spawned it, which holds
  more context.
- A level that cannot solve a problem hands it to the level above,
  together with the context or a part of it.
- A model checks whether an agent may make a request or use a tool, and
  whether that is safe.
- The agents of one tree share a memory. This memory must be secure.
- At the end of a run an agent hands its important points to the
  instance above. That instance takes them in or drops them. This
  repeats up to the level of the project.
- A person can send a message to a running agent, pause it and take it
  over.
- A run survives a restart.
- Agents run on one machine or spread over several.

### The server and what it runs on

- A central server receives what the agents report. It is
  written in Python and keeps its data in PostgreSQL.
- A worker on another machine gets no direct access to the database.
- NATS is part of the plan.
- A worker reaches the system through NATS alone. Its events go up on
  a subject, and JetStream keeps them until the server has read them.
  Commands go down to it through NATS. A request that needs an answer
  is a request and reply over NATS, and the server answers it.
- The server alone writes to PostgreSQL. The browser talks to the
  server alone.
- The server gets three layers. One takes HTTP and WebSocket in and
  out. One decides and knows no HTTP, no SQL and no messaging. One
  reads and writes and decides nothing. Imports point down only. The
  first slice was built without the layers. They came with the second
  slice.
- The web interface is written in TypeScript with React, on top of the
  API of the server. It shows results, messages and the history in real
  time.
- The server shows the domain: runs, agents and costs. Grafana shows
  the technical side, the server included.
- Containers run with Docker Compose first. Kubernetes comes later.
- The containers are described by Compose files, in folders laid out
  by purpose: one per server the tests need, one for development, and
  later one for the images and one for operation.
- The first slice has four steps. One agent runs on the local machine
  and works on a small task through the model gateway. It reports its
  steps to the server. The server stores them in PostgreSQL. The web
  interface shows them as they arrive.
- A worker can also run without a container.

### The repository

- The repository holds several packages, with folders of their own for
  containers and documentation, and with quality rules and a set-up for
  all of them.
- The repository starts with five packages: what all share, the
  server, a Python client of the server, the worker that runs the
  agents, and the web interface. This cut is provisional.
- The quality tools are ruff, mypy and pytest. They hold these limits.
  A line has at most 88 characters. A function has a complexity of at
  most 10, at most 12 branches and at most 50 statements. The tests
  cover at least 80 % of the code. A module has at most 500 lines.
- The repository is local for now. It gets no CI and no release to PyPI
  before it moves to GitHub. Its history is replaced by a fresh initial
  commit at that point.
- An extension for VS Code is a separate project and is not built here.

### Decided 2026-12-29

- For now an agent does not report use cases nobody thought of. What
  rises is a question, to the level above or to the models it
  consults.
- Where results that are not code are stored is a setting. The first
  two places are a disk and the server.
- For now nothing limits which code goes to which model provider.
- No order of building is set after the first slice. The parts can
  be built in parallel.
- For now tasks are handed to workers and taken up again on
  JetStream, with a store for steps of this project. This part is
  enclosed, so that another solution can take its place.
- The client package is the Python client of the HTTP API of the
  server. It holds nothing else.
- The worker's side of the connection over NATS moves from the
  client package into the worker package. The move is part of the
  work on handing out tasks.
- The model gateway refuses requests once a spending limit is
  reached. The limit is about 30 euros. It is there so that a
  test caught in an endless loop does not spend the balance of
  the account.
- Runs against a real provider use the cheapest Claude model. The
  coordinator of a project is the exception. It uses one of the
  strongest models, for tests Claude Opus 5.6 at first, and a
  project can set its model.
- The modules of a package are grouped into folders by subject.
  A package gets a folder named `shared` for what at least two of
  its folders use: settings, errors, forms of data and helper
  functions. What one folder uses stays in that folder. A package
  of one module stays as it is. The package that all share gets
  no such folder.
- A shell command of an agent runs in a container.
- Agents work on a copy of a repository, not on the working state of
  a person. Not every agent gets a copy or a branch of its own.
  Agents can share one, and some have none.
- A shell command has no access to the network, unless the type of
  its agent allows it.
- Before a command runs, it passes fixed rules, then a judge, then a
  person when the judge is unsure. The judge is a model or an agent
  that the configuration names. The configuration switches the
  stage of the person on and off.
- A notice to the sender when the receiver of a message is idle, and
  background tasks for longer requests of an agent, are built after
  the tools that change something.
- The third slice is tried on a small repository of its own that
  is made from scratch.
- For now the image of the sandbox does not get the tools of many
  languages.
- The image of the sandbox gets libraries that make documents,
  tables and charts.
- An agent can search the web. A provisional tool for it is built
  first. How the search works in the end is open.
- Skills follow the format of Agent Skills.
- Text and small files of a project belong in a repository. Large
  files that are no text belong in the files of the project.
- For now an engineer works with Git on the command line, the
  remote included. How an agent works with the pipeline of a
  remote is open.
- A Git server in a container is the remote for trials and tests.
  It does not settle which product stands beside the server
  later.
- What a console carries from its earlier runs is summarized and
  not cut. What matters goes into the memory before.
- For now the type of the engineer allows the network for its
  commands, so that it can add the packages of a project. This is
  a state for trials and is not meant to stay. A command with a
  network can send the content of the working copy out. What
  takes its place is open. Two ways are noted in docs/IDEAS.md: a
  container that reaches the sources of packages alone, and a
  fixed step that adds a package.
- An agent reaches a Claude model with the protocol of Anthropic,
  through the gateway as before. The cache of the provider is
  switched on for these requests.
- For the start the credential for a Git remote lies in the
  container of the agent that works with the remote, in the
  settings of Git of its working copy. A command there can read
  it. This holds until something better is built. A gate between
  the container and the remote was tried and is put back.
- The branch of a thread is named
  `officina/<name of the project>_<id>/<short name of the thread>_<id>`.
  The name comes first and each id is whole.
- Branches with the old name are not converted. After the rework
  of the web interface the data of the trials is removed: the
  database of the server and the old branches in the repositories
  for trials. The user starts that, nobody else.
- A project can be archived. The name of an archived project is
  free again.
- Chats take the place of runs without a project. For now only a
  chat can be taken into a project, not a thread with work.
- The search of the web interface is small. It covers titles and
  descriptions. A search through the full text of tasks and of
  what agents wrote is not planned.
- Writing rules for all projects are a default, and a project
  comes before them. An agent gets its texts in the order type,
  all projects, project.
- In the input field of a chat the Enter key sends. Shift and
  Enter make a new line.
- Petrol is the accent colour of the web interface for now.
- The web interface is reworked from shared building blocks. A
  draft with made-up data comes first. It is built after the user
  agreed to the draft.

### Decided 2026-12-30

- When the result of a thread is confirmed, fixed code moves the
  branch that the threads of the project start at forward to that
  result, when the result follows from that branch in a straight
  line. No agent is needed for it.
- Otherwise that branch stays as it is, and the web interface
  says so. Fixed code merges nothing. An integration agent brings
  the work of the thread together with that branch, solves the
  conflicts and checks the result. After that the branch moves
  forward as above. The integration agent is a type of agent of
  its own. It is built together with the move, not later.
- A person who confirmed the result of a thread is not asked
  again when that work is brought together with the branch, also
  not after a solved conflict.
- Work that came together without a conflict needs no further
  confirmation. A solved conflict is checked by a second agent
  that reads the code, before the branch moves. Neither a person
  nor the coordinator confirms it.
- The coordinator of a project is told what kind of repository
  the project has.
- The integration agent and the agent that checks a solved
  conflict allow the network for their commands, as the engineer
  does. They need the packages of a project to run its tests.
  This is the same state for trials with the same risk.
- The notes of the coordinator become entries of the memory. They
  stay private: the coordinator and a person read them. The notes
  that exist are moved there, and nobody has to release them.
- The other agents keep no notes for now.
- Every agent gets a short text on the system itself, so that it can
  use the system better. It is a static text in a file of the folder
  `config`. The web interface does not show it.
- The coordinator of a project changes certain settings of the
  project when a person asks for it. For a start these are the links.
- The coordinator of a project also saves and changes the files of the
  project. Before that it only read them.
- A project tells apart what goes in and what comes out. What goes in
  are attachments: files that a person put there, links and folders.
  What comes out are results: files that agents saved.
- The web interface gets a page for each of the two, Attachments and
  Results. They take the place of the page Files. Files, links and
  folders are all handled on the page Attachments. Links and folders
  leave the settings of the project. Both pages have a search, for a
  start in the names alone.
- A project has five entries in the web interface, in this order:
  Console, Threads, Context, Results and Settings. Context holds what
  its agents are given: the instructions, the memory, the attachments
  and the skills. These four stand in this order in a second row of
  tabs on that page, in the same form and right below the first row.
  The bar at the side does not show them.
- The page Attachments shows its files, its links or its folders, one
  of them at a time. A third row of tabs switches between them, in the
  form of the two above. Each of the three has its own table, dialogs
  and errors.
- A list that can get long comes in pages, with filters and a search.
  One building block does the pages for every list of the web
  interface, so that no list does it in a way of its own.
- An agent is told at its start which attachments there are. It reads
  them and changes none. A person removes them. An agent reads and
  changes results. A person removes a result, and the coordinator does
  so when a person asks for it.
- An agent sees a picture of its project when its model can. Of a PDF,
  a Word document and an Excel table it gets the text.
- The console shows a file that a thread saved as a card below the
  answer that tells of it. The card stands out from the text and has
  signs and a style of its own. It shows a picture itself, a short
  piece of a text, and the sign of its kind for every other file.
- The card has a button for the preview and one for the download. A
  file without a preview has the download alone. The pages Attachments
  and Results use the same preview.
- For now nothing draws how a Word document or a PDF looks. A PDF gets
  a preview all the same when that is simple without such a program.
- This is built directly after the memory and the skills. The card and
  the preview come behind the pages Attachments and Results.
- An agent changes a Word document that exists in place. The skill for
  Word documents gets a program for that. It replaces text, adds and
  removes paragraphs and chapters, and changes values in tables. The
  format stays, and so does what a person changed by hand. It is built
  directly after the thirteenth slice.
- To keep what a document was made from, and to draw the pages of a
  document as pictures, are both put off. They stay as ideas.
- Two skills for coding are taken in. One refreshes what a project
  depends on, and one reviews a repository. Both exist for other
  agent systems and are adapted to this one.
- The agent that leads the review of a repository is a second
  exception from the cheapest Claude model. For a start it uses the
  one above it, Claude Sonnet 5.6. The agents that it spawns use the
  cheapest one. Trials are to stay cheap.
- For now the type of that agent allows the network for its commands,
  as the engineer does. The risk is the same.
- The agents that are still missing get a design and are built from
  it. For a start no person has to read the design before.
- The gateway names each model `<provider>/<model>`. The Claude
  models are `anthropic/haiku`, `anthropic/sonnet`,
  `anthropic/opus` and `anthropic/fable`. For now these names leave
  the version out and lead to the newest one. The provider of the
  models at Hetzner is `hetzner`, and their names keep the number.
- The project is named Officina for now. A Python package has the name
  `benethos_officina_<package>` in the code. On PyPI, as a command and
  as an image the name is `benethos-officina-<package>`. A setting
  begins with `OFFICINA_`, a branch of an agent with `officina/`.
- The server is called the central server of Officina.
- The package that runs the agents is named `worker` and the one of the
  web interface `frontend`. Their folders under `packages/` have these
  names, as the other three have theirs.
- The project counts as pre-alpha. The files of the Python packages
  and the main README say so. Stored data is carried over to a new
  version from the alpha at the earliest, maybe only from the beta.
  Before that it is not ruled out that all data is deleted.
- Three further parts are built: the history of an agent that works
  for long is compacted, chats, and users with the sign-in. They are
  built side by side where that is possible. The drafts of their
  pages hold for now.
- For now the types of the architect, of the builder and of the
  agent that brings the packages of a change together allow the
  network for their commands, as the engineer does. The architect
  works with the remote of a project as well. The risk is the same.
- The architect and the engineer may ask the adviser, which uses
  Claude Sonnet 5.6. No number of its own limits how often. The
  limits of a run hold.
- The coordinator corrects an entry of the memory by itself when a
  file of the repository shows that it is wrong. The memory of a
  project is to be current and correct.
- An architect has its design built without waiting for a person.
  It stops after the design and waits when the person asks for a
  design first, or when the context shows that the person wants to
  approve it.
- In a project whose Git server lies outside, an agent opens a
  request to merge there when a result is confirmed.
- A person can download a project as an archive, and single files
  of it. That is a small step after the chats.
- An agent may fetch public source code from an address that a
  project names as a link. It looks something up there and takes
  over an idea. It copies no code from there.
- The coordinator adds, changes and removes the files and folders
  among the attachments when a person asks for it, as it does with
  the links. That changes the decision above by which a person
  alone removes an attachment. A file that a person attached to a
  text can become an attachment in the same way.
- An agent looks at a picture in its working folder as well, such
  as a chart that it just made.
- An agent sees a photo in the format HEIC when that is simple to
  build.
- The response that makes a secret for a person shows it once: a
  first password, the secret for an app that shows codes, recovery
  codes and a token for a program. No later response shows it, and
  no log line holds it. This is the one exception from the rule
  that no secret stands in a response.
- An agent gets a short directory of the memory with its task. Each
  entry gets a line that says what it is for when it is stored, and
  the directory is made of these lines. When they do not fit the
  size of the directory, a model writes a directory by subject. It
  does so when the memory changes and not for each run. A design
  comes first.
- The coordinator also changes the instructions of the project when
  a person asks for it. No other setting is added for now.
- A removed file of a project can be brought back for 30 days. That
  is built as a step of its own.
- An agent sees the pages of a PDF as pictures, so that a scan or a
  page that is a picture can be read. It is built after the
  compacting. This changes the decision above by which nothing
  draws how a PDF looks. For a Word document that stays put off.

### Decided 2026-12-31

- A user sees the own chats alone.
- A user can store a text for the own agents. The agents of the runs
  that this user started get it. It stands before the instructions of
  the project.
- For now a person attaches files to a text in the console and in a
  thread as well, as in a chat. In a project such a file becomes an
  attachment of the project.
- The task of a person stays shown as it was typed.
- The sign-in is required. The server gets no way to run without
  it. Data from the time before can be deleted.
- Before a user is removed, the runs in the chats of that user are
  stopped.
- The container in which the commands of an agent run is named the
  sandbox. The image, the folder, the setting and the label take
  that name.
- The page Results of a project gets a second tab that shows the
  repository in a small way: a tree of its files, and a file to
  look at or to download. The tab stands there only for a project
  that has a repository. The row of tabs stands there in every
  project, with one tab where there is no repository. A minimal
  form is built first.
- The download of a whole project holds all data of the project
  that there is. That includes its memory and the histories of its
  threads and of its console. A credential of the project is not
  in it. A download of one part stands on the page of that part:
  the results and the repository.
- For now what an agent reports is not checked for the forms of a
  secret when the server stores it.
- When the project stands at a sound state, five things follow: a
  review of what is built so far, a rework of the web interface, a
  rework of the database schema, a rework of the folder `config`
  with the agent types, the workflows and the checks, and the
  documents are brought up to date. During that time no large
  change is made in the source code, least of all during the
  review.
- The rework of the database schema ends in one new first schema.
  It takes the place of the migrations so far. The project is not
  public yet, so the data from before need not be carried over.
- A commit that a Claude model worked on ends with the line
  `Co-Authored-By: Claude`, followed by the address of Anthropic
  that takes no reply. The line names no model, since the sessions
  work with different ones.
- The history of the repository goes to GitHub, and no fresh initial
  commit takes its place. This changes the decision of 2026-12-28
  above. Before that the messages of the commits are rewritten in
  two points. The line for Claude names no model in any of them, and
  the earlier name of the project gives way to Officina. The files
  of earlier commits keep the earlier name.
- The licence of Officina is the MIT License. It names the author
  as the holder of the copyright. Every Python package carries the
  text and names the licence in its description.
- The repository lies on GitHub since 2026-12-31, and is no longer
  local alone. A push happens on the word of the user alone. CI and
  a release to PyPI are not set up by that.

## Not decided

Everything that is not listed above is open. Among it: the details of
how tasks are handed to workers and taken up again, how a worker
without a container is secured, which roles the agents have, and what
a workflow file looks like. Ask before building on any of it.

How an agent gets a credential for a Git remote in the end is open
too. A decision of 2026-12-29 says where it lies for the start.
Before that no agent got one and nothing was pushed. That was listed
as a decision until 2026-12-29 and was none.

The design in docs/FIRST_SLICE.md beyond its first section holds for
the first slice. It is not a decision for the project. The same holds
for docs/SECOND_SLICE.md and the second slice.
docs/THIRD_SLICE.md beyond its first section is the design of the
third slice. It is not a decision for the project either.
docs/FOURTH_SLICE.md beyond its first section is the design of the
fourth slice. It is not a decision for the project either. The
same holds for docs/FIFTH_SLICE.md and the fifth slice, for
docs/SIXTH_SLICE.md and the sixth slice, for
docs/SEVENTH_SLICE.md and the seventh slice, for
docs/TENTH_SLICE.md and the tenth slice, for
docs/NINTH_SLICE.md and the ninth slice, for
docs/ELEVENTH_SLICE.md and the eleventh slice, for
docs/TWELFTH_SLICE.md and the twelfth slice, for
docs/THIRTEENTH_SLICE.md and the thirteenth slice, and for
docs/FOURTEENTH_SLICE.md and the fourteenth slice.
docs/PROJECT_LEVEL.md and docs/EIGHTH_SLICE.md are proposals as a
whole.
docs/MEMORY_DIRECTORY.md is a design that is built.
docs/SANDBOX.md is a proposal from its fourth section on. What
they say beyond the decisions listed above is no decision for the
project.
