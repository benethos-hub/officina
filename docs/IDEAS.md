# Ideas

Collected 2026-12-28. This file holds the ideas for Officina in one
place. It is a collection, not a design.
[DECISIONS.md](DECISIONS.md) lists what is decided, and
[AGENTS.md](../AGENTS.md) how to work in the repository.

Each point carries its state:

- **Decided.** Settled on the date of this file, or on the date the
  point names. Also listed in DECISIONS.md.
- **Idea.** Collected, not decided.
- **Open.** A question without an answer yet.

What this file says about Pydantic AI, LiteLLM and NATS comes from their
documentation as read on 2026-12-28. The pages are listed in
[section 17](#17-sources). A point marked **(to verify)** was seen in an
index or a summary only, or was not checked against a source.

**Contents**

- [1. Goal](#1-goal)
- [2. Building blocks](#2-building-blocks)
- [3. Agent types and roles](#3-agent-types-and-roles)
- [4. Workflows](#4-workflows)
- [5. What rises up the tree](#5-what-rises-up-the-tree)
- [6. Consultation](#6-consultation)
- [7. Intervening in a running agent](#7-intervening-in-a-running-agent)
- [8. The memory of the agents](#8-the-memory-of-the-agents)
- [9. Security](#9-security)
- [10. The server](#10-the-server)
- [11. Messaging and task handling](#11-messaging-and-task-handling)
- [12. Models and the gateway](#12-models-and-the-gateway)
- [13. Monitoring and costs](#13-monitoring-and-costs)
- [14. Deployment](#14-deployment)
- [15. Repository and quality rules](#15-repository-and-quality-rules)
- [16. Functions known from other coding agents](#16-functions-known-from-other-coding-agents)
- [17. Sources](#17-sources)
- [18. Open questions](#18-open-questions)

## 1. Goal

- **Decided.** Officina is a general-purpose agent system with coding
  abilities, for running IT projects and other digital projects.
- **Decided.** The agents are built on Pydantic AI.
- **Decided.** Agents run on one machine or spread over several.
- **Decided.** A run survives a restart.
- **Idea.** The system goes beyond code. Conceivable results are
  project plans, Word and Excel files, other files and graphics.
  Roughly, it covers everything that can be managed digitally.
- **Open.** What the work beyond code needs in detail: taking in
  requirements, estimating, tracking progress, documentation, test
  plans, acceptance and delivery.

Pydantic AI comes with a package of ready parts, the harness. It covers
file and shell tools, workspaces and sandboxes, sub-agents, an advisor
model, a memory, permissions, a judge for tool calls and the saving of
steps. Three parts have no ready counterpart and are the work of this
project: the format and handling of workflows, the server with its
handling of tasks, and the memory of a whole tree of agents.

## 2. Building blocks

What an installation is put together from.

| Block | What it is | State |
|---|---|---|
| Agent types | a prompt, a model, tools and rules under one name | Idea, see section 3 |
| Models | reached through a gateway or directly | Decided |
| MCP servers | tools from outside | Decided |
| Skills | instructions an agent loads when it needs them | Decided and built, see section 8 |
| Built-in tools | files, shell, web search, browser | Idea |
| Workspaces | where an agent works: a folder, a container, a sandbox | Idea |
| Workflows | which agents work together in which order | Decided, see section 4 |
| Rules and approvals | what an agent may do and when a person is asked | Idea, see section 9 |
| Hooks | fixed checks the system runs itself, such as tests before an agent reports it is done | Idea |
| Triggers | what starts a run: a person, a schedule, a ticket, a webhook | Idea |
| Memory | what agents know across runs | Decided and built, see section 8 |
| Credentials | tokens for Git, MCP servers and models, limited per agent | Open |
| Bundles | agent types, skills, workflows and hooks handed on as one package | Idea |

## 3. Agent types and roles

- **Idea.** Agents are generic. An agent type is a description with a
  name, a prompt, a model, tools, MCP servers, skills and rules. A
  registry in the server holds the types. An agent sees the catalogue
  and asks the server to spawn a type when it needs one.
- **Idea.** A role such as architect is an entry of the registry, not
  code of its own. Further roles for work beyond code are further
  entries.
- **Idea.** A setting has a default at the agent type. A workflow can
  override it for one instance, within the limits of the project.
- **Idea, 2026-12-29.** The descriptions live at the server and not
  only as files that it reads at its start: agent types, workflows,
  skills and checks. A person adds one, changes one, takes one in
  from a file and hands one out as a file, in the web interface and
  through the API. The files in the folder `config` then are what
  a fresh system starts with.
- **Idea, 2026-12-29.** The gateway keeps what belongs to models:
  which ones there are, the keys of the providers and the limits of
  spending. A description at the server names a model by its
  logical name and holds no key. So a description that is handed
  out carries no secret. The server could check a name against the
  models that are reachable when a description is entered. **Open:**
  what a changed description means for a run that works, who may
  change a check for commands, and whether a project gets a key
  with a limit of its own at the gateway.
- **Idea, 2026-12-29.** The server holds the descriptions. As an
  option it takes skills and the like in from the gateway, or keeps
  them in step with it. Nothing depends on that option.
- **Open, 2026-12-29.** The gateway offers more than models, so the
  two overlap. Which of it Officina uses is open. MCP servers are
  where the gateway fits most plainly: they need keys, and the
  gateway keeps keys. A type would then name an MCP server as it
  names a model. The system must also work without a gateway, so
  nothing may exist at the gateway alone.

The documentation of LiteLLM was read on 2026-12-29. It describes
three parts beyond models. Skills in the format with a file
`SKILL.md` can be created, listed, read and deleted. They lie at
Anthropic or in the database of the gateway, and those in the
database can be searched by meaning. The page does not say that the
gateway runs a skill for a model. One endpoint leads to MCP servers,
with access for each key. Agents that speak the A2A protocol can be
added and called. Whether the release that this project pins holds
all three was not checked.

Pydantic AI can load an agent from a description file with its model,
instructions, tools and MCP servers. That file has no field for
sub-agents. LiteLLM has a registry for agents as well. It lists agents
that already run, by their address, with access rights, a search and
logging. It holds no descriptions that new instances are made from
**(to verify)**.

Roles collected so far:

| Role | Its question | Its result |
|---|---|---|
| Product owner | What is needed, and how is it known to be done? | requirements, acceptance criteria, scope |
| Architect | What is built, and within which restrictions? | the parts of the solution, interfaces, restrictions that can be checked |
| Engineer | How is it built? | the detailed design, work packages, their order |
| Builder | builds one work package | the change, with its tests |
| Integration agent | merges the results of the builders | one integrated state |
| Reviewer | judges and rates the result | findings, each with its place and evidence |
| Dispatcher | picks the workflow for a problem | a started run |
| Knowledge keeper | keeps the knowledge of the project current | the memory of the project, notices of what is new |

**Built 2026-12-30.** Each of these roles has an agent type in the folder
`config` now. The integration agent is two types. The `integrator` works
on the result of a thread and the `package-integrator` on the packages of
one change. There are several reviewers, one for each kind of work. The
`memory-keeper` does a part of what a knowledge keeper does. It goes
through the memory when a person asks for it. A builder is not called a
worker, since that is the program that runs the agents.

- **Decided.** An integration agent merges the results of the workers.
- **Idea.** The architect says what is built and within which
  restrictions. The engineer says how. The engineer takes the place of
  a pure planner, because it can cut the packages with technical
  judgement and answer the questions of the workers.
- **Idea.** A product owner stands above the architect. It accepts the
  result against the acceptance criteria. A workflow for a small fix
  leaves this level out.
- **Idea.** The product owner and the dispatcher could be one role at
  the start.
- **Idea.** New use cases enter from outside, through the product
  owner.
- **Decided 2026-12-29.** For now an agent does not report use cases
  nobody thought of. What rises is a question, to the level above or
  to the models it consults.
- **Idea.** A knowledge keeper is a role of its own, since its work
  spans runs and belongs to no single task.
- **Idea.** A project manager could be the role that keeps the
  knowledge of the project current, in place of a knowledge keeper.
  **Open:** which of the two.
- **Idea.** An admin agent is a role that starts and ends containers
  and sets the conditions under which they run.
  It gets tools of its own for that.
- **Idea.** Such a role could also only read. It notices what runs
  out of bounds, such as the memory in use or the number of
  containers.
- **Idea.** Some part of the orchestration watches the resources of
  the machines, acts when a bound is passed and reports it. Whether
  this part is an agent or plain code is open.
- **Open.** The full list of roles, their names and the model of each.
- **Proposed 2026-12-30.** [TENTH_SLICE.md](TENTH_SLICE.md) holds the
  roles of a change, and [FOURTEENTH_SLICE.md](FOURTEENTH_SLICE.md)
  those beside it: a writer of documents, a product owner and a keeper
  of the memory. The coordinator of a project does the work of a
  project manager there. Both slices are built.

## 4. Workflows

- **Decided.** There is no fixed workflow. Workflows are stored as
  description files, one per kind of problem. A dispatching agent picks
  one and spawns the agents in stages.
- **Idea.** The catalogue of workflows lives in the server. A workflow
  names agent types, their order, what runs in parallel, where a review
  loops back and where a person approves.
- **Idea.** A workflow file is written like a prompt. It describes
  the flow in text.
- **Open.** What a workflow file looks like in detail.

One flow as an example, not as the rule: the architect designs, the
engineer cuts work packages, three workers build them in parallel, an
integration agent merges, a reviewer rates the result, and the findings
go back to workers until the review passes.

- **Idea.** Whether rework goes to the same worker, which knows the
  place, or to a fresh one is a setting of the workflow.
- **Idea.** A new workflow or a changed prompt starts with approvals
  switched on and loses them after it was evaluated.
- **Idea.** A prompt has a version.

Pydantic AI offers three ways to steer several agents: code that calls
one agent after the other, sub-agents the model delegates to, and a
graph. For workflows that the server hands out as tasks, the server
steers, and the built-in sub-agents stay for small delegations inside
one process.

## 5. What rises up the tree

Four things move from an agent to the level above: a question, a point
for the memory, an observation and a decision.

- **Decided.** A small coding model that has a question asks a larger
  model first. A further question goes to the agent that spawned it,
  which holds more context.
- **Decided.** A level that cannot solve a problem hands it to the
  level above, together with the context or a part of it.
- **Idea.** All four are one mechanism: a matter with a kind. Each
  level can close it, take advice on it or pass it on. The last level
  is a person.
- **Idea.** Who may close which kind of matter is a setting, per kind,
  per level, per project and per workflow.
- **Idea.** An escalation names the problem, what was tried and what
  the advisers said. It carries a summary and references to steps,
  commits and memory entries. The level above loads more from the
  server when it needs it.
- **Idea.** Only the branch that waits for an answer stops. The rest of
  the tree works on.
- **Idea.** An agent that escalates often is a signal: its packages are
  cut badly or its model is too weak for the role. The server shows it.
- **Idea.** Every decision is stored with who decided, on what basis
  and with which opinions.
- **Idea.** A decision that changes the scope waits for the next run in
  the first version. A person can call up a waiting matter at any time
  and decide it at once.

The harness has a tool for a question to the parent. It holds a waiting
question in the memory of the running process, and its documentation
says that durable tasks cannot use it. So questions that survive a
restart are stored by the server.

## 6. Consultation

- **Idea.** Consultation is a concept of its own. An agent puts a
  matter to several models. Each gives an opinion. The agent decides
  and stays responsible. It is advice, not a vote.
- **Idea.** An opinion has a fixed form: a recommendation, the reasons,
  the risks, how sure the adviser is and what information is missing.
- **Idea.** The advisers answer apart from each other and have no
  tools. They come from different model families, since models of one
  family tend to err alike.
- **Idea.** The matter is put as an abstract problem, without the code
  and the details of the project. This is to be tried. It keeps project
  data away from several providers, costs less and leaves no foreign
  text that could carry an instruction. The risk is that the detail
  that matters gets lost.
- **Idea.** An adviser can have tools of its own, such as a search of
  the web. As an agent type it names them like any other type. The
  adviser has none so far. **Open:** how foreign text is kept from
  giving instructions. Today the text that comes with it says that
  it is information.
- **Decided 2026-12-29.** An agent can search the web. A
  provisional tool for it is built first. How the search works in
  the end is open. The tool is built. The type `web-researcher` has
  it, and a worker searches only when its settings say so.
- **Idea.** Strong disagreement among the advisers is a reason to hand
  the matter up.
- **Idea.** Consultation is possible on every level and graded by
  level: more advisers and a duty to consult at the top, one adviser at
  the discretion of the agent at the bottom. A run has a budget for
  consultations.
- **Idea.** The settings stand at the agent type and can be overridden
  for an instance.
- **Open.** Which levels and occasions get a consultation, and with how
  many advisers.
- **Proposed 2026-12-30** in [FOURTEENTH_SLICE.md](FOURTEENTH_SLICE.md).
  The architect and the engineer ask one adviser about a hard question,
  and two about a choice that binds others.
- **Decided 2026-12-30.** The architect and the engineer may ask the
  adviser, which uses Claude Sonnet 5.6. No number of its own limits
  how often. The limits of a run hold. **Built.**
- **Idea, 2026-12-30.** A second adviser uses a model of another
  family than the first. Not ordered.

Several things collected elsewhere are one consultation each: a small
model that asks a large one, a model that judges a tool call, a review
by several reviewers, and a product owner who weighs a new use case.
The harness has an advisor part for one advising model. Asking several
models is a small part of its own.

## 7. Intervening in a running agent

- **Decided.** A person can send a message to a running agent, pause
  it and take it over.
- **Idea.** Each running agent has an inbox that it reads between two
  steps. A message enters its context before the next model request.
- **Idea.** A message to an agent can ask for a notice. The sender
  then gets one notice when the receiver is next idle. It does not
  have to ask again.
- **Idea.** An agent hands a longer request to a background task
  and works on. The result reaches it when the task ends. In the
  second slice a wait ends the turn instead.
- **Decided 2026-12-29.** A notice to the sender when the receiver of
  a message is idle, and background tasks for longer requests of an
  agent, are built after the tools that change something.
- **Idea.** A paused agent stops at the next step. Its state is saved,
  and it goes on at a command. A whole subtree can be paused.
- **Idea.** Taking over means that a person continues the run, in the
  interface or in the working folder of the agent, and hands it back.

## 8. The memory of the agents

- **Decided.** The agents of one tree share a memory. This memory must
  be secure.
- **Decided.** At the end of a run an agent hands its important points
  to the instance above. That instance takes them in or drops them.
  This repeats up to the level of the project.
- **Decided 2026-12-29.** Skills follow the format of Agent Skills.

The memory and the skills are **built** with the seventh slice. Section 1
of [SEVENTH_SLICE.md](SEVENTH_SLICE.md) holds what was settled for it. This
is what became of the ideas that stood here:

- **Built.** The memory has three levels: a project, a thread and each
  agent of a run. An agent writes into its own alone and reads the
  levels above it, as far as its type allows. Agents side by side do not
  read each other.
- **Built.** A point is a record with a kind, a text, a reason and its
  evidence. The level above takes it in or leaves it. What it leaves
  stays in the archive.
- **Built.** The server keeps the memory in PostgreSQL. A worker reaches
  it through the server. The history of a run stands beside it and is not
  part of it.
- **Built.** The coordinator decides on most of what enters the memory of
  a project. It asks a person when a point speaks against what is there,
  or when an agent decided something that binds all later work.
- **Built.** The web interface shows every entry with its origin. A
  person can change one, block one and undo a decision.
- **Built in part.** A point from below is marked as information. The
  server refuses a text that has the form of a secret. It does not look
  for a hidden instruction.
- **Idea.** A level above the projects, which every project reads.
- **Idea.** A search by meaning, with an embedding for each entry. The
  search is by words so far.
- **Idea.** Decisions and interfaces as records with fields of their own.
  A point has a kind, and its text is free.

The directory of the memory:

- **Decided 2026-12-30.** An agent gets a short directory of the
  memory with its task, made of a line for each entry. When the lines
  do not fit, a model writes a directory by subject.
  [MEMORY_DIRECTORY.md](MEMORY_DIRECTORY.md) is its design. It is
  **built**: the line of an entry, the directory made of the lines
  and the directory by subject, which an agent of a type of its own
  writes. The pages hold the line and the size of the directory,
  and the page of the memory shows the directory as an agent gets
  it. The directory by subject was tried with a real model on
  2026-12-31. The design holds the numbers.

A run that tidies the memory:

- **Idea, 2026-12-30.** A model goes through the memory of a project from
  time to time. It joins entries that say the same, sums up several into
  one, words long ones shorter and finds what is out of date. Today
  nobody looks at the memory as a whole. The coordinator decides on each
  point by itself, when a thread offers it.
- What is there for it already: an entry can take the place of another
  one, keeps the way to its original, and a person can undo a decision.
  Each entry has the time when it was marked and the time of every
  change. Nothing says when an agent last read an entry. That would show
  what nobody needs any more.
- Open: who starts such a run and when. Whether it changes entries itself
  or only offers the changes. What it does with an entry that a person
  wrote. How one entry can take the place of several. How a loss is
  noticed, since a shorter text says less. Whether the archive is a part
  of it. Fixed code clears that today, when a person asks for it.
- **Proposed 2026-12-30** in [FOURTEENTH_SLICE.md](FOURTEENTH_SLICE.md):
  a keeper reads the entries against each other and against the
  repository. It offers changes and changes nothing itself. It begins
  only when a person asks for it.

The harness has a memory part with a store on PostgreSQL. It knows two
levels, a namespace and the name of the agent. Its documentation says
that this separation is no authorization system, that the search is
plain text and that its scanner works by patterns and misses reworded
attacks.

Version 1.1.0 of the harness was tried on 2026-12-30, without a model
of a provider. Its memory keeps files of text for each agent. It knows
no reason, no origin and no level above, and it keeps no earlier
wording. Its store for PostgreSQL needs a connection in the process of
the agent, and a worker has none. Its part for skills reads folders
from the place where a run works and copies no file. The design in
[SEVENTH_SLICE.md](SEVENTH_SLICE.md) needs more than that, so the
slice builds both parts without the harness.

## 9. Security

- **Decided.** A model checks whether an agent may make a request or
  use a tool, and whether that is safe.
- **Decided.** A worker can also run without a container.
- **Idea.** The checks are layered: fixed rules first, then a small
  judging model for shell and write access, then an approval by a
  person for what stays unclear, and a sandbox around the worker.
- **Idea.** A model that reads foreign text, such as a web page or a
  file from outside, has no tools. It returns a value in a fixed form,
  and code acts on it.
- **Idea.** A worker without a container is held by three layers: its
  working folder as the border for file tools, rules and modes for
  approvals, and the sandbox of the operating system for shell
  commands. Two coding agents work this way, read in their
  documentation on 2026-12-29. Both name macOS, Linux and WSL2 for
  the sandbox. One has none for Windows itself and names WSL2
  instead. The other names a sandbox for Windows as well. One says
  its sandbox is no security boundary: its commands can read most
  files, credentials among them, and for a border it names a
  container or a virtual machine.
- **Idea.** The rule that an agent changes only the repositories and
  folders released for its task is a demand on the infrastructure, not
  on the agent: what is mounted, and which branch its token may push
  to.
- **Decided 2026-12-29.** A shell command of an agent runs in a
  container.
- **Decided 2026-12-29.** Agents work on a copy of a repository, not
  on the working state of a person. Not every agent gets a copy or a
  branch of its own. Agents can share one, and some have none.
- **Decided 2026-12-29.** A shell command has no access to the
  network, unless the type of its agent allows it.
- **Decided 2026-12-29.** Before a command runs, it passes fixed
  rules, then a judge, then a person when the judge is unsure. The
  judge is a model or an agent that the configuration names. The
  configuration switches the stage of the person on and off.
- **Not a decision. Corrected 2026-12-29.** The slices built until
  then gave agents no token for Git and pushed nothing. This stood
  here as a decision and is none. Since 2026-12-29 an engineer
  fetches and pushes with the credential of the project.
- **Idea.** A worker on a machine without a container runtime runs
  commands through the sandbox of the operating system. This is a
  passing idea and part of no plan.
- **Idea.** The sandbox gets one image for each kind
  of project, with the tools of that kind and its packages already
  inside. Which kinds there are and who builds the images is still
  to be explored.
- **Decided 2026-12-29.** For now the image of the sandbox does not
  get the tools of many languages.
- **Decided 2026-12-29.** The image of the sandbox gets libraries
  that make documents, tables and charts.
- **Idea.** The image of the sandbox gets `zip` and `unzip`. Agents
  try them first and find that they are missing. Python opens an
  archive as well, so this saves a request and no more.
- **Idea.** A verdict of the judge is kept within a turn. An agent
  that runs the same long script ten times has it read ten times.
  A kept verdict holds for the same command alone, and as long as
  the files that the judge read are the same.
- **Idea, 2026-12-31.** The container for the commands of an agent
  is a sandbox. It got that name on the same day, and the name is
  decided. Three thoughts go with it. None of them is decided.
  - The image stays small, and the sandbox loads what it needs
    by itself: a browser, the tools of a language, a library of
    the system.
  - A sandbox does not go with its agent. A later run that needs
    the same system finds it set up.
  - A sandbox holds a working folder for each of several agents.
    A project has none, one or several sandboxes.
  - A sandbox has a network at all times. That would change the
    decision of 2026-12-29 by which a command has no network
    unless the type of its agent allows one.
  - Each agent of a sandbox is a user of its own there. Its
    working folder belongs to that user alone, so an agent reads
    the files of the system and its own folder and no folder of
    another agent. This holds only while no agent is root. So
    who loads a package of the system cannot be the agent
    itself. Not tried: what the agents still share then, such as
    the list of processes, the local ports and the limits of the
    container.
  - One role keeps a sandbox, in the way of the admin agent
    noted above. It adds a package of the system when an agent
    asks for it, starts a further sandbox when one is needed and
    writes down what a sandbox was set up with, so that it can
    be built anew.
  - A sandbox is like a folder for work in between. It can be
    cleared after some days. No single agent decides that.

  The last two fit each other: a sandbox that can be built anew
  from what was written down can be cleared without loss, and it
  can come up on another machine. The step that adds a package
  is one of the two ways that the decision of 2026-12-29 on the
  network of the engineer names.

  What stands against it today: a container has no network
  unless the type of its agent allows one, it does not run as
  root, and its file system is read-only apart from the
  workplace. It sees one folder from outside. **Open:** how a
  sandbox loads without a lasting network, such as a time for
  setting up with a network and a time for work without. How
  the agents of one sandbox are kept apart, since each could
  read the folder of the other and the credential for a remote
  that lies there. What a command left behind lasts longer then,
  a program in the background or a hook of Git. Who removes a
  sandbox and when. How a run finds its sandbox when workers
  run on several machines.
- **Open, found 2026-12-30.** An agent built a program with a window
  in two runs and could not start it. The image of the sandbox has
  neither the library that Python needs for windows nor a screen
  that exists in memory alone. Its tests for the window were
  skipped each time, so nobody saw the window before a person did.
  Measured in a trial: with `libtk8.6` and Xvfb a window opens in
  the container. They add 224 MB to an image of 658 MB. An agent
  could then also take a picture of the window. Whether it sees
  that picture is the question of the eleventh slice. Not ordered.
  **State 2026-12-31:** programs with a window and pictures of web
  pages are wanted in principle. That is no order to build. How
  an agent gets a picture of a web page is open.
  **Measured in a trial on 2026-12-31,** with the limits that a
  command has today and without a network. Sizes are unpacked
  files, on an image of 508 MB.
  - A window with `libtk8.6` and Xvfb adds 223 MB as packages. A
    build that copies only the files that Xvfb loads adds 30 MB.
    The package list of the image does not know these files
    then. A script starts the screen and the program, and Pillow
    takes the picture. Clicking, typing, Qt, GTK and OpenGL were
    not tried.
  - A browser without a window draws a page. Chromium as a
    package of Debian adds 528 MB, in a small build 330 MB.
    Firefox ESR adds 390 MB. Playwright with its own browser adds
    784 MB, and that browser is not open source. A library that
    makes a PDF of a page adds 29 MB, runs no scripts and suits
    reports alone.
  - Window and Chromium together add 349 MB in the small build.
  - A page of the agent's own program on the local address of
    the container is drawn without any network, with its style
    sheet, its script and a request to its own server.
  - Chromium does not start with its own sandbox under these
    limits. The container is the only wall then.
  - A page from outside needs a network, and the browser opens
    every host that the page names. Four public pages asked two
    to eight hosts. The rule on which pages an agent reads does
    not hold when the agent runs such a browser itself. A way
    that could keep it: the worker starts the browser in a
    container of its own for an address that passed the check,
    behind a proxy that lets that host alone through. Not built.
  - The start of a container took the same time with each image,
    about 0.4 seconds. A larger image costs disk and transfer.
  - Licences, not settled: Debian lists source under the GPL
    among what Chromium bundles, and Firefox pulls in packages
    under the GPL. Nobody read whether the built browser holds
    such parts.
  **Open:** whether the image for all grows or a second image
  comes, and whether pictures of pages from outside are wanted.
- **Built** with the thirteenth slice. The image of the sandbox has a
  library that reads the text out of a PDF. An agent gets that text
  with the tool that reads a file of the project, also without a
  workplace.
- **Idea, 2026-12-29.** An agent gets a place for work beside the
  repository: preparations, notes and files in between. Everything
  an agent leaves in its copy becomes part of its branch. **Built**
  with the sixth slice: an agent with a workplace has the part `temp`
  beside its working copy. The tools for files and the commands
  reach it, and it is removed at the end.
- **Direction given 2026-12-29.** Nearly every part of the system is
  an agent, so such a place belongs to an agent and not to a
  repository. An agent without a repository needs it as well. An
  agent gets a workplace, and a copy of a repository is one part of
  it. This is built with the sixth slice too.
- **Idea, 2026-12-29.** An agent keeps notes for itself over a
  long run. When its context is shortened by itself, what matters
  is written there first, and the agent reads it again afterwards.
  The seventh slice gives such notes to the coordinator alone.
  They lie at the server and not in the workplace. The ninth
  slice, which shortens a context, gives them none. Decided on
  2026-12-30: for now the other agents keep no notes.
- **Idea.** A step loads the packages of a project before the agent
  gives its first command. It runs with a network. The commands
  of the agent run without one after it.
- **Idea.** The steps that load the packages come from the files
  of the project. A fixed command belongs to each file that names
  packages. The configuration adds steps for a project that needs
  more.
- **Idea.** A container that has to load packages may reach
  outside. How far it may reach is open.
- **Seen 2026-12-29** in the development system. An engineer was
  to build a small web application in an empty repository. Its
  first step was to add packages with the tool of the project. The
  container had no network, so the step failed and nothing was
  built. A step that loads what the files of a project name does
  not cover this case. A new project has no such file yet, and
  adding a package is itself a step that reaches outside. Three
  ways stand side by side and none is chosen: the type of the
  engineer allows the network as a whole, a container reaches the
  sources of packages and nothing else, or adding a package is a
  fixed step outside of the commands of the agent.
  - **Decided 2026-12-29, for now.** The type of the engineer
    allows the network. Every command passes the fixed rules.
    Since 2026-12-31 one that they allow runs without the network
    and without the credential. The judge decides on the others
    and may ask a person. A command with a network can send the
    content of the working copy out. Which of the other two ways
    follows is open.
- **Idea.** The worker gives a container a store of packages that
  were loaded before, so that a new container does not load them
  all again. The design of the third slice gives a container one
  folder from outside. Such a store would be a second one.
- **Idea.** The documentation of three coding agents that run in a
  cloud says how packages reach the place where the agent works. It
  was read on 2026-12-29. The sources are in section 17.
  - Two of them start every task from one image that holds the tools
    of many languages. Neither describes an image for each kind of
    project. A project adds what it needs with a script.
  - All three run steps that install the packages before the agent
    starts. One says that an agent which installs them itself by
    trial and error is slow and unreliable.
  - Two keep the files that this script left and start later tasks
    from them. One keeps them for up to 12 hours, the other for about
    two days. Both run the script again when it changes.
  - One gives the script the network and blocks it for the agent
    unless it is switched on. It can then be limited to a list of
    domains and to requests that only read. It has a list of its own
    for the sources of packages. The page that says this is marked as
    the description of an older version.
  - The other gives a new environment a list of package sources and
    some other domains. Its levels are none, a list and everything.
  - Both send all traffic to the outside through a proxy.
  - One names the risks of a network for the agent: instructions
    hidden in text from outside, code or secrets that leave, harmful
    or weak packages, and content under a licence that restricts.
  - None of the pages describes a store of packages that is given to
    a running environment. The kept files after the script serve
    that purpose.
- **Open.** How a worker without a container is secured beyond that.
- **Open.** Who gets which token and for how long. MCP servers, Git and
  the gateway all need one.

The harness has parts for rules with modes, for a judging model before
a tool call and for a model that approves harmless calls. Its
documentation calls each of them a filter, not a security boundary.

## 10. The server

- **Decided.** A central server receives what the agents
  report. It is written in Python and keeps its data in PostgreSQL.
- **Decided.** A worker on another machine gets no direct access to the
  database.
- **Decided.** The web interface is written in TypeScript with React,
  on top of the API of the server. It shows results, messages and the
  history in real time.
- **Decided.** An extension for VS Code is a separate project.
- **Idea.** The server holds the tree of a run. An agent asks the
  server to spawn a child, and the server gives the task to a free
  worker on any machine.
- **Decided.** The server gets three layers. One takes HTTP and WebSocket in and
  out. One decides and knows no HTTP, no SQL and no messaging. One
  reads and writes and decides nothing. Imports point down only. The
  first slice was built without the layers. They came with the
  second slice.
- **Idea.** The server gets a level of projects above the runs. A
  project holds what its runs share, among it the repository and
  the steps that load its packages. **Built** with the fourth slice,
  without the steps that load packages.
- **Idea.** A project holds more than its runs: instructions for
  its agents, a memory, the skills its agents may use and a place
  for files. **Built**, the memory and the skills with the seventh
  slice.
- **Idea.** A project takes in context from outside, such as a
  folder or a link. A repository is one kind of such context.
  **Built** with the sixth slice.
- **Idea, 2026-12-30.** A link of a project can lead to a
  repository that somebody else keeps. The worker fetches it and
  lays a copy beside the work of an agent, to read. The address
  that a person entered is the permission for it. When this was
  noted a link was read as one page of text. **Built:** an agent
  reads the source code behind a link, within limits for its size.
  It is told to copy no code, and nothing checks that. It also
  reads a page below a link when a page of the link names it.
- **Idea, 2026-12-29.** A project is a name with parts that a person
  adds to it one by one: a repository, files and links as context,
  instructions, a memory and skills. Each part is optional. Folders
  of a worker were a part until 2027-01-01.
- **Idea, 2026-12-29.** The repository of a project is one of three
  kinds: none, a local one, or a remote one with an address. A
  repository then is an entry of its own with a name and a place,
  and no longer the name of a folder. All three kinds are built. A
  remote comes on top of a folder at the worker. **Open:** where the
  credential for a remote lies in the end. A decision further down
  says where it lies for the start.
- **Idea, 2026-12-31.** The page with the results of a project gets
  a row of tabs in the form of the one on the page Attachments. The
  first tab holds the saved files as today. A second one shows the
  repository in a small way: the branch
  that threads start from, maybe other branches and tags, a small
  tree of the files, and a file to look at or to download. No
  history and no difference between two states. **What led to it:**
  a coordinator had every file of a change saved as a result as
  well, since the page shows saved files alone and no file of a
  repository. **A cheap first form:** the server keeps the files of
  one commit already, as the pack for the download of a project,
  with the list of its files. The tab could show that list as a
  tree and hand out single files of it, without asking a worker.
  It shows the commit that was packed, and the button that packs
  anew brings it up to date. Another branch or a tag needs a worker
  that packs it. **State:** the first form was ordered on
  2026-12-31, as a small one, and is built. The tab stands there only for a
  project that has a repository. The row of tabs stands in every
  project. The server answers one level of a folder at a time. A
  pack is removed a day after it was made, and the tab has no
  files then until a person packs anew. Other branches and tags
  are not ordered.
- **Idea, 2026-12-31.** The download in the settings of a project
  stands for the whole project. A download of one part stands on
  the page of that part: all results as one archive on the page
  with the results, and the repository as one archive on the tab
  that shows it. **State:** decided on 2026-12-31. Both downloads
  of a part are built, and the whole download holds the memory.
  **Built** since: the histories of the threads and of the
  console, older versions of a file, removed files that can still
  come back, the list of what persons changed and every setting.
  What has the form of a secret is struck in the histories. The
  README of the server says what a trial with large histories took.
  A credential of a project stays out. That was decided on the same
  day.
- **Idea, 2026-12-29.** A Git server stands beside the server and
  holds the repositories of the projects. It is a finished product
  and is not built here. A worker fetches from it and stores its
  branches there. The state of a project then lies at the server
  and reaches a worker on another machine. A project can name
  another remote beside this one or in its place. Such a product
  shows the files of a branch, its commits and the difference
  between two branches in a browser. That would answer how the web
  interface shows the files of a repository without building Git
  anew. Read on 2026-12-29 for one candidate, Forgejo: it runs as
  one container, keeps its data in PostgreSQL, MySQL or SQLite,
  serves Git over SSH, has an HTTP API under `/api/v1`, and its
  access tokens can be limited to chosen repositories and to
  reading. From its version 9 on it stands under the GPL in
  version 3 or later. Gitea and Gogs are of the same line. Their
  own documentation was not read. **Open:** which product, who
  holds which credential, whether a local repository at a worker
  stays possible without it, and whether the web interface links
  to the Git server or shows its content through its API. Open as
  well is the path. A worker that talks to the Git server itself
  has a second way into the system beside NATS, which touches the
  decision that a worker reaches the system through NATS alone.
  The other path keeps that decision: a worker hands its branches
  to the server through NATS, packed as a bundle, and the server
  alone talks to the Git server, as it alone writes to PostgreSQL.
- **Idea, 2026-12-29.** Bringing branches together is an ordinary
  run with an agent of a type for it, on three levels: the
  branches of the children of one agent, the branch of a thread
  and a newer state of its start, and the branches of several
  threads of a project. Fixed code checks first whether it goes
  without a conflict and then only moves a branch forward. An
  agent works when there is a conflict, runs the tests and leaves
  a branch. The result is confirmed as any other. Built is the
  second level, as said below. The results of several threads come
  together at the start of the project, one after another. The
  branches of the children of one agent were not brought together.
  Since 2026-12-30 the type `package-integrator` does that.
  **What a run showed, 2026-12-30.** A project had a repository
  that the system made, without a remote. A first thread built a
  program and was closed as confirmed. Its work stayed on its
  branch, and the branch that every thread starts at stayed
  empty. A second thread was to change the program, found nothing
  and gave up. Four gaps showed:
  1. Nothing moves the start of a project forward when a result is
     confirmed, also when that goes without a conflict.
  2. The coordinator cannot name a start for a thread, such as the
     branch of another thread.
  3. The coordinator is not told what kind of repository the
     project has. It advised commands for a remote that does not
     exist.
  4. The repository lies in a folder of the worker. A person
     reaches the work there alone, and no page says where.

  **Decided 2026-12-30** for the first and the third gap: fixed
  code moves the start forward when a confirmed result follows
  from it in a straight line. Otherwise the start stays, the page
  says so, and an agent brings the work together with the start,
  solves the conflicts and checks the result. Fixed code merges
  nothing, so the start never holds a state that nobody tried.
  The coordinator is told the kind of repository.
  The agent is an integration agent, a type of its own, also
  decided 2026-12-30. **Decided 2026-12-30:** when it met no
  conflict and the checks pass, the start moves without a second
  confirmation. When it solved a conflict, a second agent checks
  the merged state before the start moves. That agent reads code
  and runs commands, which the coordinator does not. A person who
  confirmed the result is not asked again, also not after a
  solved conflict.

  **Built 2026-12-30.** The README of the server package describes
  it. The integration agent works in a further run of the thread,
  which the server enters after the confirmation. The second agent
  works in one more run. A project says whether a confirmed result
  moves the start. In a repository that the system made it does.
  In one that a person named it does when that person switched it
  on, and only while the branch is checked out nowhere.

  Work that is not brought in is not lost. Every run leaves a
  branch in the repository, and no code removes one. The web
  interface lists the threads whose work the start does not hold,
  and says why.

  For the second gap: a further thread now finds the work of the
  first at the start. The coordinator still cannot name another
  start, and nothing showed yet that it has to. **Open:** what
  holds at a remote, where the start can be protected. Nothing was
  moved or pushed there when this was written. Since 2026-12-31 a
  confirmed result goes there as a request to merge, when the
  project names the product of its Git server.

  **Built** for the fourth gap, on 2026-12-31 and 2027-01-01. A
  person looks at the repository on the page Results, downloads a
  single file of it and has the files of a branch, a tag or a
  commit packed.
- **Idea, 2026-12-31.** An agent works with a Git server through
  its API and not by a push alone. A request to merge at GitHub
  needs that. The same way could change more there: the
  description of a repository, its tags and some of its settings.
  It is to stay general, since there is more than one product.
  **Open:** the way as a whole. Which credential it needs and who
  holds it. How the checks for commands treat such a call. Not
  ordered.
- **Idea, 2026-12-29.** At a remote such as GitLab or GitHub the
  work does not end with a branch. A protected branch takes no
  push, so the work goes up as a branch with a request to merge
  it. Then things happen there that someone has to answer: a
  pipeline fails, a scan of the code raises an alert, a reviewer
  comments, the target moves on and a conflict appears, a ticket
  is tied to the request. One way to take this in: a thread stays
  open until its requests are merged or closed, and what happens
  at a request reaches the thread as a notice that becomes its
  next task. A ticket can open a thread,
  and the result goes back to it as a comment. **Open:** how the
  events come in, by asking the remote or by a call from it. Who
  holds the credential for it. How an agent reads the log of a
  failed pipeline. How often a thread may try before it stops and
  asks a person. Who merges in the end.
- **Direction, 2026-12-29.** A thread is not limited to one branch.
  It can leave several, and with a remote several requests to
  merge. The fourth slice is built with at most one lasting branch
  for a thread. Whether a branch belongs to a task or to an agent
  directly, rather than to a thread, is still to be thought over.
  The branch that each agent of a run leaves is built already. The
  thread would then only know the branches of its tasks. **Open:** at which of them the next task starts,
  and whether the lasting branch of a thread stays as one choice.
  Open as well is what a thread does once its branch was merged or
  removed. Today the system does not learn of a merge. A thread
  goes on at its branch, and since 2027-01-01 at the start once
  that holds all that the branch has. When the branch is gone,
  its next run fails and holds the line. A person then closes the
  thread and opens a new one.
- **Idea, 2026-12-29.** The check for commands has a base that
  each type of agent extends, so that not every agent may do the
  same. A type names one check. Since 2027-01-01 a check can
  extend another one, and the example has `base`, `changing` and
  `reading`. One way is that a check is a part for one subject,
  such as reading with Git, committing or the remote, and a type
  names several parts on top of the base. A rule that refuses then
  still goes before one that allows. An example of what types
  could get: a researcher reads with Git and no more, an architect
  and an engineer work with Git and with the remote. **Open:**
  whether a type also names several parts.
- **Idea, 2026-12-29.** How an agent that only reads gets the
  newest state of a remote. One way is that every agent fetches
  it itself. The other is that the worker fetches before a run
  begins and hands each agent its copy, as it does today with the
  local repository. Then a type that only reads needs no network
  and no credential, and all agents of a run see the same commit.
  Today the copy for reading holds the files without their
  history. An agent that reads with Git would need the history.
- **Idea, 2026-12-29.** Work in a project starts without a person
  who types it. Three ways are collected. A task or an agent
  starts at an interval. It starts on a call, such as a command of
  the console tool or a request to the API. It starts on a webhook
  that another system sends, such as a Git server after a push.
  **Open:** who may set such a start up, what it may cost before a
  person looks, how a webhook proves where it comes from, and what
  happens when a start falls into a run that still works.
  - What such a start begins is open: a task, an agent or a
    thread. A thread keeps what earlier starts did, so a start
    that goes on with the same matter could add a task to its
    thread, and a start of something new could open a thread.
  - **Idea, 2026-12-29.** An agent can ask to be started again by
    itself, after a span such as ten minutes or at a point in
    time. It ends its turn and waits, as it waits for a child or
    for a person today, and the server wakes it. No worker is held
    in between. An agent that waits for a pipeline of a remote is
    a case for it.
- **Open, found 2026-12-29.** A later agent of a run does not get
  the work of an earlier one. Every agent of a run starts at the
  commit at which the run began. Its copy holds the commits of the
  other branches, but not their names. In one run a second engineer
  found the work of the first only by a search for objects without
  a name. Three ways are noted. The copy keeps the names of the
  branches that earlier agents of the run left. Or a later copy
  starts at the newest branch of the run. Or the agent that spawns
  names the agent whose work the child begins from, and the server
  checks the name. All three need the branch in the repository of
  the worker that makes the copy.
  - **Decided 2026-12-29.** The third way is built. The agent that
    spawns names the agent whose work the child begins from.
  - The field belongs to every agent that spawns. When this was
    built only the dispatcher spawned an engineer. Since
    2026-12-30 the architect spawns one too, and the engineer
    spawns builders that begin from its work.
  - **Noted for later, 2026-12-29.** Bringing branches together
    can mean a rebase and not a merge alone. A rebase gives the
    commits new names. A start that is held as a commit can then
    lie on no branch any more.
- **Open, found 2026-12-29.** A worker that lacks the repository of
  a project takes a task of that project and fails it. The task is
  not left for a worker that has the repository. With workers on
  several machines that is the wrong answer. A Git server beside
  the server, from which every worker fetches, would take the
  question away.
- **Idea, 2026-12-29.** A reviewer spawns further agents, one for
  each package of points or each angle, such as bugs, security
  and the structure of the code. It could follow a skill for
  reviews that says how the work is cut and how findings are
  checked. Its findings come back as a file when the list is
  long.
- **Decided 2026-12-30.** Two skills for coding that exist for other
  agent systems are taken in. One refreshes what a project depends on,
  and one reviews a repository. Both are adapted to this system.
  **Found** when they were read. The format is the same, the ways in
  them are not. The check of commands refuses `curl` and `docker`. The
  image of the sandbox holds neither Node nor a command line for a
  platform such as GitHub. No type of agent fitted the review:
  `reviewer` checks an answer, and `change-reviewer` checks one change.
  **Built 2026-12-30** is the refresh. It is the skill
  `refresh-dependencies` in the folder `config`:
  - An engineer works with it. A program of the skill asks the sources
    for the newest versions and for known vulnerabilities.
  - What the repository itself is called or builds is asked for nowhere,
    since such a name can be private. An image that a pipeline or a
    person builds is the exception. No file for Compose says so.
  - What the container cannot refresh or try is listed and not changed.
    Today these are packages of Node and images of containers.
  - What has to stay as it is stands in the files of the project or in
    its memory. The answer of a person on that goes into the memory.
  - A larger step, such as a new major version, stands with a number in
    the answer. A person hands it back to the thread as its next task.
  **Built 2026-12-30** is the review too. It is the skill `review`,
  with two types of agents, a workflow and a check of its own:
  - A `repository-reviewer` leads it. It has a copy of its own, runs
    the checks of the project and spawns a `part-reviewer` for each
    angle. It reads every finding in the code itself, and nobody
    changes anything.
  - Its list is saved as a result of the project. There the coordinator
    and the threads read it.
  - The run waits for nobody. What a person has to decide stands with
    letters in the list and in the answer, and the coordinator puts it
    to the person in one go. A check of its own refuses a command that
    is unsure, where the check of the engineer asks a person.
  **Decided 2026-12-30:** the agent that leads the review uses the
  Claude model above the cheapest one, for a start. Its helpers use
  the cheapest one. For now its commands have a network, since the
  tests of a project need its packages. Those of its helpers have
  none, which is a choice of the build.
  **Tried 2026-12-30** with real models, each skill in a small
  repository that was made for it:
  - The refresh took two rounds. The first one brought up to date what
    needs no decision and named the rest with numbers. The answer of a
    person was the task of the second one.
  - The review found all five faults that had been put in, and none of
    its 13 findings was wrong. The coordinator then put the four open
    decisions to a person in one answer. Two engineers in one thread
    mended the first package, with a commit for each finding and a new
    test for each fault. Review and repair cost 0.88 dollars together.
    The agent that leads the review took 0.53 of that.
  - No command of the two trials needed a person.
- **Idea, 2026-12-30.** A third skill works through the list of a
  review. The coordinator opens a thread for each package of it, and
  the engineer makes a commit for each finding. Without that skill the
  coordinator can hand out the packages as ordinary tasks.
- **Idea, 2026-12-29.** A project has a place for programs and
  the like that agents wrote and that later runs use again.
  **Open:** what happens when someone changes such a file while
  another uses it. One answer is a place where a file is never
  changed and saving makes a new version.
- **Idea, 2026-12-29.** An engineer has workers below it, to do
  parts of a change side by side when that is needed. The example
  flow in section 4 says the same: the engineer cuts work packages
  and workers build them. Workers in one shared copy would change the
  same files at the same time. [TENTH_SLICE.md](TENTH_SLICE.md)
  proposes the types for it.
  **Built 2026-12-30.** With the workflow `change-in-parts` the
  engineer spawns an agent of the type `builder` for each package.
  Each one gets a copy that is made from the copy of the engineer, and
  its work comes back there as a branch. A `package-integrator` brings
  the branches together. A branch that nobody merged stays in the
  repository, and the page of the run lists it. One trial says that it
  is worth its price only when the parts are large. Section 11 of the
  design holds it.
- **Decided 2026-12-29.** A Git server in a container is the
  remote for trials and tests. It gets a folder of its own beside
  those for the database and for NATS. It does not settle which
  product stands beside the server later. A repository at a
  hosting service, made for trials alone, can follow for
  pipelines and protected branches. Not set up.
  - **Built 2026-12-29** with Forgejo, on its line with long-term
    support, in the folder `containers/test-git-server`. Measured
    in a trial: Git over HTTP takes a token that is limited to one
    repository. With it another private repository is closed, and
    another public one can be read and not changed. The token does
    not stop a forced push or the removal of a branch. A request to
    merge can be opened with the same token. The API knows a branch
    about half a second after its push. Protected branches were
    not tried.
  - **Decided 2026-12-29.** A gate between the container of an
    agent and the remote is put back for now. A trial of it is in
    [EIGHTH_SLICE.md](EIGHTH_SLICE.md).
  - **Decided 2026-12-29.** For the start the credential lies in
    the container of the agent that works with the remote, in the
    settings of Git of its working copy. A command there can read
    it. The problem is known. It holds until something better is
    built: the gate, or a step of the worker that fetches and
    pushes in place of the agent.
  - **Decided 2026-12-29.** The tests and the trials may remove the
    repositories that they made on the Git server of the tests, and
    a forced push may be tried there.
- **Idea, 2026-12-29.** A person can merge as well as an agent. So
  the system does not conclude from its own acts that work is
  merged. It looks: whether the target branch holds the commit of
  a task, and at a remote whether the request to merge is marked
  as merged. The second is needed when a merge squashes the
  commits into one. **Open:** when it looks, and what a thread
  does with the answer.
- **Idea, 2026-12-29.** A release is a workflow of its own. What it
  holds: what goes into the release, whether it is ready, the
  version and the list of changes, the tag, the build, the
  publishing and a check afterwards. **Open:** who does which part
  and where. The roles in question are the product owner, the
  architect and the engineer, or the engineer after agreeing with
  both. Open too is which step a person has to confirm, and what
  the pipeline of a remote does of it by itself.
  **Proposed 2026-12-30** in
  [FOURTEENTH_SLICE.md](FOURTEENTH_SLICE.md): the engineer prepares
  the version and the list of changes. A person sets the tag and
  publishes.
- **Decided 2026-12-29.** For now an engineer works with Git on
  the command line, the remote included. Not every agent talks
  to a remote. The pipeline of a remote and the like come later
  and are open. **Built** in a first part: a project names a remote,
  an engineer fetches and pushes there, and the page shows each push.
  A push that forces or that removes a branch is a matter for a
  person. Two things of the eighth slice are missing: a network that
  reaches the remote and nothing else, and a rule which branches a
  push may change.
- **Open.** Which tools an agent gets for the pipeline, the tickets
  and the requests to merge of a remote. Three ways are noted: the
  command line of the remote in the image of the sandbox, tools of
  this project that the worker runs outside the container, or an
  MCP server of the remote. MCP servers are decided for agents and
  not built. With the first way the credential lies in the
  container. With the other two it stays at the worker.
- **Direction, 2026-12-29.** The server holds the credentials for
  Git and hands them out when an agent needs one. This is built. A
  worker asks the server and keeps the credential in memory. The
  design of the eighth slice hands it into no container. A decision
  puts that part off.
- **Idea, 2026-12-29.** A project says how its agents work with the
  repository: a branch for each run, a lasting branch for each
  thread, or commits straight onto the branch that threads start
  at. The first two are built.
- **Idea, 2026-12-29.** A project without a repository gets a local
  one that the system makes. The state of its work is then under
  version control from the start, and what one agent or one run
  leaves reaches the next as a commit. This overlaps with the files
  of a project in the sixth slice.
- **Decided 2026-12-29.** Text and small files of a project belong
  in a repository. Large files that are no text belong in the files
  of the project.
- **Idea.** A project has a console of a coordinator. Everything in
  the project is started there. The coordinator opens threads and
  gives them their tasks.
- **Decided 2026-12-30.** The coordinator changes certain settings of
  its project when a person asks for it. For a start these are the
  links. [SIXTH_SLICE.md](SIXTH_SLICE.md), section 8, says how.
  **Open:** which other settings follow.
- **Decided 2026-12-30.** The coordinator also saves and changes the
  files of its project. [SIXTH_SLICE.md](SIXTH_SLICE.md), section 7,
  says how.
- **Decided 2026-12-30.** A project tells apart what goes in and what
  comes out: attachments of a person, which are files and links,
  and results, which are files that agents saved. An agent
  sees a picture when its model can, and gets the text of a PDF, a
  Word document and an Excel table.
  **Built.** [THIRTEENTH_SLICE.md](THIRTEENTH_SLICE.md) says how.
- **Idea, 2026-12-30.** A project names MCP servers for its agents. They
  get a place in the web interface beside its memory, its attachments,
  its instructions and its skills. That agents can use MCP servers is
  decided. How a project or a type names one is open. Not ordered.
- **Decided 2026-12-30.** The coordinator also adds, changes and
  removes the files among the attachments of a project
  when a person asks for it, as it does with the links. **Built.**
- **Decided 2026-12-30.** A removed file of a project can be brought
  back for 30 days. **Built.**
- **Decided 2026-12-30.** The coordinator changes the instructions of
  a project when a person asks for it. **Built.** The answer of its
  tool holds the text as it was before.
- **Idea, 2026-12-30.** The page of the instructions lists their
  earlier versions. Not ordered.
- **Decided 2026-12-30.** A person can download a project as an
  archive. **Built** for its files, its repository, its memory, its
  histories and its settings. A person asks for the repository as a
  pack. A worker packs the files of the commit that new threads
  start from, without the history, and the archive holds the pack
  for a day. For a project with a remote it is the state that was
  fetched last. It was tried by hand against a
  real server with a real worker on 2026-12-31, with repositories
  made by hand and without a model. A second trial on that day used
  the work of a real agent: an engineer wrote two files, the result
  was brought in, and the archive held exactly these two files.
- **Decided 2026-12-30.** An agent sees the pages of a PDF as
  pictures, so that a scan can be read. **Built.** It asks for one
  page with each call. An agent sees a photo in the format HEIC.
  **Built.**
- **Decided 2026-12-30.** An agent may fetch public source code from
  an address that a project names as a link. It looks something up
  there and copies no code. **Built.** The worker fetches the newest
  state without its history, in a container of its own and without
  a credential.
- **Idea, 2026-12-30.** A search over a repository that an agent
  fetched in that way. Not ordered.
- **Decided 2026-12-30.** The console shows a file that a thread saved
  as a card, with a preview and a download. **Built.**
  [THIRTEENTH_SLICE.md](THIRTEENTH_SLICE.md) has it in sections 1 and
  9. **Open** is how the page shows the look of a Word document, an
  Excel table and of slides. That takes a program that draws their
  pages. The page could show their text before. A worker can read it.
- **Decided 2026-12-30.** An agent changes a Word document that exists
  in place. The skill for Word documents gets a program for that. It
  replaces text, adds and removes paragraphs and chapters, and changes
  values in tables. The format stays, and so does what a person changed
  by hand. It is built directly after the thirteenth slice.
  **Built** on that day. The program lists the paragraphs and tables of
  a document with a number. It takes all changes in one file, makes all
  of them or none, and compares the new document with the old one. Word
  opened documents that were changed three times without a repair.
  **Put off,** and kept as ideas:
  - What a document was made from is kept, the text and the program. A
    large rebuild is easier there. It would belong to the version of
    the file and not to its name, since a version that a person saved
    has none.
  - A program in the image draws the pages of a document. An agent then
    looks at them as pictures and mends what it sees, and the web
    interface can show them too.
  **Idea, 2026-12-30.** A document can record who changes what. The
  program does not mark its changes there and says so. When it marks
  them, a person can accept or refuse each one in Word. Not ordered.
  **Measured** in the image of the sandbox with a text of 442 lines: the
  program made the document in 0.3 seconds, and a change in place took
  0.2 seconds. What costs time and money are the requests to the model.
- **Idea, 2026-12-30.** A skill for Excel tables, as there is one for
  Word documents. It comes later and is not ordered. The image has the
  library for it, so an agent makes and changes a table today with a
  program of its own. What such a skill does is open.
  **Proposed:** each format has a skill of its own, since an agent loads
  the text of a skill as a whole. Slides would come after that. The
  image has no library for them yet.
- **Idea, 2026-12-29.** The coordinator of a project gets an
  address in the A2A protocol and is listed at the gateway.
  Another system then hands work to a project as a person does in
  the console. The address would belong to the server, one for
  each project, since an agent has none of its own. A text that
  arrives there is a text into the console. Workers and their
  agents get no such address. **Open:** who may call it. A call
  starts work that changes files and costs money. Since 2026-12-31
  the server requires a sign-in, and a program uses a token. The
  A2A protocol was not read for this.
- **Idea.** Several tasks of a project that belong together form
  one piece of work that is coordinated as a whole. It serves two
  uses. In the first a person gives a project one task after
  another, and each task knows what the one before it left. In the
  second a larger goal is split into tasks that partly run side by
  side, and their results are brought together at the end. What it
  is called and what it holds is open.
- **Idea.** Its API is a contract: a generated description is checked
  in and held to the code by a test. The web interface and a later
  editor extension use the same API.
- **Idea.** A command line tool for people, beside the web interface
  and the editor extension. It uses the same API of the server.
- **Idea.** The HTTP API of the server has several kinds of callers:
  the web interface, a command line tool, a later editor extension
  and possibly others. It tells roles apart, and each role has rights
  of its own. A caller proves who it is, for example with a bearer
  token or through OAuth. The first slice has neither roles nor a
  login.
- **Decided 2026-12-29.** Chats take the place of runs without a
  project. Writing rules for all projects are a default, and a
  project comes before them. **Proposed.**
  [ELEVENTH_SLICE.md](ELEVENTH_SLICE.md) says how a chat works, how it
  becomes a thread of a project, how a file is attached to a text and
  what the settings for all projects hold. **Built** on 2026-12-31.
  No run stands without a chat or a project since then.
- **Decided 2026-12-30.** Every agent gets a short text on the system
  itself, so that it can use the system better. It is a static text in
  a file of the folder `config`. The web interface does not show it.
- **Direction given 2026-12-30.** Each user has a text of their
  own for their agents and can change it. **Built** since: the
  agents of the runs that this user started get it.
- **Direction given 2026-12-29.** The server gets users and a
  sign-in, later and in the usual way: an administration of users,
  a sign-in with a second factor by a code that changes with the
  time (TOTP) and with passkeys, and OAuth. An entry from outside,
  such as an A2A address, waits for it. No order of building is set.
  **Proposed 2026-12-30.** [TWELFTH_SLICE.md](TWELFTH_SLICE.md) says
  how a person signs in, how a program proves who it is and what the
  server stores of who did what. It leaves OAuth out and says where
  it fits in. **Built** on 2026-12-31. The sign-in is required since
  that day, and no setting takes it away.
- **Direction given 2026-12-30.** No large set of roles and rights is
  expected. What is needed of them is looked at later. **Built** on
  2027-01-01: every user has one role, administrator or user. The
  administrators manage the users. Further roles can be added.
- **Idea, 2026-12-29.** The server serves an interactive page of
  its API, such as Swagger UI. Today it serves the description of
  the API alone, under `/api/openapi.json`. The two pages that the
  framework brings are switched off, because they load scripts
  from another server. The page would get its scripts and styles
  from the server itself. Not ordered.
- **Idea.** Until an editor extension exists, the states of the code
  are viewed through the branches of the workers in Git.
- **Decided 2027-01-01.** Every project keeps its files at the
  server. **Built.**
- **Idea.** Results that are not code are uploaded to the server:
  documents, reports, logs. Their description is stored in PostgreSQL,
  the files in the file system of the server, behind an interface. The
  object store of NATS is another place for them **(to verify)**.

What the interface could show:

- the tree of a run as it grows, with state, model and costs per node
- one agent in detail: the text of the model as it arrives, its tool
  calls with their results, the changes to files
- an inbox for questions, waiting approvals and refused actions
- the history of finished runs, step by step
- the memory with its levels, origins and decisions
- the results: ratings of the review, the integrated state, the costs

The web interface that Pydantic AI ships is a chat with one agent, meant
for local development. Its streams to a user interface carry one run
each. An overview of many runs is the work of this project.

## 11. Messaging and task handling

- **Decided.** NATS is part of the plan.
- **Decided.** A worker reaches the system through NATS alone. Its
  events go up on a subject, and JetStream keeps them until the server
  has read them. Commands go down to it through NATS. A request that
  needs an answer is a request and reply over NATS, and the server
  answers it.
- **Decided.** The server alone writes to PostgreSQL. The browser
  talks to the server alone.
- **Idea.** The server issues the rights of a worker in NATS for each
  connection. NATS offers this as auth callout. Rights on JetStream
  are hard to keep narrow, so a worker only publishes its events and
  does not manage JetStream.
- **Idea.** NATS checks the subject of a message and not its content.
  Whatever costs money or widens the scope is a request to the server
  or a call at the gateway, and is checked there.
- **Idea.** Events go up, commands go down, and both are addressed by
  the path in the tree of agents.
- **Idea.** The transport sits behind an interface of this project.
- **Idea.** The text of a model as it arrives is not stored piece by
  piece. The finished step is stored, and the live stream runs beside
  it.
- **Decided 2026-12-29.** For now tasks are handed to workers and
  taken up again on JetStream, with a store for steps of this
  project. This part is enclosed, so that another solution can
  take its place.
- **Decided 2026-12-29.** The work on this part moves the worker's
  side of the connection into the worker package (section 15).
- **Idea.** A run is taken up again at the border of a step, not
  in the middle of one.
- **Open.** The details: how a task is handed out, how a dead
  worker is noticed and how a run is taken up again.

Two ready solutions that need no access to the database from a worker:

| | NATS JetStream with a store for steps | Temporal |
|---|---|---|
| Hand out, confirm and redeliver tasks | in JetStream **(to verify)** | ready |
| Take up a run after a crash | the harness saves steps, the store is connected to the server | ready, it replays the run |
| Wait for a person without holding a worker | to be built | ready |
| A tree over several workers | to be built | child workflows |
| Operation | light, NATS is in the plan | a system of its own with its own database |
| The route of a worker | NATS alone, as decided | a second connection, to Temporal **(to verify)** |
| Limits | more to build | 2 MB per payload, strict rules for workflow code, fixed names of agents |

The harness has a ready part for Temporal. The two overlap with each
other and with the open question on tasks, so they are explored
together.

Pydantic AI 2.85.0 holds parts for saving a run with four systems:
Temporal, DBOS, Prefect and Hatchet. Only their folders in the
installed package were seen. How they work was not read. The NATS
library in use knows a stream that works as a queue, a time limit
for a confirmation and a limit for deliveries. These are the parts
that hand out and redeliver a task.

Other brokers were looked at. RabbitMQ is the mature choice for task
queues and heavier to run. MQTT is a protocol for devices and lacks
task distribution. Kafka is built for very large streams and does not
fit addressing by tree or a question with its answer. NATS fits best
through its subjects in a hierarchy, its request and reply and its
rights per subject **(to verify)**. It became a graduated project of
the CNCF in November 2026 and is licensed under Apache 2.0.

- **Idea, 2026-12-29.** The server knows which workers are there
  and shows it. **Built:** each worker sends a sign, and the
  server names what no worker can do.
- **Idea, 2026-12-29.** The server can ask for workers when tasks
  wait and none is free. Today a person starts each worker by
  hand. **Open:** who starts the process. A server cannot start one
  on another machine by itself. A part on each machine that keeps
  workers running, or the system that runs the containers, could do
  it on a word of the server.
- **Idea, 2026-12-30.** Another coding agent works here as a worker, such
  as an instance of Claude Code, of Codex or of another agent with a
  command line. It takes a task and hands its result back, as the agents
  of this project do. This is noted alone and not planned. **Open:** how
  such a program takes a task and reports its steps, how its commands
  pass the check, what it sees of the memory, how its use counts towards
  the costs, and what the terms of its provider allow.
- **Idea, 2026-12-31.** One worker works on several agents at the
  same time. Today a worker does one turn at a time, so agents that
  work side by side need a worker each. Most of a turn is waiting
  for a model or for a command, so one process could hold several.
  This is noted alone and not planned. **Open:** at which level it
  is counted, the turn, the agent or the task, how many a worker
  takes and who sets that, how the memory and the sandboxes of one
  machine limit it, and what a lost worker takes down with it.

## 12. Models and the gateway

- **Decided.** The first model gateway is LiteLLM. The gateway stays
  replaceable, and the system must also work without one.
- **Decided.** The gateway follows the long-term support line of
  LiteLLM, not its newest release.
- **Decided 2026-12-29.** The model gateway refuses requests once a
  spending limit is reached. The limit is about 30 euros. It is
  there so that a test caught in an endless loop does not spend
  the balance of the account.
- **Decided 2026-12-29.** Runs against a real provider use the
  cheapest Claude model. The coordinator of a project is the
  exception. It uses one of the strongest models, for tests Claude
  Opus 5.6 at first, and a project can set its model. A second
  exception came on 2026-12-30 and stands in section 9.
- **Decided 2026-12-30.** The gateway names each model
  `<provider>/<model>`. The names of the four Claude models leave the
  version out for now, such as `anthropic/haiku`, and lead to the
  newest one. The provider of the models at Hetzner is `hetzner`, and
  their names keep the number. When a newer Claude model comes out,
  two places follow by hand: the gateway with its prices, and the
  entries of the workers, which hold the real name as well.
- **Decided.** Embedding models are used where they help.
- **Idea.** Agents and the registry name models by logical names only.
  A mapping in the configuration says which model stands behind a name
  and how it is reached: through the gateway, directly at a provider,
  or at a local endpoint. One module turns a name into a model.
- **Idea, 2026-12-30.** The model in the file of a type is a proposal
  alone. The agent that spawns another one chooses its model, by the
  task that it hands on. The same goes for the effort. A type can name
  `low`, `medium`, `high`, `xhigh` or `max` today, and that would be a
  proposal too. To be thought through:
  - What limits the choice, so that no agent takes the most expensive
    model without need. A type can list what it allows, and a project
    can set a limit.
  - Not every worker knows every model, and not every model takes every
    level.
- **Idea.** Another gateway is a changed line of that mapping. No
  gateway means that every entry points to a provider directly.
- **Idea, direction given 2026-12-29.** A request to a model
  through the gateway says which run, which agent and which
  project it belongs to. All agents of a worker use one key, so
  the gateway saw one sum. **Built:** each request through the
  gateway carries the ids of its run, its agent and its project,
  and no text of a task. The gateway stores them with the cost and
  does not pass them on. With them it can show what a run or a
  project cost, and a limit for a project becomes thinkable.
- **Built.** A request through the gateway names this system and
  its version in its `User-Agent` header. The name comes from one
  place in the code.

The page of LiteLLM on spend was read on 2026-12-29. A request can
carry a field or a header with data of its own that lands in the log
of spend. Neither is marked as part of the paid edition there. Tags
are marked so in an example. The page does not say whether such data
is passed on to the provider.

What a gateway does, and who does it without one:

| Task | Without a gateway |
|---|---|
| one access to many providers | Pydantic AI does it |
| a fallback to another model | Pydantic AI has a part for it **(to verify)** |
| counting costs | the server |
| embeddings | Pydantic AI does it |
| keeping the keys of the providers in one place | every worker needs the keys itself |
| enforcing budgets and allowed models | only the worker process can check them |

- **Idea.** For workers on other machines and workers without a
  container, one central place keeps the keys of the providers: a
  gateway or the server.
- **Decided 2026-12-29.** For now nothing limits which code goes to
  which model provider.
- **Idea.** A set of rules says later which code may go to which
  provider. A project with sensitive code would allow local models
  only. **Open:** how such rules are written.

Where embeddings could help: picking a workflow by similar earlier
tasks, the memory of earlier runs and findings, search in the server,
and search in large repositories. In a small repository a text search
is enough.

- **Built 2026-12-29.** The development gateway also offers models
  of a second provider, four for chat and one for embeddings. They
  speak the protocol of OpenAI. No type of agent names one of them
  yet. Their prices are in euros and count as US dollars at the
  gateway.
- **Tried 2026-12-29**, one run each, in a system of its own beside
  the development system. It shows that it works, not how often.
  - An engineer finished the same small task with a commit on the
    small Claude model and on two of the other models, in 6 or 7
    requests and 15 to 25 seconds. The judge of commands stayed on
    the Claude model.
  - A dispatcher on one of the other models named no workflow, so
    nobody reviewed the change.
  - On the protocol of OpenAI the parts of an answer arrive through
    the gateway. The phases change, and thinking is seen and
    counted. The number for the context matches the input of the
    last request.
  - A console with the largest of the other models as coordinator
    wrote valid summaries, in up to three of the four tries, and
    folded its conversation. The next run worked from the folded
    summary.
  - That model thought for minutes over small things: 229 seconds
    before the first call of one run, and 41,462 output tokens in
    377 seconds for one request. Nothing limited that. What was
    decided on it stands at the end of the next entry.
  - The gateway uses the price for cached tokens when the provider
    reports them. One of the models reported none.
- **Found in a look on 2026-12-29**, in the pages of the provider,
  the code of the gateway and of the framework, and small requests.
  Nothing was changed.
  - The long thinking has a likely cause. No request names a level
    of effort, and the largest model then takes its highest one.
  - The service takes a level of effort on the protocol of OpenAI,
    and the gateway passes it on. The levels differ from model to
    model. One model turns a level that it lacks into its highest
    without a word, another refuses it.
  - With a low level the thinking of the largest model fell from
    about 900 to 1,700 tokens to about 30 for a small repair of
    code. For a harder question it stayed high in one try. A low
    level is no guarantee.
  - The service takes a largest output for an answer. Thinking
    counts into it. An answer that reaches it inside a call of a
    tool makes the agent fail. So it is a net and no steering.
  - **Decided 2026-12-29.** An entry of the table of models can
    name the levels of effort that its model takes and the level
    for a type that names none. An entry can name a largest output
    for one answer. Neither has a value unless an entry names one.
    This is built.
    The largest of the other models gets the level high, and it
    is not used for now.

## 13. Monitoring and costs

- **Decided.** The server shows the domain: runs, agents and costs.
  Grafana shows the technical side, the server included.
- **Idea.** The line between the two is one question: does a value need
  the word run or agent to be understood?
- **Idea.** The server and the agents emit OpenTelemetry as well,
  switched off until a target is set. It does not replace the events of
  the server, since it reports a step only when it has ended.
- **Idea.** Both sides carry the same identifier of a run, so a slow
  step in the interface leads to its technical view.
- **Idea.** Costs are kept on two levels. The gateway counts per key
  and model and enforces budgets. The server keeps costs per run, tree
  and role, from what Pydantic AI reports per run.
- **Idea.** A time series database is not needed at the start.

## 14. Deployment

- **Decided.** Containers run with Docker Compose first. Kubernetes
  comes later.
- **Decided.** The containers are described by Compose files, in
  folders laid out by purpose: one per server the tests need, one for
  development, and later one for the images and one for operation.
- **Built.** The repository lies on GitHub since 2026-12-31. Each push
  to `main` and each pull request is checked there since 2027-01-01.
  A release to PyPI is not set up.
- **Idea.** A worker is one image that needs the address of its
  upstream and its token. It opens outgoing connections only, so a
  machine of workers opens no port.
- **Idea.** Creating a sandbox sits behind an interface, with Docker as
  the first implementation.
- **Idea.** Kubernetes would add what Compose lacks: scaling workers by
  load, a sandbox per task as a pod, network rules per sandbox and
  central secrets.
- **Idea.** Podman is left out for now. Its strength is running without
  a root daemon, which matters where a worker starts containers itself.
- **Idea, 2027-01-01.** Three practices for the images that Officina
  builds and for the containers that it starts. None is decided, and
  none was tried. They were checked on 2027-01-02 against the pages
  that [section 17](#17-sources) lists.
  - An image is built in stages, and the last stage starts from a small
    base. The stages leave the tools of the build behind. The base
    decides whether the image has a shell and a package manager. A base
    without them is called distroless. Hardened is a wider word. It also
    covers updates and a user other than root, and some hardened images
    have a shell. A base without a shell could fit the image of the
    server. The worker starts Git itself, so its image needs that
    program. The sandbox exists to give an agent a shell, so such a base
    does not fit it. The price is that nobody can open a shell in a
    running container. A check of its health has to do without one as
    well.
  - A published image comes with a list of what it contains and with a
    signature. Both lie beside the image in the registry. The signature
    shows who signed the image and whether it was changed since. It does
    not show that the image is safe, and it helps only where somebody
    checks it. No setting of Docker or Compose was found that refuses an
    image without one. The documentation of Kubernetes names an addition
    that can.
  - Containers share the kernel of their machine, so one flaw in it can
    be enough to leave a container. Code that nobody trusts, such as a
    command of an agent, could run behind a further layer. gVisor is a
    kernel of its own that runs as an ordinary program, and Docker can
    start a container with it. It slows down work with files, and it
    needs a setting of its own to find names in a network that somebody
    made with Docker. Firecracker starts a small virtual machine. The
    machine below has to offer virtualization for that, and the two
    share no folder. A third way is a machine of its own for a worker
    and its sandboxes. None of them protects what a sandbox is given,
    such as a network or the credential for a remote. This concerns the
    sandbox of [section 9](#9-security).
- **Idea.** The packages are laid out so that they can be published,
  and publishing itself waits.
- **Proposed 2026-12-30** for the time on GitHub. The packages `common`,
  `server`, `client` and `worker` go to PyPI. The server and the worker
  are images as well. The image of the server holds the pages of the web
  interface, and the package `frontend` is not published by itself.

## 15. Repository and quality rules

- **Decided.** The repository holds several packages, with folders of
  their own for containers and documentation, and with quality rules
  and a set-up for all of them.
- **Decided.** The repository starts with five packages: what all
  share, the server, a Python client of the server, the worker that
  runs the agents, and the web interface. This cut is provisional.
- **Decided 2026-12-30.** The names follow one pattern.
  [DECISIONS.md](DECISIONS.md) holds it.
- **Decided 2026-12-29.** The client package is the Python client of
  the HTTP API of the server. It holds nothing else. The worker's
  side of the connection over NATS is part of the worker package.
- **Decided 2026-12-29.** The modules of a package are grouped into
  folders by subject. A package gets a folder named `shared` for
  what at least two of its folders use: settings, errors, forms of
  data and helper functions. What one folder uses stays in that
  folder. A package of one module stays as it is. The package that
  all share gets no such folder.
- **Idea.** The agents do not depend on the server package. They reach
  the server through one folder of their own package alone, so they
  run on another machine without a change.
- **Idea.** Each third-party library is imported in one module, or in
  one package for a framework. Pydantic AI is a framework of the agents
  package.
- **Idea.** A rule on the layout has a test, or it is not a rule yet:
  the layers, the direction of imports, the homes of the libraries, the
  size of modules.
- **Decided.** The tools are ruff, mypy and pytest. They hold these
  limits. A line has at most 88 characters. A function has a
  complexity of at most 10, at most 12 branches and at most 50
  statements. The tests cover at least 60 % of the code. A module has
  at most 500 lines.
- **Idea.** A limit for the size of a class.
- **Idea.** No test leaves the machine. Models are replaced by
  stand-ins. Checks against a real gateway are scripts run by hand.
- **Idea.** Folders at the root: one per package under packages, docs,
  config, data and containers. Under containers, one folder per image
  and one per place it runs. A test database in a container serves the
  suite, since the queue, the notifications and the vector search of
  PostgreSQL cannot be imitated.
- **Idea.** Containers run as a user that is not root, with a read-only
  file system, without capabilities, with ports on the loopback address
  and with memory limits.
- **Open.** The final cut of the packages and their names.
- **Decided 2026-12-29.** No order of building is set after the first
  slice. The parts can be built in parallel.

## 16. Functions known from other coding agents

Accepted as a direction, not decided in detail.

- **Verification.** Tests, lint and build are a duty before a worker
  reports it is done.
- **Budgets and stopping.** A limit for costs and time per run and per
  tree, detection of loops, and a stop that reaches the whole tree.
- **Idea, 2026-12-29.** The page shows what a model does while a
  request runs: that it thinks, writes or calls a tool, and for
  how long. Seen in the development system: two requests of an
  engineer took 2 minutes 37 seconds and 4 minutes 40 seconds.
  They counted 38,885 and 70,324 output tokens for a few hundred
  characters of text and a small command. The page said that it
  waits, and the wait looked like a fault. The installed version
  of the framework reports parts of an answer while it arrives,
  thinking among them. The agents do not use that yet. What
  another provider reports is not looked at. Open too is a limit
  of output or of time for one request. None is set.
  - The page also shows for each agent the size of the context
    window of its model and how much of it is used.
  - **Built 2026-12-29.** A worker reads an answer while it
    arrives and sends a sign: the phase, the seconds since the
    request and an estimate of the tokens so far. A sign holds no
    text of the answer or of the thinking. It is not stored. The
    pages show it, and for each agent the tokens of its last
    request against the window of its model. The judge of
    commands and the model of the search send no signs. In one
    real run with the small model the signs came every three
    seconds and the phases changed. One request thought for 175
    seconds and 39,680 tokens. Nothing limited that.
  - **Decided 2026-12-29.** A type of agent can get a setting for
    the thinking of its model. A type without the setting is
    asked as before. This is built as the field `effort` in the file
    of a type. No type in the folder `config` names it so far.
  - **Decided 2026-12-29.** The page shows the answers in a
    console as formatted text and not as the plain characters of
    Markdown.
  - **Found in a look on 2026-12-29**, with the stored steps of
    that run, the code of the framework and small requests to the
    small model. Nothing was changed.
    - The tokens were thinking that nobody sees. Of 367,651 output
      tokens of the run 304,247 were thinking. Nothing in this
      system switches it on. The small model thinks when a request
      says nothing about it.
    - No agent sets a limit of output or of time for a request.
      The gateway adds the largest output that the model allows.
    - On the way the agents use to the gateway, nothing arrives
      while a Claude model thinks. With the protocol of Anthropic
      through the same gateway a sign arrives within a second.
    - The framework does not know the context window of a model
      under a name of ours, and the gateway names a wrong one for
      two of the three models. So the size is a value in the
      table of models of a worker.
    - No request asks for a cache, so an agent pays its whole
      history with every request. The engineer of that run sent
      1.35 million input tokens.
    - The small model costs five times as much once a prompt
      passes 100,000 tokens. Compacting for it has to begin
      before that mark and not at a share of its window.
    - Ways to a limit that were named and not chosen: a largest
      output for a type or a model, thinking switched off for a
      type, less effort, a limit of time in the worker.
  - **Measured on 2026-12-29** with small requests through the
    gateway, on the protocol the agents use today and on that of
    Anthropic. Nothing was changed.
    - The strong model was silent for 15.7 seconds on today's way.
      On the way of Anthropic the first sign came after 1.6
      seconds. The small model gave its first sign after 0.6 to
      1.4 seconds there, and after 3.3 to 10.2 seconds today.
    - A cache works through the gateway on both ways. On the way
      of Anthropic one setting of the framework is enough. On
      today's way the gateway has to set the marks. A second
      request read nearly the whole prompt from the cache.
    - A cache lives five minutes after its last use. The longest
      answer of the engineer took longer.
    - Whether thinking that goes back to the model shortens the
      next thinking is not shown. Three short runs spread too
      much.
    - On the way of Anthropic an entry of a model has to name the
      real model. Then the framework knows its context window and
      what it can do. Compacting by the provider should apply
      there. That was read and not tried.
    - **Decided 2026-12-29.** An agent reaches a Claude model with
      the protocol of Anthropic, through the gateway as before,
      and with the cache of the provider switched on. Also listed
      in DECISIONS.md. Open stay a setting for thinking for each
      type and a largest output for one answer.
    - **Built 2026-12-29.** An entry of a model names the protocol
      and the real name of the model. The cache lasts five minutes
      unless an entry says one hour. An answer stores how many
      tokens were read from the cache, written to it and used for
      thinking. The page does not show them yet. In one real run
      the second request of an agent read from the cache what the
      first had written, with the small model and with the strong
      one. An agent with a working copy and commands was not tried
      on the new way.
  - **Read on 2026-12-30** in the documentation of Anthropic. The
    three Claude models in use tie their thinking to what came
    before it: the instructions, the tools and every earlier
    message. When one of these changes, the two larger models refuse
    a request that sends that thinking back. The small one can
    refuse it. The code of the framework asks once more without that
    thinking then. Tried on the same day through the gateway: it
    takes the refusal itself, removes all earlier thinking and asks
    once more. So nobody sees an error. A change that is added behind
    the history leaves the thinking valid, and the framework can do
    that. A history that is compacted must not keep an answer with
    its thinking behind a summary of our own. The ninth slice was
    changed for that. An agent that gets other instructions between
    two turns loses its thinking too. Today that happens when a person
    changes the settings of a project while an agent of it waits.
- **Idea, 2026-12-29.** An agent knows the time and how long
  something took. The server stores a time for every event, run,
  thread and note, and the page shows them. An agent is told the
  date. It is told neither the hour nor how long a run or a step
  took. Two ways are noted, and they can stand side by side. A
  tool gives every agent the time. The texts that an agent gets
  carry times: when a run began, how long it took, how long a tool
  call took. A time that changes with every request does not
  belong at the front of a prompt, since the cache of the provider
  would not apply then. Of this the date is built.
- **Context.** Compacting the history, cutting large tool results,
  caching prompts, and loading tool descriptions only when needed.
- **A strategy for compacting.** The session of an agent grows until
  it no longer fits. How it is compacted is an important point of
  the design and needs a strategy of its own, not only a function.
  A rough course as an idea: the important parts go into the memory
  first, then the session is compacted. A skill could define what
  goes into the memory. Compacting starts by itself when the
  session reaches a set share of the context.
  - **Decided 2026-12-29** for the console of a coordinator. What
    it carries from its earlier runs is summarized and not cut.
    What matters goes into the memory before. Section 15 of
    [FIFTH_SLICE.md](FIFTH_SLICE.md) proposes how. Also listed in
    DECISIONS.md.
  - Compacting is not bound to one provider. It is a request to a
    model for a summary that then stands in place of the older
    messages. The installed version of the framework has a hook
    for it. Read in its code on 2026-12-29, not tried.
  - What the installed version of the framework holds, read in
    its code on 2026-12-29 and not tried. One part asks for
    compacting before a request, when the estimate of its tokens
    passes a share of the context window or a fixed number. Its
    default is 85 of 100 parts. An agent can ask for it too, with
    a word on what to keep. A second part compacts with the way
    of the provider. It covers the protocol of Anthropic and the
    newer one of OpenAI. A hook takes a way of one's own, such as
    a model that summarizes. No ready part of that kind was found.
  - What follows for this system. A Claude model is reached with
    the protocol of Anthropic and the other models with that of
    OpenAI. A way of our own in the hook works for every model,
    and the ninth slice built one. The framework takes the size of
    a context window from a list of known models. A name that the
    gateway gives is not in it, so the size has to be set. Without
    a size the part that asks does nothing and warns. The history
    of an agent is stored between its turns.
  - **Direction given 2026-12-29, not decided.** A compacted
    history does not take the place of the whole one. A mark of
    the compaction is stored in the history and holds the
    summary. Everything before the mark stays stored and stays
    visible on the page. The model gets the content of the mark
    and what came after it. The page shows the mark as a line of
    its own, with the summary to open. The framework has a part
    of a message for such a mark, and its result of a compaction
    says from which message on the history was kept as it was.
    It names a store that keeps the whole conversation as a use
    of that. Read in its code, not tried.
  - **Built.** [NINTH_SLICE.md](NINTH_SLICE.md) is the design by
    which the history of an agent is compacted along these lines.
- **Plan mode.** Plan first, get the approval, then change.
- **Undo.** Rewind files to an earlier step, and branch a run off from
  a step.
- **Instructions of the target repository.** Read files such as
  `AGENTS.md` there.
  - **Direction of 2026-12-29, not decided.** A repository of a
    project holds files of instructions, and the system loads them
    for an agent that works there. `AGENTS.md` is the open format
    for such a file. It is plain Markdown without required fields.
    A folder can hold one of its own, and the file nearest to the
    changed file counts. The Agentic AI Foundation under the Linux
    Foundation keeps the format.
  - **Built in part.** An agent with a working copy gets the file at
    the top of the repository, as it was at the start of the run.
    The README of the package `worker` says how. The instructions of
    the project count where the two differ. Files in folders below
    are not read. Still open are other names, such as `CLAUDE.md`,
    agents without a working copy, and a place in the web interface
    that shows the file.
- **Environment per repository.** Install dependencies, run a set-up
  script, keep environments.
- **Triggers.** Start a run from a ticket, a webhook, a schedule or a
  chat message.
  - **Idea, 2027-01-01, firm and not built.** Schedules. A task starts
    at a set time or in a rhythm, without a person. Today nothing in
    the system starts a run by the clock. It would need a clock at the
    server, a page where a person sets and stops a schedule, and a
    rule for a start that was missed, such as while the server was
    down. Open is whose run such a run is, and what happens when it
    asks a person and nobody is there. The workflows that refresh the
    dependencies and go through the memory are candidates for it.
- **Git platform.** Open pull requests, and feed review comments and CI
  results back to the agents.
- **Notifications.** Tell a person when a question waits or a run ends.
- **Structured questions.** A question with given answers, so it is
  answered with one click.
  - **Idea, 2027-01-01, firm and not built.** An agent asks and names
    a few answers, and can mark the one that it proposes. A person
    picks one by a click or writes something else. Today a question of
    an agent is plain text, and a person writes the answer. It would
    need the list of answers to go with the question, a button for
    each where the page shows the question, and the picked one to
    reach the agent as the answer.
- **A visible task list.** The agent keeps its steps as a list, and the
  tree shows the progress.
  - **Idea, 2027-01-01, firm and not built.** The agent marks each
    step of its list as open, in work or done, and a person sees the
    list on the page of the run while the agent works. It would need a
    tool with which the agent writes the list, a place where the
    server keeps it, and a block on that page. Open is how the list of
    each agent stands beside the tree of the run.
- **Waiting without cost.** An agent waits for a CI run without using
  tokens.
- **Without an interface.** The same agent as a command in a pipeline.
- **Evaluation.** Test tasks with a known result, to compare versions
  of prompts and models.

Learning from runs follows five principles:

1. The strongest model reviews, a cheaper one builds.
2. A finding enters the list only after it was read in the code. The
   builder checks it against the current code before it builds.
3. A finding is written for someone who was not there: its place, its
   evidence, its change and its test.
4. The decisions of a person are asked in one round at the start. Then
   the work runs through.
5. Two lists live across runs: what is fixed already, and what was
   decided and is not reported again. They are stored in the memory of
   the project.

- **Idea, 2026-12-29.** Recursive improvement: the system improves
  what it works with, in rounds. Nothing of it is ordered or
  designed. **Open:** what it covers. It can mean the types of the
  agents and their instructions, the workflows, the skills, the
  checks for commands, the memory, or the code of this system
  itself. Open too: who starts a round, what a round is measured
  by, and which change needs a person before it holds. A change to
  the checks or to the rights of an agent touches the security of
  the system. The ideas above on a prompt with a version, on
  approvals for a new workflow and on test tasks with a known
  result are parts that it could build on.

## 17. Sources

Read on 2026-12-28.

- Pydantic AI, index of the documentation:
  <https://pydantic.dev/docs/ai/llms.txt>
- Pydantic AI, multi-agent applications:
  <https://pydantic.dev/docs/ai/guides/multi-agent-applications/>
- Pydantic AI, compatible APIs with LiteLLM:
  <https://pydantic.dev/docs/ai/models/compatible-apis/>
- Pydantic AI, agent spec:
  <https://pydantic.dev/docs/ai/core-concepts/agent-spec/>
- Pydantic AI, embeddings:
  <https://pydantic.dev/docs/ai/guides/embeddings/>
- Pydantic AI, event stream:
  <https://pydantic.dev/docs/ai/capabilities/process-event-stream/>
- Pydantic AI, user interfaces:
  <https://pydantic.dev/docs/ai/integrations/ui/overview/> and
  <https://pydantic.dev/docs/ai/guides/web/>
- Harness, overview: <https://pydantic.dev/docs/ai/harness/>
- Harness, sub-agents: <https://pydantic.dev/docs/ai/harness/subagents/>
- Harness, advisor: <https://pydantic.dev/docs/ai/harness/advisor/>
- Harness, dynamic workflow:
  <https://pydantic.dev/docs/ai/harness/dynamic-workflow/>
- Harness, peers: <https://pydantic.dev/docs/ai/harness/peers/>
- Harness, memory: <https://pydantic.dev/docs/ai/harness/memory/>
- Harness, artifact scanning:
  <https://pydantic.dev/docs/ai/harness/artifact-scanning/>
- Harness, work log: <https://pydantic.dev/docs/ai/harness/work-log/>
- Harness, step persistence:
  <https://pydantic.dev/docs/ai/harness/step-persistence/>
- Harness, pgtask: <https://pydantic.dev/docs/ai/harness/pgtask/>
- Harness, Temporal: <https://pydantic.dev/docs/ai/harness/temporal/>
- Sandbox for shell commands in Claude Code:
  <https://code.claude.com/docs/en/sandboxing>
- Sandbox in Codex:
  <https://learn.chatgpt.com/docs/sandboxing>
- Harness, permissions:
  <https://pydantic.dev/docs/ai/harness/permissions/>
- Harness, tool call judge:
  <https://pydantic.dev/docs/ai/harness/tool-call-judge/>
- Harness, approval reviewer:
  <https://pydantic.dev/docs/ai/harness/approval-reviewer/>
- Harness, guardrails: <https://pydantic.dev/docs/ai/harness/guardrails/>
- Harness, ACP: <https://pydantic.dev/docs/ai/harness/acp/>
- LiteLLM, agent gateway, from a search summary:
  <https://docs.litellm.ai/docs/a2a>
- NATS at the CNCF: <https://www.cncf.io/projects/nats/>
- Read on 2026-12-29. Cloud environments of Claude Code, with the
  levels of network access, scripts and kept files:
  <https://code.claude.com/docs/en/cloud-environments>
- Read on 2026-12-29. Cloud environments of Codex, with the image,
  scripts and kept containers:
  <https://learn.chatgpt.com/docs/environments/cloud-environment>
- Read on 2026-12-29. Access to the internet for an agent of Codex,
  marked there as the description of an older version:
  <https://learn.chatgpt.com/docs/cloud/internet-access>
- Read on 2026-12-29. Steps before the coding agent of GitHub Copilot
  starts:
  <https://docs.github.com/en/copilot/how-tos/use-copilot-agents/coding-agent/customize-the-agent-environment>
- Read on 2026-12-29 and 2026-12-30. The specification of Agent
  Skills, a format for skills as folders with a file `SKILL.md`:
  <https://agentskills.io/specification>
- Read on 2026-12-29. Skills at the gateway LiteLLM:
  <https://docs.litellm.ai/docs/skills>
- Read on 2026-12-29. Spend at the gateway LiteLLM and data of its
  own that a request carries:
  <https://docs.litellm.ai/docs/proxy/cost_tracking>
- Read on 2026-12-29. The first page of the documentation of
  LiteLLM, which names its parts for MCP servers and for agents:
  <https://docs.litellm.ai/docs/>
- Read on 2026-12-29. Forgejo, a Git server to host oneself. Its
  installation as a container, its licence, its API and the
  scopes of its access tokens:
  <https://forgejo.org/docs/latest/admin/installation/docker/>,
  <https://forgejo.org/faq/>,
  <https://forgejo.org/docs/latest/user/api-usage/>,
  <https://forgejo.org/docs/latest/user/token-scope/>
- NIST, guideline on signing in, SP 800-63B-4, read on 2026-12-30:
  <https://pages.nist.gov/800-63-4/sp800-63b.html>
- OWASP, storing passwords and managing sessions, read on 2026-12-30:
  <https://cheatsheetseries.owasp.org/cheatsheets/Password_Storage_Cheat_Sheet.html>,
  <https://cheatsheetseries.owasp.org/cheatsheets/Session_Management_Cheat_Sheet.html>
- W3C, passkeys, Web Authentication Level 3, read on 2026-12-30 for
  the names that a passkey works under:
  <https://www.w3.org/TR/webauthn-3/>
- Anthropic, what thinking is tied to, read on 2026-12-30:
  <https://platform.claude.com/docs/en/build-with-claude/preserved-thinking/prefix-checks>
- Anthropic, compacting a history, read on 2026-12-30:
  <https://platform.claude.com/docs/en/build-with-claude/compaction-on-demand>,
  <https://platform.claude.com/docs/en/build-with-claude/compaction-thinking-blocks>
- Read on 2026-12-29. `AGENTS.md`, an open format for a file of
  instructions for agents in a repository, who keeps it, which
  tools read it and which file counts in a folder:
  <https://agents.md/>
- Read on 2027-01-02, for the images and the containers of
  [section 14](#14-deployment):
  - Docker, building in stages:
    <https://docs.docker.com/build/building/multi-stage/>
  - Distroless, base images without a shell:
    <https://github.com/GoogleContainerTools/distroless>
  - Docker, what a hardened image is:
    <https://docs.docker.com/dhi/explore/what/>
  - Docker, what hardening covers:
    <https://docs.docker.com/dhi/explore/security-concepts/hardening/>
  - Docker, kinds of hardened images:
    <https://docs.docker.com/dhi/explore/available/>
  - Docker, the list of what an image contains:
    <https://docs.docker.com/build/metadata/attestations/>
  - GitHub, what a signed record says and what it does not say:
    <https://docs.github.com/en/actions/concepts/security/artifact-attestations>
  - Kubernetes, checking the signature of an image:
    <https://kubernetes.io/docs/tasks/administer-cluster/verify-signed-artifacts/>
  - NIST, guide to the security of containers, SP 800-190:
    <https://nvlpubs.nist.gov/nistpubs/SpecialPublications/NIST.SP.800-190.pdf>
  - Kubernetes, sandboxes and machines of their own:
    <https://kubernetes.io/docs/concepts/security/multi-tenancy/>
  - gVisor, what it is and what it does not protect:
    <https://gvisor.dev/docs/architecture_guide/intro/>
  - gVisor, names in a network of Docker:
    <https://gvisor.dev/docs/user_guide/faq/>
  - gVisor, what it costs in speed:
    <https://gvisor.dev/docs/user_guide/production/>
  - Firecracker, its devices and what it runs on:
    <https://github.com/firecracker-microvm/firecracker/blob/main/FAQ.md>

## 18. Open questions

1. What the work beyond code needs in detail (section 1).
2. The details of handing tasks to workers on JetStream: how a task
   is handed out, how a dead worker is noticed and how a run is
   taken up again (section 11).
3. What a workflow file looks like in detail (section 4).
4. The registry of agent types: its fields, the roles and the model of
   each (section 3).
5. Which levels and occasions get a consultation (section 6).
6. How a worker without a container is secured (section 9).
7. Who gets which token and for how long (section 9).
8. How the rules are written that say which code may go to which
   model provider (section 12).
9. The final cut of the packages and their names (section 15).
10. Which further roles and rights the server needs (section 10).
    Today every user has one role, administrator or user. This is
    decided when it is needed.
11. How the tools and the packages of a project get into the
    sandbox: an image for each kind of project, access to the
    network, a store of loaded packages, or several of these
    (section 9).
