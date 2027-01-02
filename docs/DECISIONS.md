# Decisions

This document says what is decided for Officina today. Each entry holds
as it stands here. A decision can change. Then its entry is replaced,
and the old one stays in the history of Git. What is not listed here is
open. The designs in this folder say how a part was built, and
[README.md](README.md) lists them.

The day in brackets is the day of the decision. An entry with two days
joins two decisions.

**Contents**

- [The system and its parts](#the-system-and-its-parts)
- [Agents and workflows](#agents-and-workflows)
- [Models and costs](#models-and-costs)
- [Commands, sandbox and network](#commands-sandbox-and-network)
- [Repositories and Git](#repositories-and-git)
- [Projects, threads and chats](#projects-threads-and-chats)
- [Files of a project](#files-of-a-project)
- [Memory, notes and skills](#memory-notes-and-skills)
- [Texts that agents get and the search of the web](#texts-that-agents-get-and-the-search-of-the-web)
- [The web interface](#the-web-interface)
- [Users, sign-in and secrets](#users-sign-in-and-secrets)
- [The repository of Officina](#the-repository-of-officina)
- [Open](#open)

## The system and its parts

- Agents run on one machine or spread over several. (2026-12-28)
- A central server receives what the agents report. It is written in
  Python and keeps its data in PostgreSQL. (2026-12-28)
- A worker on another machine gets no direct access to the database.
  (2026-12-28)
- A worker reaches the system through NATS alone. Its events go up on a
  subject, and JetStream keeps them until the server has read them.
  Commands go down to it through NATS. A request that needs an answer is
  a request and reply over NATS, and the server answers it. (2026-12-28)
- The server alone writes to PostgreSQL. The browser talks to the server
  alone. (2026-12-28)
- The server gets three layers. One takes HTTP and WebSocket in and out.
  One decides and knows no HTTP, no SQL and no messaging. One reads and
  writes and decides nothing. Imports point down only. The first slice
  was built without the layers. They came with the second slice.
  (2026-12-28)
- The server shows the domain: runs, agents and costs. Grafana shows the
  technical side, the server included. (2026-12-28)
- Containers run with Docker Compose first. Kubernetes comes later.
  (2026-12-28)
- A worker can also run without a container. (2026-12-28)
- One container serves the API and the pages of the web interface. The
  image of the server holds the built pages, and the server hands them
  out. (2027-01-02)
- An extension for VS Code is a separate project and is not built here.
  (2026-12-28)
- For now tasks are handed to workers and taken up again on JetStream,
  with a store for steps of this project. This part is enclosed, so that
  another solution can take its place. (2026-12-29)
- The client package is the Python client of the HTTP API of the server.
  It holds nothing else. (2026-12-29)
- The project is named Officina for now. A Python package has the name
  `benethos_officina_<package>` in the code. On PyPI, as a command and
  as an image the name is `benethos-officina-<package>`. A setting
  begins with `OFFICINA_`, a branch of an agent with `officina/`.
  (2026-12-30)
- The project counts as pre-alpha. The files of the Python packages and
  the main README say so. Stored data is carried over to a new version
  from the alpha at the earliest, maybe only from the beta. Before that
  it is not ruled out that all data is deleted. (2026-12-30)
- The database has one first schema. It took the place of the earlier
  migrations. Until the project reaches the alpha status, a change of
  the schema goes into that first schema and no migration is written. A
  database of an older state is set up anew. (2026-12-31 and
  2027-01-01)
- Agent types, workflows and checks are stored in the form that the
  code has for them. A change that takes away or renames a field
  there, a tool or another value to choose from raises the number of
  the schema. So does a new field without a default. The server reads
  every stored one when it starts. It refuses a database that holds
  one it cannot read, and reads none in part. (2027-01-01)

## Agents and workflows

- The agents are built on Pydantic AI. (2026-12-28)
- Agents can use models, MCP servers and skills. (2026-12-28)
- There is no fixed workflow. Workflows are stored as description files,
  one per kind of problem. A dispatching agent picks one and spawns the
  agents in stages. (2026-12-28)
- An integration agent merges the results of the workers. (2026-12-28)
- A small coding model that has a question asks a larger model first. A
  further question goes to the agent that spawned it, which holds more
  context. (2026-12-28)
- A level that cannot solve a problem hands it to the level above,
  together with the context or a part of it. (2026-12-28)
- A person can send a message to a running agent, pause it and take it
  over. (2026-12-28)
- A run survives a restart. (2026-12-28)
- An agent pauses when there is trouble with the model gateway or with
  the provider of a model, and does not fail. Money that is used up is
  such trouble too. When money, a key or the model is the reason, the
  agent waits for a person, and that wait has no end. (2027-01-01)
- What a console carries from its earlier runs is summarized and not
  cut. What matters goes into the memory before. (2026-12-29)
- Every agent gets a short text on the system itself, so that it can use
  the system better. It is a static text in a file of the folder
  `config`. The web interface does not show it. (2026-12-30)
- Two skills for coding are taken in. One refreshes what a project
  depends on, and one reviews a repository. Both exist for other agent
  systems and are adapted to this one. (2026-12-30)
- The architect and the engineer may ask the adviser, which uses Claude
  Sonnet 5.6. No number of its own limits how often. The limits of a run
  hold. (2026-12-30)
- An architect has its design built without waiting for a person. It
  stops after the design and waits when the task asks for the design
  alone, when the person asks for a design first, or when the context
  shows that the person wants to approve it. A design after which it
  stops is a file in the repository, and a copy of it is saved among
  the results of the project. (2026-12-30 and 2027-01-01)
- The researcher judges for itself whether it answers a question
  alone. It does when it can read what the question needs, when a few
  commands show all that it needs, or when the question asks about the
  history of the repository. It then reads the files itself, and no
  review follows. Others read for it when the question has parts that
  can be answered apart from each other, or when it needs more read
  than one agent can take in. (2027-01-01)
- The researcher may look into the history of a repository with
  commands, and count or try something out with a short script. It
  works in a copy that is thrown away, without a network and without
  a remote, and nobody is asked. (2027-01-01)
- The text of a request to merge is written by an agent type of its
  own, which the server alone starts. Its commands reach no network and
  no remote, and it has no memory. (2027-01-01)

## Models and costs

- The first model gateway is LiteLLM. The gateway stays replaceable, and
  the system must also work without one. (2026-12-28)
- The gateway follows the long-term support line of LiteLLM, not its
  newest release. (2026-12-28)
- Embedding models are used where they help. (2026-12-28)
- For now nothing limits which code goes to which model provider.
  (2026-12-29)
- The model gateway refuses requests once a spending limit is reached.
  The limit is about 30 euros. It is there so that a test caught in an
  endless loop does not spend the balance of the account. (2026-12-29)
- Runs against a real provider use the cheapest Claude model. The
  coordinator of a project is the exception. It uses one of the
  strongest models, for tests Claude Opus 5.6 at first, and a project
  can set its model. (2026-12-29)
- An agent reaches a Claude model with the protocol of Anthropic,
  through the gateway as before. The cache of the provider is switched
  on for these requests. (2026-12-29)
- The agent that leads the review of a repository is a second exception
  from the cheapest Claude model. For a start it uses the one above it,
  Claude Sonnet 5.6. The agents that it spawns use the cheapest one.
  Trials are to stay cheap. (2026-12-30)
- The gateway names each model `<provider>/<model>`. The Claude models
  are `anthropic/haiku`, `anthropic/sonnet`, `anthropic/opus` and
  `anthropic/fable`. For now these names leave the version out and lead
  to the newest one. The provider of the models at Hetzner is `hetzner`,
  and their names keep the number. (2026-12-30)
- The model and the effort of an agent type change on the word of the
  user alone. That holds for a trial as well, and for a change to a
  cheaper model or a lower effort. (2027-01-01)

## Commands, sandbox and network

- A model checks whether an agent may make a request or use a tool, and
  whether that is safe. (2026-12-28)
- A shell command of an agent runs in a container. (2026-12-29)
- A shell command has no access to the network, unless the type of its
  agent allows it. (2026-12-29)
- Before a command runs, it passes fixed rules, then a judge, then a
  person when the judge is unsure. The judge is a model or an agent that
  the configuration names. The configuration switches the stage of the
  person on and off. (2026-12-29)
- For now the type of the engineer allows the network for its commands,
  so that it can add the packages of a project. This is a state for
  trials and is not meant to stay. A command with a network can send the
  content of the working copy out. What takes its place is open. Two
  ways are noted in docs/IDEAS.md: a container that reaches the sources
  of packages alone, and a fixed step that adds a package. (2026-12-29)
- The integration agent and the agent that checks a solved conflict
  allow the network for their commands, as the engineer does. They need
  the packages of a project to run its tests. This is the same state for
  trials with the same risk. (2026-12-30)
- For now the type of the agent that leads the review of a repository
  allows the network for its commands, as the engineer does. The risk is
  the same. (2026-12-30)
- For now the types of the architect, of the builder and of the agent
  that brings the packages of a change together allow the network for
  their commands, as the engineer does. The architect works with the
  remote of a project as well. The risk is the same. (2026-12-30)
- The container in which the commands of an agent run is named the
  sandbox. The image, the folder, the setting and the label take that
  name. (2026-12-31)
- For now what an agent reports is not checked for the forms of a secret
  when the server stores it. (2026-12-31)
- Four kinds of commands pass by a fixed rule for every agent with
  commands: the tests with `uv`, the name of the last commit, the
  date, and a look into the history of the repository with options
  that only read. They came in addition to those that passed already,
  and the folder `config/checks` holds the whole list. (2027-01-01)
- Commands that only read pass by a fixed rule as well: `echo` with
  plain words, `find` without an option that writes or starts
  something, `sed -n` that prints lines by their numbers, and an error
  output that is thrown away. (2027-01-02)
- A test that passes by a fixed rule runs on a copy of the folder. The
  copy is thrown away after the run, and nothing that the test wrote
  stays. (2027-01-02)
- Where the type of an agent has a network, adding a package that the
  task needs counts as ordinary work. The judge lets it pass.
  (2027-01-01)
- The judge of a type that works with a remote reads the instructions
  of the project. A plain push that the task or these instructions ask
  for counts as ordinary work. A push that is forced, that removes a
  branch, that names several branches or that sends a tag still goes to
  a person. (2027-01-01)
- The image of the sandbox gets no library for each file format by
  default. A sandbox is to get what a task needs in one general way.
  That way is open. A list of allowed packages is one candidate, and it
  is hard to keep. (2027-01-01)

## Repositories and Git

- Agents work on a copy of a repository, not on the working state of a
  person. Not every agent gets a copy or a branch of its own. Agents can
  share one, and some have none. (2026-12-29)
- Text and small files of a project belong in a repository. Large files
  that are no text belong in the files of the project. (2026-12-29)
- For now an engineer works with Git on the command line, the remote
  included. How an agent works with the pipeline of a remote is open.
  (2026-12-29)
- For the start the credential for a Git remote lies in the container of
  the agent that works with the remote, in the settings of Git of its
  working copy. A command there can read it. This holds until something
  better is built. A gate between the container and the remote was tried
  and is put back. (2026-12-29)
- The branch of a thread is named
  `officina/<name of the project>_<id>/<short name of the thread>_<id>`.
  The name comes first and each id is whole. (2026-12-29)
- Branches with the old name are not converted. After the rework of the
  web interface the data of the trials is removed: the database of the
  server and the old branches in the repositories for trials. The user
  starts that, nobody else. (2026-12-29)
- When the result of a thread is confirmed, fixed code moves the branch
  that the threads of the project start at forward to that result, when
  the result follows from that branch in a straight line. No agent is
  needed for it. (2026-12-30)
- Otherwise that branch stays as it is, and the web interface says so.
  Fixed code merges nothing. An integration agent brings the work of the
  thread together with that branch, solves the conflicts and checks the
  result. After that the branch moves forward as above. The integration
  agent is a type of agent of its own. It is built together with the
  move, not later. (2026-12-30)
- A person who confirmed the result of a thread is not asked again when
  that work is brought together with the branch, also not after a solved
  conflict. (2026-12-30)
- Work that came together without a conflict needs no further
  confirmation. A solved conflict is checked by a second agent that
  reads the code, before the branch moves. Neither a person nor the
  coordinator confirms it. (2026-12-30)
- In a project whose Git server lies outside, an agent opens a request
  to merge there when a result is confirmed. (2026-12-30)
- An agent may fetch public source code from an address that a project
  names as a link. It looks something up there and takes over an idea.
  It copies no code from there. (2026-12-30)
- The system gives a project its repository and names it. Nobody enters
  the name of a repository, and no administrator does. (2027-01-01)

## Projects, threads and chats

- A project can be archived. The name of an archived project is free
  again. (2026-12-29)
- Chats take the place of runs without a project. For now only a chat
  can be taken into a project, not a thread with work. (2026-12-29)
- The coordinator of a project changes certain settings of the project
  when a person asks for it. For a start these are the links. It adds
  a link without asking when the person wrote the address of a source
  in a text of their own. It suggests every other source.
  (2027-01-01)
- The coordinator of a project also saves and changes the files of the
  project. Before that it only read them. (2026-12-30)
- The coordinator also changes the instructions of the project when a
  person asks for it. No other setting is added for now. (2026-12-30)
- The coordinator of a project may act in every thread of that project,
  also in one that a person opened. (2026-12-31)
- The coordinator of a project writes only a file of a few lines
  itself. Requirements, a design, an architecture, a plan and a concept
  are made in a thread, also when they are short. (2027-01-01)
- In a project where a person confirms each result, the server refuses
  a coordinator that takes a result over itself. The thread stays open
  until the person decided. The person takes the result over or closes
  the thread without it, on the page of the thread or among what waits
  for a person. The coordinator learns of the decision once it is
  settled what became of the result. (2027-01-01)
- A result that somebody took over and that did not arrive stands among
  what waits for a person. It stays there until somebody asks for it
  again or leaves it on its branch. (2027-01-01)
- A closed thread can be opened again, by a person on its page and by
  the coordinator when it gives the thread a further task. What was
  taken over before stays taken over. Later work is taken over anew,
  and nothing leaves the system before that. (2027-01-01)
- The end of a thread does not start a run of the coordinator when
  there is nothing for it to do. It learns of the end with its next
  run. (2027-01-01)
- A project has one owner. It is the user who entered it. Shared
  ownership is not built for now. (2027-01-01)
- The owner can hand a project over to another user. The credential
  for the Git remote of the project is removed then. (2027-01-01)
- An administrator who removes a user names the user who gets the
  projects of the removed one. (2027-01-01)
- Every user sees the names of all active users. (2027-01-01)
- A project is private until its owner shares it. For now the owner
  shares it with single users, named one by one, for reading or for
  writing. (2027-01-01)
- A user with reading access sees all of a project. The download of
  the project for such a user holds its memory, its histories and the
  files of its repository. (2027-01-01)
- A user with writing access to a project operates its agents, inside
  the settings of the project. Such a user changes no setting of it.
  This stays so for now. (2027-01-01)
- For now a user with writing access does not decide on a command
  that the check stopped, and removes no file from the results.
  (2027-01-01)
- A user with writing access does not delete a project for good.
  (2027-01-01)
- Who hands a project over keeps writing access to it. The new owner
  can end that access. (2027-01-01)
- An administrator sees no project of another user without an access
  to it. (2027-01-01)
- Two users can give their projects the same name. (2027-01-01)
- A user sees the own chats and those shared with that user. An
  administrator sees no chat of another user without an access to it.
  (2026-12-31 and 2027-01-01)
- The owner of a chat shares it with single users, for reading or for
  writing. Only a user with writing access writes in a shared chat.
  (2027-01-01)
- A chat has one owner, the user who began it. It is not handed over
  for now. The chats of a removed user are shown to nobody any more,
  the shared ones too. (2027-01-01)
- For now a person attaches files to a text in the console and in a
  thread as well, as in a chat. In a project such a file becomes an
  attachment of the project. (2026-12-31)
- A person can download a project as an archive, and single files of it.
  The download of a whole project holds all data of the project that
  there is. That includes its memory and the histories of its threads
  and of its console. A credential of the project is not in it. A
  download of one part stands on the page of that part: the results and
  the repository. (2026-12-30 and 2026-12-31)
- A person chooses the state of a repository that is packed for the
  download: a branch, a tag or a commit by its hash. Without a choice
  it is the state where a new thread starts. One pack per project is
  kept, without the history and without a list of commits. The
  download stands beside the button that packs. The tags of a remote
  are fetched for this choice alone, and no agent gets them.
  (2027-01-01)

## Files of a project

- Every project keeps its files at the server. There is no place for
  files on a disk of the workers, and no setting for the place.
  (2027-01-01)
- A project tells apart what goes in and what comes out. What goes in
  are attachments: files that a person put there and links. What comes
  out are results: files that agents saved. A project names no folder
  of a worker for its agents to read. (2026-12-30 and 2027-01-01)
- An agent that reads a source from outside has no network and no
  remote. It may not start an agent that has one, and it does not
  work in the folder of such an agent.
  The question of a search is the one way out that it may have. An
  agent with a network lets a researcher read and may start one for
  that. The coordinator reads no source itself. (2027-01-01)
- An agent follows what a source names only below the address that a
  person named. It names every other address in its answer, and the
  person decides. A page that a search of the same run found is read
  as before. (2027-01-01)
- A file that an agent saves for a project may load something from
  outside when it is opened, and a page may hold a script. Officina
  refuses no file for that. (2027-01-02)
- An agent is told at its start which attachments there are. It reads
  the files among them, and what lies behind a link by the rule on
  sources from outside. It changes none, apart from the coordinator. A
  person removes them. The coordinator adds, changes and removes the
  files among the attachments when a person asks for it,
  as it does with the links. A file that a person attached to a text
  can become an attachment in the same way. An agent reads and changes
  results. A person removes a result, and the coordinator does so when
  a person asks for it. (2027-01-01)
- An agent sees a picture of its project when its model can. Of a PDF, a
  Word document and an Excel table it gets the text. An agent also sees
  the pages of a PDF as pictures, so that a scan or a page that is a
  picture can be read. (2026-12-30)
- For now nothing draws how a Word document looks. To draw its pages as
  pictures is put off and stays as an idea. A PDF gets a preview for a
  person when that is simple without a program that draws it.
  (2026-12-30)
- An agent changes a Word document that exists in place. The skill for
  Word documents gets a program for that. It replaces text, adds and
  removes paragraphs and chapters, and changes values in tables. The
  format stays, and so does what a person changed by hand. It is built
  directly after the thirteenth slice. (2026-12-30)
- To keep what a document was made from is put off. It stays as an idea.
  (2026-12-30)
- An agent looks at a picture in its working folder as well, such as a
  chart that it just made. (2026-12-30)
- A removed file of a project can be brought back for 30 days. That is
  built as a step of its own. (2026-12-30)
- The page Results of a project gets a second tab that shows the
  repository in a small way: a tree of its files, and a file to look at
  or to download. The tab stands there only for a project that has a
  repository. The row of tabs stands there in every project, with one
  tab where there is no repository. A minimal form is built first.
  (2026-12-31)

## Memory, notes and skills

- The agents of one tree share a memory. This memory must be secure.
  (2026-12-28)
- At the end of a run an agent hands its important points to the
  instance above. That instance takes them in or drops them. This
  repeats up to the level of the project. (2026-12-28)
- Skills follow the format of Agent Skills. (2026-12-29)
- A skill can say that it needs a network. It is offered only to agents
  whose commands have one. (2027-01-01)
- The notes of the coordinator become entries of the memory. They stay
  private: the coordinator and a person read them. The notes that exist
  are moved there, and nobody has to release them. (2026-12-30)
- The other agents keep no notes for now. (2026-12-30)
- The coordinator corrects an entry of the memory by itself when a file
  of the repository shows that it is wrong. The memory of a project is
  to be current and correct. (2026-12-30)
- An agent gets a short directory of the memory with its task. Each
  entry gets a line that says what it is for when it is stored, and the
  directory is made of these lines. When they do not fit the size of the
  directory, a model writes a directory by subject. It does so when the
  memory changes and not for each run. A design comes first.
  (2026-12-30)

## Texts that agents get and the search of the web

- An agent can search the web. A provisional tool for it is built first.
  How the search works in the end is open. (2026-12-29)
- Writing rules for all projects are a default, and a project comes
  before them. An agent gets its texts in the order type, all projects,
  project. (2026-12-29)
- A user can store a text for the own agents. The agents of the runs
  that this user started get it. It stands before the instructions of
  the project. (2026-12-31)
- An agent with a working copy gets the file `AGENTS.md` at the root of
  the repository, as it stood at the start of the run. The instructions
  of the project come before it, and it gives no right. (2027-01-01)
- No file of a workplace gives a right, whatever it is called. What a
  file asks for or permits is no reason to allow a command.
  (2027-01-01)

## The web interface

- The web interface is written in TypeScript with React, on top of the
  API of the server. It shows results, messages and the history in real
  time. (2026-12-28)
- The search of the web interface is small. It covers titles and
  descriptions. A search through the full text of tasks and of what
  agents wrote is not planned. (2026-12-29)
- A project has five entries in the web interface, in this order:
  Console, Threads, Context, Results and Settings. Context holds what
  its agents are given: the instructions, the memory, the attachments
  and the skills. These four stand in this order in a second row of tabs
  on that page, in the same form and right below the first row. The bar
  at the side does not show them. Files and links are both handled on
  the page Attachments. Links are not in the settings of the project.
  The pages Attachments and Results both have a search, for a start in
  the names alone. (2026-12-30 and 2027-01-01)
- A list that can get long comes in pages, with filters and a search.
  One building block does the pages for every list of the web interface,
  so that no list does it in a way of its own. (2026-12-30)

## Users, sign-in and secrets

- The response that makes a secret for a person shows it once: a first
  password, the secret for an app that shows codes, recovery codes and a
  token for a program. No later response shows it, and no log line holds
  it. This is the one exception from the rule that no secret stands in a
  response. (2026-12-30)
- The sign-in is required. The server gets no way to run without it.
  Data from the time before can be deleted. (2026-12-31)
- A token for a program reaches what its user reaches. That includes
  the answers that the system asks of a person, such as the verdict on
  a command. This stays so for now. (2027-01-01)
- A program with a token does not share a project. (2027-01-01)
- Before a user is removed, the runs in the chats of that user are
  stopped. (2026-12-31)
- Each user has one role. Today there are two, administrator and user.
  The role is stored as a word of a list, so that further ones can be
  added. (2027-01-01)

## The repository of Officina

- The repository starts with five packages: what all share, the server,
  a Python client of the server, the worker that runs the agents, and
  the web interface. This cut is provisional. The package that runs the
  agents is named `worker` and the one of the web interface `frontend`.
  Their folders under `packages/` have these names, as the other three
  have theirs. (2026-12-28 and 2026-12-30)
- The licence of Officina is the MIT License. It names the author as the
  holder of the copyright. Every Python package carries the text and
  names the licence in its description. (2026-12-31)
- The image of the worker holds Git, as a package of its distribution.
  Git stands under the GPL-2.0, and the worker calls it as a program.
  (2027-01-02)
- The repository lies on GitHub since 2026-12-31, and is no longer local
  alone. A push happens on the word of the user alone. A release to
  PyPI is not set up by that. (2026-12-31)
- Each push to `main` and each pull request is checked on GitHub. The
  run is built from the shared workflows of the organisation and from
  jobs of its own for the tests with PostgreSQL and NATS. It leaves out
  the tests that need the sandbox or the Git server. A run should take
  about five minutes at most. One finding of the audit of the
  Python packages is waived. A job on Windows is not set up.
  (2027-01-01)
- The tests with the sandbox and the Git server run after each push
  to `main`. Every test runs once a night, on the lowest and the
  newest version of Python. No pull request waits for either.
  (2027-01-01)
- The Python packages support Python 3.11 to 3.15. (2027-01-01)
- The repository gets no version tag before the alpha state.
  (2027-01-01)

## Open

Everything that is not listed above is open. Ask before building on any
of it. Among it:

- the details of how tasks are handed to workers and taken up again,
- how a worker without a container is secured,
- which roles the agents have,
- what a workflow file looks like,
- how an agent gets a credential for a Git remote in the end. A decision
  of 2026-12-29 says where it lies for the start.
