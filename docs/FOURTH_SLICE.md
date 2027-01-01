# The fourth slice

Written 2026-12-29. This file is the design of the fourth slice of
Officina. The slice was built on 2026-12-29.
[Section 15](#15-what-the-build-and-a-real-run-showed) says where
the build differs from the text before it. The third slice is
described in
[THIRD_SLICE.md](THIRD_SLICE.md). [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is the design for this slice. It is not a decision for the project.
[Section 11](#11-choices-of-this-design) lists the choices that this
design made on its own. [Section 12](#12-open-points) lists what is
open. [Section 14](#14-what-the-trial-found) says what a trial
found and what the design took from it.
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
- [14. What the trial found](#14-what-the-trial-found)
- [15. What the build and a real run showed](#15-what-the-build-and-a-real-run-showed)

## 1. What is decided

Decided on 2026-12-28:

- A central server receives what the agents report. It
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
- Where results that are not code are stored is a setting. The
  first two places are a disk and the server. Since 2027-01-01 every
  project keeps its files at the server, and there is no disk for
  them.
- For now the image of the sandbox does not get the tools of many
  languages.

No decision names a project at the server or work that spans
several runs. Both are ideas in [IDEAS.md](IDEAS.md), section 10.

Settled for this design on 2026-12-29, each for now:

- The level between project and run is called a thread.
- A run without a project stays possible. A decision of
  2026-12-29 replaces this: chats take the place of runs without a
  project. Until chats are built, the run without a project
  stays as it is.
- A thread does not get a branch with a lasting name in every
  repository. Whether it does depends on the repository and its
  guidelines.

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
  the server. A decision of 2026-12-29 changes this: a project can
  be archived, and the name of an archived project is free again.
  That is built.
- A project can name one repository. A project without one is
  possible. Its threads pass on text alone, and its agents get no
  tool for files.
- The name of a repository is one word. It is no path. The server
  does not learn where a repository lies.
- A worker is started with a folder of repositories. A folder below
  it with the name that a project gives is the repository of that
  project.
- A project can hold instructions. Every agent of a run in the
  project gets them, behind the instructions of its type. Their
  length has a limit.
- A project can name a branch that its threads start from. Without
  one they start from what is checked out in the repository when the
  first run of a thread begins.
- A project with a repository says how work reaches it. Section 6
  names the ways.
- A run without a project stays possible. It is one task and
  belongs to no thread. It works as today, on the folder that the
  worker was started on. A task that is to be followed by another
  one needs a thread, and a thread needs a project.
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
  Since 2027-01-01 it can be opened again, and it takes runs then.

### One run at a time

- The runs of a thread run one after another. A run that is entered
  while another one works waits.
- The server starts a waiting run when the run before it has
  finished. It does so in the same step in which it stores the end
  of that run, so the line survives a restart. When work of that run
  still lies in a copy, it waits for the step that closes the copy.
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
- An agent that waits for its children takes no text before their
  results are there. A message for it waits and goes in together
  with the results.
- An agent that waits for an answer or a verdict of a person gets
  the message together with that answer or verdict.
- On the page of a thread the message goes to the agent that is at
  work. That is the first agent, or the one found from it down
  along the calls that wait. With several at work the person picks
  one. On the page of a run a person picks the agent, and the page
  says when that agent waits.
- A message is handed over once. A stored step names the messages
  in it, and the server marks them as taken in the same step.
- A message that arrives when the agent has given its last answer
  is not taken. An event says so, and the page offers it as the
  next task of the thread.
- An agent at its end takes no message. The task then belongs at
  the end of the line.

### The branch of a thread

- How the work of a thread reaches a repository is a setting of
  the project. It follows from the guidelines of the repository.
  This design knows two ways. In the first a thread has a branch
  with a lasting name. In the second the branches of the runs
  stay alone, and the server remembers where the next run
  starts.
- The rest of this part describes the first way.
- A thread gets a branch only when a run of the thread changed
  files of the repository. A thread whose runs only read or
  answer has none.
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
- In a project whose threads get no lasting branch, a run starts at
  the branch that the last run of the thread stored.
- A branch that is gone fails the run with a reason that a person
  can read.
- The worker reports the commit at which a run started. The server
  stores it with the run.

### Agents that only read

- A run of a thread gets one copy for reading. It holds the files
  at the start of the run, without their history. No agent changes
  it.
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
  moved, also when it is checked out in a second work tree. An
  event says so.
- Two agents of one run that each leave a branch are such a case.
  The first one moves the branch of the thread. The second lies
  beside it. A person decides what happens with it.

## 8. What a run of a thread knows

- The first agent of a run gets more than its task. The server puts
  a record of the thread before it: the title of the thread, and
  each earlier run with its task, its state and the answer of its
  first agent.
- The record has a limit of characters. When it is too long, the
  oldest runs are left out first, and long tasks and answers are
  cut. The record says what was left out.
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

- The runs of a thread do not work side by side. A goal whose parts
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
- The name of a repository is the name of its folder in this
  slice. In principle the two are different things: the name
  that a project uses, and the place where the repository lies. A
  setting of the worker that maps a name to a place would part
  them. That is an idea and not part of this slice. Noted
  2026-12-29.
- A person who rewrites the branch of a thread keeps the next run
  from moving it forward. The work of that run then lies beside it.
- A message to an agent that waits for its children reaches it
  only with their results.
- A work tree of a person whose folder was deleted still holds its
  branch. The branch of a thread is not moved then, until the
  person tidies up.
- A thread passes on text and a branch. A file that belongs to no
  repository is not passed on, since nothing stores one yet.
- A thread cannot be removed, and a project cannot either.

## 11. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The word session is left to the context of one agent.
2. A thread is held together by its record. Where files of a
   repository change, its state is a branch there. No working copy
   lives longer than its agent. The other way is one copy that
   lives as long as the thread.
3. A project picks between two ways in which work reaches its
   repository. A third way is not in this design: work that goes
   straight onto the branch that the project names.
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
10. A thread and a project cannot be removed in this slice.

## 12. Open points

These are open. The slice is built without them where it can be.

1. Whether work can also go straight onto the branch that a project
   names, for a repository whose guidelines know no branches.
2. Whether a first form with runs one after another is enough for a
   larger goal, or whether an agent that splits a goal into tasks
   belongs to this slice.
3. How long the record of a thread may be.
4. Whether results that are files outside a repository belong to
   this slice: where a thread keeps them, how an agent makes one
   and how the next run gets them.
5. Whether the instructions of a project and the message to an
   agent that works belong to this slice.
6. Whether the order of the steps in
   [PROJECT_LEVEL.md](PROJECT_LEVEL.md) holds.

## 13. The picture beyond this slice

This slice is the base of a larger picture of a project.
[PROJECT_LEVEL.md](PROJECT_LEVEL.md) draws that picture, proposes an
order of four steps and says where the parts overlap. It is a
proposal as well.

## 14. What the trial found

A trial without product code ran on 2026-12-29. These are its
findings and what the design took from them.

1. A message can be added to the next request of an agent that
   works. It is stored as a step of its own, and a worker that is
   lost after it loses nothing.
2. An agent that waits for its children cannot take a text. The
   framework refuses a text while calls have no result. Section 6
   was changed for this: such a message waits for the results, and
   the page of a thread sends to the agent that is at work.
3. A clone can start at a branch and at a commit. A commit that no
   branch holds any more is not in a clone.
4. One step of Git in the source makes the branch of a thread, moves
   it forward only and refuses a branch that is in use. Nothing has
   changed after a refusal. Another step of Git moved a checked out
   branch under the person and is not used.
5. With the settings of the worker no hook and no program of the
   source ran, neither at a clone nor at a move.
6. A whole clone of the trial repository took 7 milliseconds. One of
   a repository with 5,000 files took half a second.
7. A clone that shares the objects of its source broke when the
   source dropped a commit, and it holds the path of the source. The
   copy for reading is a folder of files without history for this.
8. Not tried: whether a small model follows a message that stands
   behind the result of a tool.

## 15. What the build and a real run showed

The slice was built on 2026-12-29. Where this section and a section
before it differ, this section says what is built.

### What was settled while building

1. A worker asks the server before it makes a copy for a run. The
   first worker that asks begins the run.
2. A held line is strict. A run that is entered into it waits. The
   request that enters a run can let the line go on in the same
   step.
3. A waiting run that is taken out is stored as stopped. It does not
   hold the line.
4. A closed thread still gives its waiting runs their turn. Since
   2027-01-01 it can be opened again.
5. Only an agent that finished moves the branch of a thread or sets
   where the next run starts. The work of an agent that was stopped
   or failed stays in the branch of its own. The record names up to
   ten such branches.
6. The record leaves out a run that never began. The first run of a
   thread gets no record. Every line of the record is marked, so
   that a line of a model does not pass for the task.
7. The name of a project and a short form are small letters and
   digits in words joined by a hyphen, at most 60 characters. The
   name of a repository may also hold capitals, a dot and an
   underscore, at most 100 characters.
8. The name and the repository of a project cannot be changed after
   it was entered. The server refuses a name of a repository whose
   form is not valid. Whether a worker has a folder of that name
   shows when a run starts. The run then fails with that reason.
9. A message of a person has at most 8,000 characters. An agent that
   has not begun takes one as well. An agent in the API shows the
   messages that are on their way to it.
10. No fetch in a repository follows a submodule. Otherwise Git could
    contact another machine.
11. The list of runs can be asked for one project and for the runs
    without a project.

### Further known limits

- A project without a repository gives its types no tool for files
  and no command. The sixth slice changes that.
- A later run cannot take up the work of an agent that did not
  finish. Its copy holds the start of the run alone. A person can
  use the branch that the record names.
- When Git cannot make the branch of a thread at all, no event says
  so. The next run starts at the branch of the last run.
- A child that opens its files for reading just after its run ended
  can leave a folder behind.
- When a worker is lost between a stored step and its report, no
  event says that a message was taken. The message itself is not
  lost.
- The web interface shows an answer of a model as plain text, with
  the marks of its formatting.
- A person cannot pick the type of the first agent for a task in
  the web interface. The API does not list the types.
- A verdict on a command takes no reason.

### The run against a real model

One thread with two tasks ran on 2026-12-29 against the trial
repository, with the cheapest Claude model for every agent and for
the judge.

- Both runs finished. Each had three agents.
- The second run started at the commit that the first one left. The
  branch of the thread moved twice.
- A person wrote to the engineer of the second run while it worked
  and asked for a certain name of a test. The model took the message
  after the results of its first tools and followed it.
- The agents made 21 requests to the model, and 5 commands went to
  the judge. The server counted 87,624 tokens in and 8,806 out. The
  gateway counted about 0.013 dollars for it.
- No command needed a person. So the page of what waits for a person
  was not used in a real run.
