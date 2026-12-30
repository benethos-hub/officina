# The first slice

Written 2026-12-28. This file describes the smallest version of
Officina that works from start to end. It is the plan for the first
code in the repository.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. What the slice does](#2-what-the-slice-does)
- [3. What the slice leaves out](#3-what-the-slice-leaves-out)
- [4. The parts and the way of a message](#4-the-parts-and-the-way-of-a-message)
- [5. Subjects and rights in NATS](#5-subjects-and-rights-in-nats)
- [6. The contract: events and requests](#6-the-contract-events-and-requests)
- [7. The server](#7-the-server)
- [8. The worker](#8-the-worker)
- [9. The web interface](#9-the-web-interface)
- [10. Containers and tests](#10-containers-and-tests)
- [11. Known limits](#11-known-limits)
- [12. Sources](#12-sources)

## 1. What is decided

Decided 2026-12-28.

- The first slice has four steps. One agent runs on the local machine
  and works on a small task through the model gateway. It reports its
  steps to the server. The server stores them in PostgreSQL. The web
  interface shows them as they arrive.
- A worker reaches the system through NATS alone. Its events go up on a
  subject, and JetStream keeps them until the server has read them.
  Commands go down to it through NATS. A request that needs an answer
  is a request and reply over NATS, and the server answers it.
- The server alone writes to PostgreSQL. The browser talks to the
  server alone.

Everything below is the design of the slice. It holds for the slice. It
is not a decision for the project, and a later part may change it.

Names used here: NATS is a messaging system. A subject is the address a
message is sent to. JetStream is the part of NATS that stores messages.
Pydantic AI is the Python framework the agents are built on. LiteLLM is
the first model gateway, a service that passes requests on to language
models.

## 2. What the slice does

1. A person starts one agent from the command line with a task and a
   working directory.
2. The worker asks the server to open a run and gets the id of the run.
3. The agent works on the task. It can read files of its working
   directory through one tool.
4. The worker reports each step of the agent as an event.
5. The server stores each event and passes it on to the browsers that
   watch.
6. The web interface lists the runs. It shows one run as a timeline
   that grows while the agent works.

## 3. What the slice leaves out

- Spawning agents, roles and workflow files.
- Commands to a running agent. The decision names them. The slice has
  no command yet.
- The memory of the agents, consultation and escalation.
- Handing tasks to workers and taking up a run after a restart.
- The model that checks a request or a tool call.
- Budgets and costs in money. The slice reports tokens.
- A login for the web interface and rights per worker.
- Images for the server and the worker. Both run from the Python
  environment of the repository.
- The three layers of the server. They are decided and come after the
  slice. The slice keeps storage, messaging and the API in
  sub-packages of their own, which the layers later take up.
- Monitoring with Grafana and OpenTelemetry.
- The text of a model piece by piece. The slice reports finished
  steps.

## 4. The parts and the way of a message

| Part | Package | What it does in the slice |
|---|---|---|
| contract | `common` | the events, the requests and the subjects, as types |
| worker side of NATS | `client` | opens a run, reports an event |
| agent | `agents` | the agent, its tool, the translation of its steps into events, the command that starts it |
| server | `server` | reads the events from NATS, stores them, answers requests, offers HTTP and WebSocket |
| web interface | `ui` | the list of runs and the timeline of one run |

The way of an event:

1. The agent finishes a step.
2. The worker builds an event and publishes it to JetStream. It waits
   until JetStream confirms that the event is stored.
3. The server takes the event from JetStream and checks it against the
   contract.
4. The server writes it to PostgreSQL and then confirms it to
   JetStream.
5. The server sends it to every browser that watches the run.

An event that the server has not confirmed is delivered again. The
server stores an event with a known id only once. Both together mean
that no event is lost and none is stored twice.

The `agents` package depends on `client` and `common`. The `client`
package depends on `common`. The `server` package depends on `common`.
No package depends on `server`.

## 5. Subjects and rights in NATS

| Subject | Who publishes | What it carries |
|---|---|---|
| `officina.events.<run>.<agent>` | the worker | the events of one agent of one run |
| `officina.server.runs.open` | the worker, as a request | the request to open a run |

- The first token `officina` is a setting, so that a test uses a subject
  space of its own.
- `<run>` and `<agent>` are ids. A token is refused when it holds a
  dot, a wildcard or white space.
- A later child agent adds its id to the subject of its parent. A
  subscription with a wildcard then selects a whole branch of the tree.
- One stream named `EVENTS` keeps everything under `officina.events`. It
  keeps messages until a limit of age or size is reached. A message
  carries the id of its event, and the stream refuses a second message
  with the same id.
- The server reads the stream through one consumer that survives a
  restart. It confirms each message on its own.

The slice has two users in NATS, entered by hand:

| User | May publish | May subscribe |
|---|---|---|
| worker | the two subjects above | its own replies |
| server | what it needs to manage the stream, and its replies | the requests under `officina.server`, and its own replies under a prefix of its own |

The worker may not manage JetStream. A test shows that the worker
cannot read the events of the stream.

The server reads the stream through replies. They arrive under a
prefix that no worker may read. Under the prefix that the workers
use for their replies, a worker could read every event along.

## 6. The contract: events and requests

Every event has the same frame:

| Field | Meaning |
|---|---|
| `contract` | the version of the contract, 1 in the slice |
| `id` | the id of the event, also the id of its message |
| `run_id` | the run |
| `agent_id` | the agent |
| `seq` | the number of the event within its agent, from 1 |
| `time` | when the worker built the event, in UTC |
| `kind` | which event it is |
| `data` | what belongs to that kind |

The kinds of the slice:

| Kind | When | Data |
|---|---|---|
| `agent_started` | the agent begins | the type of the agent, the logical name of its model, the task |
| `model_requested` | a request goes to the model | the number of the request within the run |
| `model_responded` | the answer of the model is complete | its text, the names of the tools it calls, the tokens in and out |
| `tool_called` | a tool starts | the name of the tool, the id of the call, its arguments |
| `tool_returned` | a tool ends | the name of the tool, the id of the call, whether it worked, its result |
| `agent_finished` | the agent ends with a result | the result, the tokens and the requests of the whole run |
| `agent_failed` | the agent ends with an error | the kind of the error, its message |

- A text in an event is cut at a fixed length and marked as cut.
- The id of the call pairs a result with its call, also when a model
  calls the same tool twice in one answer.
- A text holds no character that the storage cannot keep. The worker
  replaces such a character before sending, and the server refuses
  an event that carries one. Without this an event could never be
  stored and would be delivered again and again.
- An encoded event stays far below the limit of a message in NATS,
  which is 1 MB by default.

The one request of the slice opens a run. It carries the task. The
answer carries the id of the run, or a reason why the run was refused.

The state of a run follows from its events: opened, running, finished
or failed.

## 7. The server

- **Storage.** Two tables: the runs and the events. An event gets a
  position that only grows. The browser asks for the events after a
  position. The id of an event is unique, and so is the triple of run,
  agent and number.
- **Intake.** At its start the server creates the stream and the
  consumer when they are missing. It takes one event at a time, which
  keeps the order. An event is dropped for good in four cases: it
  breaks the contract, it names an unknown run, it carries a number
  its agent used already, or its subject names another run or agent
  than the event itself. A dropped event is counted in a log line that
  holds its id and no content. An event that cannot be stored is not
  confirmed, so it comes again.
- **Messages of NATS itself.** NATS answers a request for the next
  message also with messages of its own, such as the notice that
  none is waiting. The server tells them from a message of the stream
  by the reply subject, which only a message of the stream carries.
  It does not go by the headers, since a worker sets the headers of
  its events. The Python client of NATS goes by a header named
  `Status`. One event with that header stopped the intake in a trial,
  so the server reads the stream without that part of the client. An
  event with a header that the contract does not name is dropped for
  good.
- **Requests.** The server answers a request only when the answer
  goes to the prefix that workers use for their replies. A request
  cannot direct an answer to the events or to the replies of the
  server.
- **HTTP.** The list of runs, one run, and the events of a run after a
  position.
- **WebSocket.** One connection for changes to the list of runs. One
  connection per run that first sends the stored events after a
  position and then each new one, each exactly once. A connection is
  told that something is new and reads it from the database after
  its last position. So nothing piles up in memory for a slow
  browser.
- **Contract.** The description of the HTTP API is generated, checked
  in and held to the code by a test. The messages of the WebSocket use
  the same types.
- **Access.** The server listens on the loopback address. It has no
  login in the slice. Two checks stand in for it. A WebSocket opened
  by the page of another site is refused. The server answers only
  under the names of the local machine and its own host. Without
  them any page open in the browser could read every event.

Libraries: FastAPI for HTTP and WebSocket, SQLAlchemy and Alembic with
psycopg for PostgreSQL, nats-py for NATS. Each of them is imported in
one module or one sub-package of the server.

## 8. The worker

- **The model.** The agent names its model by a logical name. A mapping
  in the settings says what stands behind the name and how it is
  reached: through the gateway or directly at a provider. One module
  turns a name into a model. Changing the gateway or leaving it out is
  a change of the mapping.
- **The agent.** One agent with one tool that reads a file of the
  working directory. The tool refuses a path that leaves the working
  directory.
- **Reporting.** One module turns the steps of a run into the events of
  the contract, in order and with rising numbers.
- **The command.** One command starts a run with a task, a working
  directory and the logical name of a model.
- **Tests.** A stand-in of Pydantic AI replaces the model. No test
  reaches a model or a gateway.
- **No contact that nobody set up.** A worker reaches only what its
  settings name. Pydantic AI shows a banner at the first run in a
  terminal and then asks an address of its maker once a day whether a
  newer version exists. The command of the worker turns both off.

## 9. The web interface

- React with TypeScript, built with Vite, with npm for its packages.
- Its types are generated from the checked-in description of the API.
- Two views: the list of runs and the timeline of one run. Both stay
  current through a WebSocket.
- The timeline first loads what is stored and then adds what arrives.
  One function merges both by position, and tests hold it.
- The slice aims at a clear and working view. The visual design comes
  later.

## 10. Containers and tests

Decided 2026-12-28: the containers are described by Compose files, in
folders laid out by purpose.

```
containers/
  test-database/       # PostgreSQL for the tests
    compose.yaml       #   the port on the loopback address only
    setup.sh           #   makes the server anew
    down.sh            #   removes it
    README.md          #   how to set it up and run the tests
  test-nats-server/    # NATS with JetStream for the tests, same files
  development/
    server/
      compose.yaml     # PostgreSQL and NATS for a server that runs
                       #   from the repository
  images/              # later: the images of the server and the worker
  production/          # later: the system in operation
```

- Every port is published on the loopback address only.
- No password stands in a versioned file. A set-up script creates the
  passwords in a folder named `secrets` beside it, which Git ignores.
- A set-up script also writes a file with what the tests need to
  connect. An environment variable names that file for pytest. A test
  that needs a container is skipped with a reason when its variable is
  not set.
- The checks before a commit run with both variables set. Only then
  the coverage counts.
- Each test run works in a database and a subject space of its own.
- The limits of the repository hold for the new code: the checks of
  ruff and mypy, a coverage of at least 80 % and modules of at most 500
  lines.
- A run through a real gateway is a script started by hand. It is not
  part of the suite.

## 11. Known limits

- **One user for all workers.** Every worker could publish into the run
  of another and read the replies to another. Rights per worker need credentials that the server issues
  for each connection. NATS offers this as auth callout.
- **Events can carry secrets.** An event holds what the model wrote and
  what a tool returned. The slice does not mask it.
- **One server process.** The server passes events on to the browsers
  from its own memory. Several server processes need another way.
- **The clock of the worker.** The time of an event comes from the
  worker. The order of events comes from their numbers and positions,
  not from the time.
- **Large results.** A result that does not fit into a message has no
  way yet.
- **A run that is broken off.** When the worker is stopped or cannot
  report an event, no last event arrives. The run then stays running
  in the list. Noticing a dead worker belongs to taking up runs again,
  which the slice leaves out.
- **One event at a time.** An event that cannot be stored holds back
  the later events of every run. A storage that fails for good stops
  the intake.

## 12. Sources

Read on 2026-12-28.

- NATS, authorization:
  <https://docs.nats.io/running-a-nats-service/configuration/securing_nats/authorization>
- NATS, auth callout:
  <https://docs.nats.io/running-a-nats-service/configuration/securing_nats/auth_callout>
- NATS, acknowledgment and redelivery:
  <https://docs.nats.io/learn/jetstream/acknowledgment>
- NATS, retention policies:
  <https://docs.nats.io/learn/jetstream/retention-policies>
- NATS, request and reply:
  <https://docs.nats.io/learn/core-nats/request-reply>
- NATS, the limit of a message:
  <https://docs.nats.io/reference/config/max_payload>
- NATS, a consumer reads past the subscribe rights of its user:
  <https://github.com/nats-io/nats-server/issues/3202>
- The Python client of NATS: <https://github.com/nats-io/nats.py>
- Pydantic AI, running an agent and its events:
  <https://pydantic.dev/docs/ai/core-concepts/agent/>
- Pydantic AI, the stream of events of a run:
  <https://pydantic.dev/docs/ai/capabilities/process-event-stream/>
