# The third slice

Written 2026-12-29. This file is the design of the third slice of
Officina. The design was confirmed for this slice on 2026-12-29.
The slice is built. One run of it against a real model was made on
2026-12-29. The second slice is described in
[SECOND_SLICE.md](SECOND_SLICE.md). [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [CLAUDE.md](../CLAUDE.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is the design for this slice. It is not a decision for the project.
[Section 12](#12-choices-of-this-design) lists the choices that this
design made on its own. [Section 13](#13-what-the-trial-found) says
what a trial found and what the design took from it.
[Section 14](#14-what-the-run-against-a-real-model-showed) says
what the run against a real model showed.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. What the slice does](#2-what-the-slice-does)
- [3. What it leaves out](#3-what-it-leaves-out)
- [4. Working copies](#4-working-copies)
- [5. The tools that change something](#5-the-tools-that-change-something)
- [6. The container for commands](#6-the-container-for-commands)
- [7. The check before a command](#7-the-check-before-a-command)
- [8. What an agent leaves behind](#8-what-an-agent-leaves-behind)
- [9. Agent types, checks and the example](#9-agent-types-checks-and-the-example)
- [10. Events, requests, the API and the web interface](#10-events-requests-the-api-and-the-web-interface)
- [11. Known limits](#11-known-limits)
- [12. Choices of this design](#12-choices-of-this-design)
- [13. What the trial found](#13-what-the-trial-found)
- [14. What the run against a real model showed](#14-what-the-run-against-a-real-model-showed)

## 1. What is decided

Decided on 2026-12-28:

- A model checks whether an agent may make a request or use a tool,
  and whether that is safe.
- A worker can also run without a container.
- A worker reaches the system through NATS alone.
- A person can send a message to a running agent, pause it and take
  it over.

Decided on 2026-12-29:

- A shell command of an agent runs in a container.
- Agents work on a copy of a repository, not on the working state of
  a person. Not every agent gets a copy or a branch of its own.
  Agents can share one, and some have none.
- A shell command has no access to the network, unless the type of
  its agent allows it.
- Before a command runs, it passes fixed rules, then a judge, then a
  person when the judge is unsure. The judge is a model or an agent
  that the configuration names. The configuration switches the stage
  of the person on and off.
- A notice to the sender when the receiver of a message is idle, and
  background tasks for longer requests of an agent, are built after
  the tools that change something.
- Runs against a real provider use the cheapest Claude model.
- The slice is tried on a small repository of its own that is made
  from scratch.

## 2. What the slice does

An agent changes files and runs commands. It does so in a copy of a
repository. What it did comes back as a branch.

1. A worker makes a working copy of a repository for an agent whose
   type asks for one.
2. The agent writes and changes files in the copy.
3. The agent runs commands. They run in a container that sees the
   copy and nothing else.
4. Each command passes a check first: fixed rules, a judging model
   and, when the judge is unsure, a person.
5. When the agent ends, its work is stored as a branch in the
   repository that the copy came from.
6. The web interface shows the commands, the verdicts of the check
   and the branch. A person allows or refuses a command there.

## 3. What it leaves out

- A push, and every token for Git.
- A list of hosts that a command may reach. The network of a command
  is on or off.
- Commands of a worker that has no container runtime. Such a worker
  offers the file tools alone.
- The sandbox of the operating system.
- A check before a file is written. The border of a file tool is the
  working copy.
- A judge that is an agent of the tree with turns of its own.
- An agent that merges the branches of others.
- MCP servers and skills.
- The notice for an idle receiver and background tasks.
- A user of its own in NATS for each worker.

## 4. Working copies

### Words

- The **source** is the repository that a worker is started on. It is
  the working state of a person.
- A **working copy** is a clone of a repository in a folder that the
  worker owns. Agents change files there.

### Who gets one

The type of an agent says where its agent works. The field is
`working_copy`.

| Value | Meaning |
|---|---|
| `none` | The agent reads the source, as in the second slice. It changes nothing. This is the value when the field is missing. |
| `own` | The agent gets a new working copy. |
| `parent` | The agent works in the working copy of its parent. |

- An agent with `parent` whose parent has no copy is refused when it
  is spawned. The parent gets the reason as the result of its call.
- Several agents can work in one copy at the same time. Nothing keeps
  two of them from changing the same file.

### Where a copy comes from

- An agent with `own` whose parent has no copy gets a clone of the
  source. The clone holds what is committed there. Changes that the
  person did not commit are not in it.
- An agent with `own` whose parent has a copy gets a clone of that
  copy. So a lead can hand parts of its work to children with copies
  of their own.
- A clone shares no file with what it was cloned from. A change in
  the copy cannot reach the objects of the source.
- Each copy has a branch of its own. Its name holds the first
  characters of the run and of the agent that owns the copy. A
  name that other work has taken gets a number at its end.
- A copy of a copy holds what the parent has committed. Changes
  that the parent did not commit are not in it.

### Where a copy lives

- A worker is started with a folder for working copies, beside the
  folder of the source.
- A turn of an agent can run on any worker of its pool. So the
  workers of one pool run on one machine and share both folders.
- The server stores for each agent which copy it works in. The task
  of a turn names it.

## 5. The tools that change something

| Tool | What it does |
|---|---|
| `write_file` | Writes a text file in the working copy. It makes the file or replaces it as a whole. |
| `change_file` | Replaces one passage of a text file with another. The passage has to stand in the file exactly once. |
| `run_command` | Runs a shell command in the container of the working copy. |

- A type names the tools of its agents, as before. A tool that
  changes something needs a working copy. A type that names one and
  has `working_copy: none` is refused when the files are read.
- `write_file` and `change_file` run in the worker. They hold the
  border of the working copy with the same check as `read_file`.
  They refuse a path below the folder `.git`.
- `read_file` and `list_folder` of an agent with a copy work on the
  copy.
- The answer of `run_command` holds the exit code and the output.
  Of a long output the model gets the beginning and the end. A
  command has at most 8,000 characters and 300 seconds. A command
  that runs too long is ended, and the answer says so.
- Tools that change something run one after another, also when the
  model calls several in one answer.

## 6. The container for commands

- A working copy has a container. The worker starts it at the first
  command and removes it with the copy.
- The container sees the working copy as its only folder from
  outside. It holds none of the worker's credentials, neither as a
  file nor as a variable.
- It runs as a user that is not root, with a read-only file system
  apart from the copy and a folder for temporary files, without
  capabilities and with limits for memory and processes.
- It has no network. A type with `network: true` gets a second
  container for the same copy that has one. A command of an agent of
  that type runs there. Each such container is in a network of its
  own. It reaches no other container, also none of another copy.
- A container sees one working copy. It sees neither the source nor
  the copy of another agent. Work passes from one copy to another
  only as a packed file, through the worker.
- The model never reaches the container runtime. The worker alone
  calls it, with fixed arguments. The command of the model is handed
  on as one argument and is not put together into a line of a shell
  on the machine of the worker.
- The image is a setting of the worker. The repository describes a
  first image with Git, Python and uv. The worker never has the
  runtime fetch an image. A missing image is an error.
- The calls of the container runtime stand in one module. Another
  runtime or a sandbox can take its place there.
- A worker says at its start whether it has a container runtime. A
  worker without one refuses `run_command` with words for the model.
- The time limit of a command stands inside the container. Ending
  the call of the runtime does not end the command.
- The worker stops reading the output of a command at a limit.
- The shell runs with the option `pipefail`. A pipe ends with the code
  of its last part that failed. A chain with `;` ends with the code of
  its last part, and the description of `run_command` says so.
- A pipe into `head` can end with the code 141, since `head` stops
  reading before the program in front of it is done.
- The worker that runs commands runs on Linux. The folder of working
  copies is on a Linux file system.
- The container takes the user of the worker. A worker that runs as
  root runs no commands.
- The runtime would hand its own settings for a proxy on to a
  container. They can hold a password. The worker replaces them
  with empty values.

## 7. The check before a command

### The course

1. **Rules.** A command that matches a rule of `refuse` is refused.
   A command that matches a rule of `allow` runs.
2. **Judge.** Every other command goes to a judging model. It answers
   with one of three verdicts: allow, refuse or unsure. It gives a
   reason.
3. **Person.** A command with the verdict unsure goes to a person.
   The agent waits, and its turn ends. The person allows or refuses
   it in the web interface.

- When the stage of the person is switched off, a command with the
  verdict unsure is refused.
- A refused command does not run. The agent gets the reason as the
  result of its call and can go on.
- A judge that fails or does not answer in the fixed form counts as
  unsure.

### The rules

- A rule of `refuse` is a pattern for the whole command. These rules
  come first.
- A command is cut at `|`, `||`, `&&` and `;`. It is allowed when
  every part fits a rule of `allow` on its own. The words `2>&1` at
  the end of a part are left out before that.
- A command with any other operator goes to the judge. These are `<`,
  `>`, parentheses, `$`, a backtick, a single `&` and a line break.
- An operator inside quotes or behind a backslash sends the command to
  the judge too. A cut there would take one command for two, and each
  half could fit a rule although the whole does harm.

### The judge

- The judge is a model with instructions and one tool. The tool
  reads a text file of the workplace, such as a script that the
  command runs. A long file comes in parts, and the judge can read
  five parts for one command. It got the tool on 2026-12-30.
- It answers in a fixed form, and code acts on the answer.
- It sees the command, the task of the agent, and the name, the
  description and the network setting of its type. It does not see
  the conversation or the instructions of the type.
- It gets 60 seconds for all of it, the reading included.
- The worker makes the request through the gateway. Its tokens are
  reported like those of the agent.
- The documentation of the framework calls such a check a filter and
  not a security boundary. The border is the container.

### Where a check is described

A check is a description file in the folder `config/checks`, written
like an agent type: a head of fields and a text.

| Field | Meaning |
|---|---|
| `name` | The name that an agent type refers to. |
| `description` | One sentence for a reader. |
| `allow` | Patterns of commands that run without the judge. |
| `refuse` | Patterns of commands that never run. |
| `judge` | The name of the model that judges. |
| `person` | Whether a person is asked when the judge is unsure. |

The text of the file is the instructions of the judge. A type that
names `run_command` names its check in the field `checks`. A type
that names the tool and no check is refused when the files are read.

The check is stored with an agent when the agent starts. A later
change of the file does not reach a running agent.

## 8. What an agent leaves behind

### Git in a copy

A command can write hooks and settings into the folder `.git` of its
copy. Git then runs them for whoever calls it there. So this rule
holds:

- Once a container was started for a copy, the worker runs no Git in
  that copy on its own machine. Every call of Git in the copy runs
  inside the container.
- In the copy of an agent above, Git runs in a container whenever
  the worker has a runtime. Another agent could start a container
  there at any moment.
- The worker notes the first start of a container beside the copy.
- A copy that never had a container was changed by the file tools
  alone. They refuse the folder `.git`. The worker may run Git there
  itself. So a worker without a container runtime can still store a
  branch.

### The branch

- An agent can commit in its copy with a command. The worker sets a
  name and an address for the commits of the copy. The address is on
  a domain reserved for examples.
- When an agent with a copy of its own ends, what is left uncommitted
  is committed. In a copy with a container this happens inside the
  container, with hooks and the watching of files switched off.
- An agent or a program can begin a repository in a folder of the
  copy. Git would store no file of that folder. The worker takes them
  in at the end, and a hook refuses a commit of the agent that would
  lack them. A second working tree of the copy stays out, since it
  holds the files of the project once more. This was added on
  2026-12-30.
- The branch leaves the container as one packed file on the output of
  a command. The worker takes it into the source from that file and
  has Git check every object. Nothing of the copy runs on the
  machine of the worker.
- A copy below a parent with a copy is made from such a packed file
  of the parent's container. Its branch goes back the same way and
  is taken inside the container of the parent.
- Nothing is pushed. A person looks at the branch in the source and
  decides what happens with it.

### Closing a copy

- Closing a copy means: store its branch, then remove the copy and
  its containers.
- The worker of the last turn closes the copy of an agent that
  finished, before it reports the end. So a parent finds the branch
  of a child when it gets the result.
- The result that the parent gets begins with the name of the
  branch of the child.
- An agent can end without a worker: it was stopped while it waited,
  its run was stopped, or it failed. So the server hands out a task
  to close the copy of every agent with a copy of its own that is at
  its end. A worker of the pool takes it. Such a task is no turn and
  asks no model. For an agent that finished, the task normally finds
  nothing to do.
- A worker tries three times to close a copy. Then the folder stays
  on the disk under a name that marks it, an event says so, and the
  copy above it can be closed.
- The branch is stored whatever the end was. Work that was begun is
  not lost.
- A copy is closed after the copies that were made from it.
- Closing a copy twice does no harm. A task to close a copy that a
  dead worker left is handed out again.

## 9. Agent types, checks and the example

New fields of an agent type:

| Field | Meaning |
|---|---|
| `working_copy` | `none`, `own` or `parent`. See section 4. |
| `network` | Whether a command of the agent has a network. |
| `checks` | The name of the check for its commands. |

The example set gets two types, one check and one workflow.

- `engineer`: works in a copy of its own, reads and changes files and
  runs commands. It spawns a reviewer.
- `change-reviewer`: works in the copy of its parent. It reads files
  and runs commands to look at the changes. It changes nothing by its
  instructions. No tool keeps it from that.
- The check `careful`: allows commands that only read, such as a
  status or a difference of Git, and a plain run of the tests of
  a Python project. It refuses commands that reach outside the
  copy by their words. A person is asked.
- The workflow `change-in-a-repository`: the engineer makes the
  change, runs the tests of the repository, commits and has the
  change reviewed once.

The dispatcher may spawn the engineer.

### The trial repository

- A script makes a small repository from scratch at a path it is
  given. The tests and a real run use it as the source.
- It is plain Python with the standard library alone, with a few
  tests. It needs no package and no network.
- It holds one small gap on purpose. The task of a run is to close
  it.

## 10. Events, requests, the API and the web interface

- An event says that a command was checked: the stage that decided,
  the verdict and the reason.
- An event says that a branch was stored: its name, the commit and
  the repository that took it.
- An event says that a copy could not be closed and where its folder
  stays.
- An agent that waits for a person has a reason for waiting of its
  own. The server stores the command and the reason of the judge
  with it.
- The API gets a route for the verdict of a person on a waiting
  command. The web interface shows the command and the reason, and
  has one button to allow and one to refuse.
- The server takes a verdict only while the agent waits, and only
  once for a command.
- The web interface writes out a character of a command that nobody
  sees or that turns the order of the others around.
- The task of a turn names the working copy of the agent and carries
  the check of its type. The worker reads no description file.
- The stream of tasks carries a second kind of task, to close a
  copy.
- The number of the contract rises.
- The run view shows for each agent whether it has a copy, and the
  branch once it is stored.

## 11. Known limits

- The workers of a pool run on one machine.
- A command can leave a process behind that runs on after the
  command ended. It lives until the container is removed.
- A command whose agent was stopped runs on in the container until
  its time limit or until the copy is closed. With one worker alone
  nobody closes the copy before the command ends.
- The web interface writes out hidden characters in the arguments of
  a call and in the reason of the judge. The result of a tool is
  shown as it came.
- A repository that reaches the network only through a proxy gets no
  network in a container.
- A container with a network probably reaches the local network of
  the machine. This was not tried.
- When a worker is lost before the verdict of the judge is stored,
  the judge is asked again and can decide otherwise.
- A tool call can run twice when a worker dies after the call and
  before its step is stored. A file is then written twice with the
  same content. A command runs twice.
- A command can leave a link in the copy that points outside. The
  file tools refuse such a link when they see it. Between the check
  and the access lies a short time.
- A command with a network can send what is in the copy to any host.
- The output of a command and the content of a file stand in events
  and steps. They can carry a secret.
- The judge reads a command that the model wrote, and scripts. A
  text in the repository can lead the model to a command that
  deceives the judge. A script can speak to the judge, load
  another one, or change after the judge has read it.
- A file that Git keeps outside the repository for its size is a
  placeholder in a copy.
- The first image holds the tools of one kind of project. A
  repository that needs others needs an image of its own.
- Without a network a command cannot fetch the packages of a
  project. An image has to bring them, or the type gets a network.

## 12. Choices of this design

Each point is a choice of this design. None is a decision of the
project.

1. A working copy is a clone and not a second working folder of the
   same repository. So a command in the container cannot reach the
   objects or the hooks of the source.
2. The type of an agent says where it works, with the three values
   of section 4.
3. A copy of its own below a parent with a copy is a clone of that
   copy, and its branch goes back there.
4. The file tools run in the worker and not in the container. So a
   worker without a container runtime can still change files.
5. No check stands before a file tool.
6. The network of a command is on or off for a type.
7. The check runs at the worker, before the command starts.
8. The judge is a model with a file of instructions and one tool that
   reads. It is no agent of the tree.
9. A check is a description file of its own, and a type refers to it
   by name.
10. A rule of `allow` holds for each part of a joined command. Any
    other operator of the shell sends the command to the judge.
11. A judge that fails counts as unsure, and unsure without a person
    counts as refused.
12. The verdict of a person goes to the server directly. No agent
    above is asked to allow a command of an agent below.
13. The worker stores the branch and has what is left committed.
14. The branch is stored whatever the end of the agent was.
15. The workers of a pool share one machine.
16. Every call of Git in a copy that had a container runs inside
    the container. A branch crosses the border as a packed file.
17. The server hands out a task to close the copy of every agent
    that owns one and is at its end.
18. The worker that runs commands runs on Linux. No code of the
    project knows the Linux of a Windows machine.

## 13. What the trial found

A trial without product code ran on 2026-12-29, on the machine of
development. These are its findings and what the design took from
them.

1. Git that the worker ran in a copy ran what a command had left
   there: a program named in the settings of the copy and three
   hooks, with the rights of the worker. Section 8 was rewritten for
   this. A commit inside the container with hooks switched off, and
   a branch that leaves as a packed file, ran nothing on the machine
   of the worker.
2. A copy below a parent that is made from a packed file, and its way
   back, were not tried in the trial. Both are built since, and
   tests of the worker package hold them.
3. The worker reaches the container runtime when it runs inside the
   Linux of the machine. The tests of the worker package passed
   there. The project needs a second environment for that.
4. A container started in 0.35 seconds. A command in a running
   container took 0.1 seconds, the removal 0.16.
5. A container without a network reached no name, no address and not
   its host. It could write the copy and the temporary folder alone.
   It had no capability, no socket and no variable of the worker.
6. Ending the call of the runtime did not end the command. A limit
   inside the container did, also for a command that ignores the
   signal.
7. A command wrote 300 MB of output in under a second.
8. A clone shares files with its origin unless it is told not to.
9. The framework ends a turn for a call that needs the word of a
   person. The request survives in the stored steps. A later turn
   goes on with the verdict. Every open call needs its verdict
   before the agent goes on.
10. The tests that need a container runtime are skipped without the
    variable `OFFICINA_CONTAINER_TESTS`. It names the image.

## 14. What the run against a real model showed

One run against a real model was made on 2026-12-29. It used the
trial repository and the cheapest Claude model. The task was to add a
function that the README of the repository describes, so that its
tests pass. The workflow for a change in a repository ran with three
agents: a dispatcher, an engineer with a copy of its own and a
reviewer in that copy.

The server stored this about the run:

1. The run finished at the first attempt, with one worker. Its events
   span 36 seconds. Both agents that waited went on because results
   had come. No turn was lost.
2. The agents made 10 requests to the model. The judge made 5.
   Together they used 43,117 tokens in and 5,000 out.
3. The engineer left one branch with one commit. The tests of the
   repository ended with one error in six before the change and
   passed after it. The reviewer ran them again and they passed.
4. All five commands went to the judge, and the judge allowed each.
   Four of them joined several commands with an operator of the
   shell, so no allow rule counted for them. The fifth ran the tests,
   which no allow rule of the example check named. Since 2026-12-29
   the check allows a plain run of the tests, and an allow rule
   counts for each part of a joined command.
5. No command was refused and none was unsure. The stage of the
   person and a refusal are proven with stand-ins only.
6. A joined command ended with exit code 0 although a test in it had
   failed. The last part of such a command decides the code. The
   engineer went by the output and changed the file.
7. No event says that a copy was kept.

Reported from the run and not checked a second time:

- The model gateway counted 0.0068 US dollars for the run.
- The main branch of the source repository did not change. No
  container was left.
- The larger model of the example was set to the cheapest model for
  this run. No agent asked the adviser.
