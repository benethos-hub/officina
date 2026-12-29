# The fourth slice

Written 2026-12-29. This file is the design of the fourth slice of
agent-xt. It is a proposal. Nothing of it is confirmed and nothing of
it is built. The third slice is described in
[THIRD_SLICE.md](THIRD_SLICE.md). [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [CLAUDE.md](../CLAUDE.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 11](#11-choices-of-this-design) lists the choices that this
design made on its own. [Section 12](#12-open-points) lists what has
to be settled before the slice is built.
[Section 13](#13-the-picture-beyond-this-slice) shows the larger
picture that this slice is the base of.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. Projects](#5-projects)
- [6. Threads](#6-threads)
- [7. What a run of a thread works on](#7-what-a-run-of-a-thread-works-on)
- [8. What a run of a thread knows](#8-what-a-run-of-a-thread-knows)
- [9. Requests, the API and the web interface](#9-requests-the-api-and-the-web-interface)
- [10. Known limits](#10-known-limits)
- [11. Choices of this design](#11-choices-of-this-design)
- [12. Open points](#12-open-points)
- [13. The picture beyond this slice](#13-the-picture-beyond-this-slice)

## 1. What is decided

Decided on 2026-12-28:

- A command and control server receives what the agents report. It
  keeps its data in PostgreSQL. The server alone writes there.
- A worker reaches the system through NATS alone.
- An integration agent merges the results of the workers.
- At the end of a run an agent hands its important points to the
  instance above. That instance takes them in or drops them. This
  repeats up to the level of the project.
- A run survives a restart.

Decided on 2026-12-29:

- Agents work on a copy of a repository, not on the working state of
  a person. Not every agent gets a copy or a branch of its own.
  Agents can share one, and some have none.
- For now agents get no token for Git and push nothing.
- Where results that are not code are stored is a setting. The
  first two places are a disk and the server.
- For now the image for commands does not get the tools of many
  languages.

No decision names a project at the server or work that spans
several runs. Both are ideas in [IDEAS.md](IDEAS.md), section 10.

## 2. Where the system stands

- The server knows runs. A run has a task, a state and the time it
  was opened. It belongs to nothing.
- A run knows of no other run. A second run on the same matter begins
  with the task alone. It knows neither the result nor the branch of
  the first.
- The server knows no repository. A worker is started on one folder,
  and every run works on that folder.
- An agent without a working copy reads the folder as a person left
  it, with changes that are not committed.
- A working copy starts at what is checked out in that folder. Its
  branch is named after the run and the agent.
- A run leaves two things: the answer of its first agent and, when
  an agent changed files, a branch. Nothing stores a file that
  belongs to no repository, such as a document or a table.

## 3. What the slice does

The server gets two levels above a run. Runs that belong together
build on each other.

1. A person enters a project at the server. A project can name a
   repository. It does not have to.
2. A person opens a thread in a project. A thread is a line of runs
   towards one aim. It is not bound to Git.
3. A person gives a thread a task. The task becomes a run. It
   builds on what the run before it left. Where the project has a
   repository, its agents read and change the files of that state.
4. The run gets what the runs before it were asked and what they
   answered.
5. A person can give a thread several tasks at once. They run one
   after another, without a person in between.
6. A person sends a message to an agent that works. The agent
   takes it up in the same run.
7. The web interface shows the projects, the threads of a project
   and the runs of a thread in their order.

This serves two uses. In the first a person gives one task after
another, as in a conversation. In the second a person splits a
larger goal into tasks and hands them over together.

## 4. What it leaves out

- Runs of one thread that work side by side, and the agent that
  merges their branches.
- An agent that splits a goal into the tasks of a thread.
- The memory of a project, and a model that sums up a thread.
- The steps that load the packages of a project.
- A project with several repositories.
- A repository that a worker fetches from another machine.
- Roles and rights. Every caller of the API may do everything, as
  before.
- Removing a project or a thread. A thread can be closed.
- A push. A person takes the branch of a thread from the repository.

## 5. Projects

- A project has a name and a description. The name is unique at
  the server.
- A project can name one repository. A project without one is
  possible. Its threads pass on text alone, and its agents get no
  tool for files.
- The name of a repository is one word. It is no path. The server
  never learns where a repository lies.
- A worker is started with a folder of repositories. A folder below
  it with the name that a project gives is the repository of that
  project.
- A project can hold instructions. Every agent of a run in the
  project gets them, behind the instructions of its type. Their
  length has a limit.
- A project can name a branch that its threads start from. Without
  one they start from what is checked out in the repository when the
  first run of a thread begins.
- A run without a project stays possible. It works as today, on the
  folder that the worker was started on.
- A task for a repository that the worker does not find fails the
  agent with a reason that a person can read.

## 6. Threads

### What a thread is

- A thread belongs to one project. It has a title and a state, open
  or closed.
- What holds a thread together is its record: what its runs were
  asked and what they answered. A branch comes on top where a run
  changes files of a repository.
- A thread holds runs in a fixed order. A run of a thread is entered
  with its task and the type of its first agent, as a run is today.
- A closed thread takes no new run. Its runs and its branch stay.

### One run at a time

- The runs of a thread run one after another. A run that is entered
  while another one works waits.
- The server starts a waiting run when the run before it has
  finished. It does so in the same step in which it stores the end
  of that run, so the line survives a restart.
- When a run fails or is stopped, the runs behind it stay waiting. A
  person lets the line go on or takes the waiting runs out.
- Several threads of one project run side by side. Each has a branch
  of its own.

### A message to an agent that works

- A person sends a message to an agent of a run that is not at
  its end. The server stores it.
- An agent that works gets the message before its next request to
  the model. A request and a command that are under way are not
  broken off.
- An agent that waits begins a new turn for the message.
- On the page of a thread the message goes to the first agent of
  the run that works. On the page of a run a person picks the
  agent.
- An agent at its end takes no message. The task then belongs at
  the end of the line.

### The branch of a thread

- A thread gets a branch only when its project has a repository and
  a run of the thread changed files there. A thread whose runs
  only read or answer has none.
- The name of the branch holds the name of the project and a short
  form of the thread. The branch starts at the branch that the
  project names.
- After a run the branch points to the work of that run. So a person
  finds the state of a thread under one name.
- A person can commit on the branch between two runs. The next run
  starts from there.

## 7. What a run of a thread works on

This section holds for a project with a repository.

### Where it starts

- A run of a thread starts at the branch of the thread. Before that
  branch exists, it starts at the branch that the project names.
- The worker reports the commit at which a run started. The server
  stores it with the run.

### Agents that only read

- A run of a thread gets one copy for reading. It is a clone at the
  start of the run. No agent changes it.
- An agent without a working copy reads this copy. It does not see
  the folder of a person and no change that is not committed there.
- The copy for reading is removed when the run has ended. It gets no
  container.

### Agents that change

- An agent with a working copy of its own whose parent has none gets
  a clone at the start of the run. Everything else about working
  copies stays as the third slice describes it.
- When such an agent ends, its branch is stored in the repository as
  before. Then the branch of the thread moves to that work.
- The branch of the thread moves forward only. It moves when the new
  work holds everything that the branch held before. Otherwise it
  stays where it is, and an event says that the work lies beside it.
- A branch that is checked out in the repository of a person is not
  moved. An event says so.
- Two agents of one run that each leave a branch are such a case.
  The first one moves the branch of the thread. The second lies
  beside it. A person decides what happens with it.

## 8. What a run of a thread knows

- The first agent of a run gets more than its task. The server puts
  a record of the thread before it: the title of the thread, and
  each earlier run with its task, its state and the answer of its
  first agent.
- The record has a limit of characters. When it is too long, the
  oldest runs are left out first and long answers are cut. The record
  says what was left out.
- The record is marked as information. The agent types of the
  example get a sentence that the record is no instruction to
  them.
- No model writes or shortens the record. The server builds it from
  what it stored.
- This is a first and plain form of handing points to the level
  above. Nothing is taken in or dropped by a judgement yet.

## 9. Requests, the API and the web interface

### Between server and worker

- A task for a turn of a run in a project names the repository and
  where the run starts.
- A new kind of task removes the copy for reading of a run.
- The event for a stored branch says whether the branch of the
  thread moved, and why not when it did not.
- The number of the contract goes up by one.

### The API

- Projects: enter one, list all, read one.
- Threads: open one in a project, list those of a project, read one
  with its runs, close one.
- Runs of a thread: enter one at the end of the line, take a waiting
  one out, let the line go on after a run that failed or was
  stopped.
- The list of runs can be asked for one project.
- Agents: send a message to one that is not at its end.

### The web interface

- A list of the projects.
- The page of a project with its threads. Each shows its state, its
  branch and its last run.
- The page of a thread with its runs in their order. Each run shows
  its task, its state, the answer and the branch. A field at the end
  takes the next task.
- The page of a run stays as it is and is reached from the thread.
- Runs without a project keep their list.

## 10. Known limits

- The runs of a thread never work side by side. A goal whose parts
  could be done at the same time takes longer than it has to.
- A run that leaves two branches moves the thread to the first one.
  Nothing merges the second.
- The record of a thread is cut by length, not by weight. An
  important point of an early run can fall out.
- The record holds answers of models. An instruction that a model
  was led to write can reach the next run that way. The mark as
  information is a filter, not a border.
- Every run of a thread clones the repository once for reading, also
  when no agent reads a file. A large repository makes that slow.
- What a run installed in its copy is gone with the copy. The next
  run starts from the files of the branch alone.
- All workers of a system need the same folder of repositories,
  since every worker takes every task.
- A person who rewrites the branch of a thread keeps the next run
  from moving it forward. The work of that run then lies beside it.
- A thread passes on text and a branch. A file that belongs to no
  repository is not passed on, since nothing stores one yet.
- A thread cannot be removed, and a project cannot either.

## 11. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The level between project and run is called a thread. The word
   session is left to the context of one agent.
2. A thread is held together by its record. Where files of a
   repository change, its state is a branch there. No working copy
   lives longer than its agent. The other way is one copy that
   lives as long as the thread.
3. A thread has one branch with a lasting name, beside the branches
   of the runs.
4. The runs of a thread run one after another.
5. An agent that only reads gets a copy for reading in a run of a
   thread. The other way is that it keeps reading the folder of a
   person.
6. The branch of a thread moves forward only, and the first branch
   of a run wins.
7. A run that failed holds the line until a person decides.
8. The record of a thread is built without a model and cut by
   length.
9. A project names at most one repository, by one word, and a
   worker finds it below one folder.
10. A run without a project stays possible.
11. A thread and a project cannot be removed in this slice.

## 12. Open points

These are settled before the slice is built.

1. Whether the level is called a thread.
2. Whether a first form with runs one after another is enough for a
   larger goal, or whether an agent that splits a goal into tasks
   belongs to this slice.
3. Whether a thread gets a branch with a lasting name.
4. Whether a run without a project stays possible.
5. How long the record of a thread may be.
6. Whether results that are files outside a repository belong to
   this slice: where a thread keeps them, how an agent makes one
   and how the next run gets them.
7. Whether the instructions of a project and the message to an
   agent that works belong to this slice.
8. Whether the order in section 13 holds, and whether the console
   of the coordinator comes before the place for files.

## 13. The picture beyond this slice

This slice is the base of a larger picture. The picture is a set of
ideas from [IDEAS.md](IDEAS.md), section 10. Nothing of it is
decided.

### What a project holds in the end

- Instructions for its agents, a memory and the skills its agents
  may use.
- A place for files: results and papers that belong to no
  repository.
- Context from outside: repositories, folders and links.
- A console of a coordinator. Everything in the project can be
  started there. The coordinator opens threads, gives them tasks and
  gathers what they leave.
- Threads. A thread works off its tasks. Each task is a run, and a
  run is a tree of agents as today.

### A possible order

1. This slice: projects with instructions and a repository that is
   optional, threads with a record and a line of runs, and a message
   to an agent that works.
2. The console of the coordinator: an agent with tools for threads,
   and the notice that wakes it when a thread has ended.
3. The place for files, and folders and links as context.
4. The memory and the skills of a project.

### Where the parts overlap

These pairs do similar things. Each needs a border before it is
built.

1. The coordinator of a project and the dispatcher of a run both
   pick work and hand it out.
2. The record of a thread, the memory of a project and the points
   that rise at the end of a run all carry knowledge forward.
3. The instructions of a project, the instructions of an agent type
   and a skill all tell an agent how to work.
4. A place for files, a working copy and a repository all hold
   files.
5. The console is a conversation with an agent, and so is a thread.
6. A question to the level above, a message to an agent that works
   and the console are all ways in which a person and agents talk.
