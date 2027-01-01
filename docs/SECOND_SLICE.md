# The second slice

Written 2026-12-29. This file is the design of the second slice of
Officina. The slice is built. The first slice is described in
[FIRST_SLICE.md](FIRST_SLICE.md). [IDEAS.md](IDEAS.md) holds the ideas
of the project, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is the design for this slice. It is not a decision for the project.
[Section 12](#12-choices-of-this-design) lists the choices that this
design made on its own.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. What the slice does](#2-what-the-slice-does)
- [3. What it leaves out](#3-what-it-leaves-out)
- [4. The layers of the server](#4-the-layers-of-the-server)
- [5. Tasks and turns](#5-tasks-and-turns)
- [6. The store for steps](#6-the-store-for-steps)
- [7. The tree of agents](#7-the-tree-of-agents)
- [8. Agent types and workflows](#8-agent-types-and-workflows)
- [9. Subjects, rights and the contract](#9-subjects-rights-and-the-contract)
- [10. The API, the web interface and the client](#10-the-api-the-web-interface-and-the-client)
- [11. Known limits](#11-known-limits)
- [12. Choices of this design](#12-choices-of-this-design)

## 1. What is decided

Decided on 2026-12-28:

- The server gets three layers. One takes HTTP and WebSocket in and
  out. One decides and knows no HTTP, no SQL and no messaging. One
  reads and writes and decides nothing. Imports point down only.
- A worker reaches the system through NATS alone. The server alone
  writes to PostgreSQL. The browser talks to the server alone.
- A run survives a restart.
- There is no fixed workflow. Workflows are stored as description
  files, one per kind of problem. A dispatching agent picks one and
  spawns the agents in stages.
- A small model that has a question asks a larger model first. A
  further question goes to the agent that spawned it.
- A level that cannot solve a problem hands it to the level above,
  together with the context or a part of it.
- A person can send a message to a running agent, pause it and take it
  over.

Decided on 2026-12-29:

- For now tasks are handed to workers and taken up again on JetStream,
  with a store for steps of this project. This part is enclosed, so
  that another solution can take its place.
- The client package is the Python client of the HTTP API of the
  server. It holds nothing else. The worker's side of the connection
  over NATS moves into the worker package.
- For now an agent does not report use cases nobody thought of. What
  rises is a question, to the level above or to the models it
  consults.
- A model gateway refuses requests once a spending limit is reached.
  The cheapest model is used for runs against a real provider.

## 2. What the slice does

The slice has four parts. They are built in this order.

1. **Layers.** The server is sorted into its three layers. Nothing
   changes for a worker or a browser.
2. **Tasks and turns.** A run starts at the server. The server hands
   the work to a free worker through JetStream. A worker that dies is
   replaced by another one, which goes on after the last stored step.
3. **A tree of agents.** Agent types and workflows are description
   files. An agent asks the server to spawn children and gets their
   results. An agent that cannot go on asks the level above. The root
   asks a person. A person can stop a run.
4. **The client.** The client package becomes the Python client of the
   HTTP API.

## 3. What it leaves out

- Tools that change something. The agents of this slice read files and
  list folders. Writing files, shell commands, Git and the integration
  agent need the decisions on security first.
- MCP servers and skills in an agent type.
- A memory that the agents of a tree share, and compacting.
- Consultation as a part of its own, with opinions in a fixed form.
  An adviser is an agent type, and several can be spawned side by
  side.
- Roles and a login at the API. Rights per worker in NATS.
- A command line tool for people.
- A message to a running agent other than the answer to its question.
  Pausing and taking over.
- Tasks for some of the workers alone, and a working folder per
  task.
- A check by the server that a workflow was followed.

## 4. The layers of the server

The package of the server gets four folders. The first two form the
top layer.

| Folder | What it does | What it must not know |
|---|---|---|
| `web` | takes HTTP and WebSocket in and out | SQL, NATS |
| `intake` | takes the messages of the workers in and answers their requests | HTTP, SQL |
| `domain` | decides: what an event means, when a turn begins, what a wait needs | HTTP, SQL, NATS |
| `data` | reads and writes PostgreSQL, publishes to NATS and reads its streams | HTTP, and any rule |

- `web` and `intake` call `domain`. `domain` calls `data`. Nothing calls
  upwards. `intake` may use the NATS parts of `data` directly.
- `data` has two folders: `storage` for PostgreSQL and `messaging`
  for NATS. The second is the only part of `data` that `intake`
  uses.
- `domain` has three folders by subject: `runs`, `tree` and `turns`.
  `turns` uses `tree`, and `tree` uses `runs`. There is no circle.
- The modules that start the server stand above the layers: the
  command, the settings and the module that connects the parts.
- A decision that needs several writes in one transaction is a function
  of `domain`. It opens a transaction of `data` and calls its reads and
  writes inside. `data` offers the transaction and decides nothing.
- A test holds the direction of the imports and the libraries each
  layer must not import.

## 5. Tasks and turns

### Words

- **Agent.** One node of the tree of a run. It has a type, a task, a
  state and a parent, or none when it is the root.
- **Turn.** One stretch of work of an agent, done by one worker. A turn
  begins when a worker takes a task and ends when the agent finishes,
  fails or waits. An agent that waits gets a new turn when what it
  waits for has arrived.
- **Task.** The message that asks for the next turn of an agent. It
  holds ids only.
- **Step.** One message of the conversation between an agent and its
  model, stored at the server.

### The course of a turn

1. The server stores a task and publishes it to the stream of tasks.
   The stream keeps a message until a worker has confirmed it.
2. A worker asks JetStream for the next task. All workers share one
   consumer, so each task goes to one of them.
3. The worker asks the server to begin the turn. The server answers
   with the briefing: the number of the turn, the type of the agent,
   its task, the results it waited for and where its steps and events
   end. Or it answers that there is nothing to do, and the worker
   confirms the task and drops it.
4. The worker reads the stored steps, builds the agent and lets it go
   on. It stores each new step before the next one starts, and reports
   the events as in the first slice.
5. While it works the worker tells JetStream at short intervals that
   the task is in progress.
6. At the end the worker reports the last event of the turn and then
   confirms the task.

### A worker that dies

- A task that is not confirmed and not reported as in progress comes
  again after a time limit. Another worker takes it and begins a new
  turn. It goes on after the last stored step.
- The server counts the turns of an agent that began and never ended.
  After three in a row the agent fails.
- Each begun turn has a number. Steps and events carry it. The server
  refuses a step and drops an event of a turn that is not the newest.
  A worker that was cut off and still runs is stopped this way at its
  next step.
- A tool call that was under way when the worker died is made again.
  The tools of this slice only read, so this does no harm.
- A call that waits can be made again too, with the same id. So a
  request to spawn, to ask or to answer is safe to repeat. The
  server knows it by the agent, the step of the answer of the model
  and the id of the call, and gives the first answer again.
- A new turn can find a finished answer as the last step. The worker
  then reports the end and asks no model.
- A worker that is stopped by a signal gives its turn back to the
  server and then its task to the stream. Another worker takes the
  task up at once. A turn that was given back is not lost. It does not
  count toward the three and does not begin their count anew. When
  the server does not answer within three seconds, the turn counts as
  lost.
- A request of a worker that fails inside the server gets no answer.
  The worker asks again for a limited time and then lets the task
  go. An answer that refuses is for a request that is wrong.

### A server or NATS that restarts

- The server holds no state of a run in memory. It reads the state
  from PostgreSQL.
- Tasks and events lie in streams that are stored in files.
- A task is stored in PostgreSQL first and published after. At its
  start and at intervals the server publishes the tasks that are
  stored and were not published. The id of a task lets JetStream store
  it once.

## 6. The store for steps

- The server stores the steps of an agent in their order. It does not
  look inside a step. A step is a row of bytes with a size limit.
- A worker adds a step with a request and waits for the answer. It
  reads the steps in pages.
- One message of the conversation is one step. The worker numbers
  its steps itself. It stores a request before it asks the model,
  and the results that a turn collected before it waits.
- A trial with stand-in models pins what the design relies on: a
  run that goes on from stored messages, and a tool call that waits
  for a result from outside. Its tests are part of the agents
  package.
- Pydantic AI has a part that keeps a conversation as a log of
  messages. The store is not built on it. That part saves only when
  it is called and misses the request that comes next.
- The steps hold what the model saw and said in full. Events stay cut
  for display.

## 7. The tree of agents

### Spawning

- An agent spawns a child with the tool `spawn_agent`. It names the
  type, the task and, if it wants, a workflow.
- The worker sends the request to the server. The server checks that
  the type of the parent may spawn this type and that the limits hold.
  It stores the child and a task for its first turn.
- The call does not return in this turn. The parent goes on with the
  other tool calls of the same answer of the model and then waits. Its
  turn ends.
- The server notes for each such call what it waits for. When the
  agent waits and every one of its calls has its result, the server
  stores a task for the next turn. The briefing of that turn holds the
  results. Together they have a limit of length. What goes beyond
  it is cut, and the result says so.
- Several children that are spawned in one answer of the model run at
  the same time, on as many workers as are free.

### What a child gives back

A child stops in one of three ways. Each gives the parent a result for
its call.

| The child | The parent gets |
|---|---|
| finishes | the result |
| fails | the kind of the failure and its text |
| asks | the question and what the child tried |

### Questions

- An agent with a question first asks a larger model. The larger
  model is an agent type of its own, an adviser. It is spawned like
  any other child and sees only the question. So its tokens and its
  answer stand in the tree.
- Which tools an adviser has is a matter of its type. The example
  has none. In the second slice no type of the example set might
  spawn the adviser. Since 2026-12-30 the architect and the
  engineer may.
- A further question goes up with the tool `ask_above`. The agent
  waits. Its parent gets the question as the result of its call.
- The parent answers with the tool `answer_agent`. The child gets a
  new turn with the answer. The parent waits again for what the child
  gives back next.
- A parent that cannot answer asks the level above in the same way.
- A question of the root goes to a person. The web interface shows it
  and takes the answer.

### Limits and stopping

- A run has at most a set number of agents, and a tree a set depth.
  A request to spawn beyond a limit is refused, and the tool call
  fails with a sentence that says why.
- A turn has at most a set number of requests to a model. An agent
  that goes past it fails.
- A person can stop a run. Every agent of it that is not at an end
  becomes stopped. The server then begins no turn for it and refuses
  its steps, so a worker ends its turn at the next step.
- An agent that finishes or fails leaves no child behind. Every agent
  below it that is not at an end becomes stopped, by the same rule. A
  child whose question was never answered ends this way, and so does
  a child whose parent failed.

## 8. Agent types and workflows

Both are text files in a folder that the server reads at its start. A
file has a short head with fields and a body of text.

An agent type:

| Field | Meaning |
|---|---|
| `name` | the name that a spawn request uses |
| `description` | one sentence for the agent that chooses a type |
| `model` | the logical name of its model |
| `tools` | the names of its tools |
| `spawns` | the types it may spawn, or none |

The body holds the instructions of the agent.

A workflow:

| Field | Meaning |
|---|---|
| `name` | the name that a spawn request uses |
| `description` | one sentence on the kind of problem it is for |
| `lead` | the type of the agent that leads it |

The body is written like a prompt. It tells the lead in which stages
to work, which types to spawn, what runs side by side and when a
review sends work back.

- The root of a run is a dispatcher unless the request names another
  type. Its briefing lists the workflows. It picks one and spawns its
  lead.
- Every agent sees the workflows whose lead it may spawn. The
  dispatcher is no special case. A request to spawn that names a
  workflow and another type than its lead is refused.
- A briefing lists the types that the agent may spawn, each with its
  description.
- The names of the tools are part of the shared contract. The server
  refuses a type that names an unknown tool.
- The tool `read_file` returns the lines of a file, each with its
  number. The model can name the first line and the most lines. One
  answer has at most 16,000 characters and ends at the end of a line.
  When the file goes on, the answer says at which line and how many
  lines the file has. A line that is longer than one answer is cut.
  The tool `list_folder` names the size of each file in bytes.
- The repository ships a small set as an example: a dispatcher, a
  researcher that splits a question about a folder, a reader that
  answers one part, and a reviewer that checks the joined answer. One
  workflow puts them in stages.

## 9. Subjects, rights and the contract

Subjects, each behind the prefix of the system:

| Subject | Who publishes | What it carries |
|---|---|---|
| `events.<run>.<agent>` | worker | the events, as in the first slice |
| `tasks.<pool>` | server | a task, kept by a stream that works as a queue |
| `server.turns.begin` | worker | the request to begin a turn |
| `server.turns.give_back` | worker | the request to end a turn whose worker is stopped |
| `server.steps.add` | worker | one step |
| `server.steps.read` | worker | the request for a page of steps |
| `server.agents.spawn` | worker | the request to spawn a child |
| `server.agents.message` | worker | a message to another agent: a question for the level above or the answer to a child |

- There is one pool with the name `default`. The code has no word
  for a pool today: all workers share the tasks, and
  `tasks_for_workers` gives their subject. Where a later design
  says pool, it means these workers.
- The request to open a run is gone. A run starts at the HTTP API.
- A worker may also ask the consumer of the tasks for a message and
  confirm it. It gets the right to publish on these two subjects of
  JetStream and on no other.
- The contract gets the number 2. Every event carries the number of
  its turn. Two events are new: an agent went on, with the reason, and
  an agent waits, with the calls it waits for.
- The events of contract 1 are not carried over. The revision of the
  tables removes the runs of the first slice.

## 10. The API, the web interface and the client

New in the HTTP API:

| Request | What it does |
|---|---|
| `POST /api/runs` | starts a run for a task, with the type of its first agent if wanted |
| `GET /api/runs/{id}/agents` | the agents of a run with parent, type, state and tokens |
| `POST /api/runs/{id}/stop` | stops a run |
| `POST /api/agents/{id}/answer` | answers the question of a root that waits |

- The live connection of a run sends its agents once when it opens
  and again after each change.
- The web interface gets a field to start a run, the tree of a run,
  the events of one agent, the question of a waiting root with a field
  for the answer, and a button to stop.
- What the API sends is described once, in the package that all share.
  The server and the client both use it.
- The client package holds one class with a method for each request of
  the API. Its tests run against the application of the server in the
  same process. It does not cover the live connections.

## 11. Known limits

- All workers share one user in NATS. A worker can confirm the task of
  another one and read the steps of any agent.
- A worker has one working folder, given at its start. Every agent it
  runs sees that folder.
- A question of one child reaches its parent only when the other
  children of the same answer have stopped too.
- A request to a model that is under way is not broken off by a stop.
  It ends, and the turn ends at the next step.
- Steps hold file contents and answers in full. They can carry a
  secret, like the events.
- The server does not check that a lead follows its workflow.
- A child gives its parent a result that is cut to the limit of a text
  of an event.

## 12. Choices of this design

These points are choices of this design and no decisions of the
project. They hold for this slice and are open beyond it.

1. The top layer has two folders, one for HTTP and one for the
   messages of the workers. Messaging is part of the bottom layer.
2. A worker pulls its tasks from JetStream itself, with two narrow
   rights. The server does not hand them out in an answer.
3. A task holds ids only. The worker asks the server for the briefing.
4. A turn that begins anew goes on at the border of a step.
5. A wait ends the turn and frees the worker. Spawning, a question
   and a result from outside all use this one way.
6. Three lost turns in a row fail an agent.
7. The server does not look inside a step. The store is a small one
   of this project, not the conversation store of Pydantic AI.
8. Agent types and workflows are text files with a head of fields.
   They lie in a folder of the server, not in the database.
9. A workflow has a lead. The dispatcher picks the workflow and spawns
   the lead.
10. A run can be stopped. This is the first part of intervening.
11. Limits for agents per run, depth and requests per turn.
12. The events of the first slice are removed, not converted.
13. The example set of types and its workflow.
14. An adviser is an agent type, not a tool of its own.
15. The tools to ask and to answer stay apart for the model. Below
    them is one way for a message between two agents, with its
    kind. The answer of a person takes the same way.
