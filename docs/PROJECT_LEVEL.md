# The project level

Written 2026-12-29. This file draws the picture of a project in
Officina and proposes where its parts end. It is a proposal as a
whole and no decision. [Section 2](#2-a-possible-order) says which
parts are built.
[FOURTH_SLICE.md](FOURTH_SLICE.md) is the design of the first step
towards it. [IDEAS.md](IDEAS.md) holds the ideas of the project, and
[DECISIONS.md](DECISIONS.md) what is decided.

**Contents**

- [1. The picture](#1-the-picture)
- [2. A possible order](#2-a-possible-order)
- [3. Where the parts overlap](#3-where-the-parts-overlap)
- [4. Coordinator and dispatcher](#4-coordinator-and-dispatcher)
- [5. Record, memory and the points that rise](#5-record-memory-and-the-points-that-rise)
- [6. Instructions of a project, of a type and a skill](#6-instructions-of-a-project-of-a-type-and-a-skill)
- [7. Place for files, working copy and repository](#7-place-for-files-working-copy-and-repository)
- [8. Console and thread](#8-console-and-thread)
- [9. The ways a person and agents talk](#9-the-ways-a-person-and-agents-talk)
- [10. The line of a thread and the queue of tasks](#10-the-line-of-a-thread-and-the-queue-of-tasks)
- [11. Workflow, line and plan](#11-workflow-line-and-plan)
- [12. Settings of a type and of a project](#12-settings-of-a-type-and-of-a-project)
- [13. What stays open](#13-what-stays-open)

## 1. The picture

A project holds these parts in the end:

- Instructions for its agents, a memory and the skills its agents
  may use.
- A place for files: results and papers that belong to no
  repository.
- Context from outside: repositories, folders and links. Since
  2027-01-01 a project names no folder of a worker.
- A console of a coordinator. Everything in the project can be
  started there. The coordinator opens threads, gives them tasks and
  gathers what they leave.
- Threads. A thread works off its tasks. Each task is a run, and a
  run is a tree of agents as today.

The levels from top to bottom are project, thread, run and agent.

One thought holds the picture together. Every role in it is the
same building block: an agent of a type. A coordinator, a
dispatcher, an engineer and an adviser differ in what their type
gives them: the model, the tools, the place to work and the check.
What keeps order is code of the server and no agent: the line of a
thread, the record and the queue of tasks.

## 2. A possible order

1. Projects with instructions and a repository that is optional,
   threads with a record and a line of runs, and a message to an
   agent that works. This is the fourth slice. It is built.
2. The console of the coordinator: an agent with tools for threads,
   and the notice that wakes it when a thread has ended.
   This is the fifth slice, in [FIFTH_SLICE.md](FIFTH_SLICE.md). It
   is built.
3. The place for files, and folders and links as context. This is the
   sixth slice, in [SIXTH_SLICE.md](SIXTH_SLICE.md). It is built.
4. The memory and the skills of a project. This is the seventh
   slice, in [SEVENTH_SLICE.md](SEVENTH_SLICE.md). It is built.

## 3. Where the parts overlap

Nine groups of parts do similar things. Sections 4 to 12 take them
one by one. Each says what a part is for and proposes a border.

| Section | Parts | What they share |
|---|---|---|
| 4 | Coordinator, dispatcher | Both pick work and hand it out. |
| 5 | Record, memory, points that rise | All carry knowledge forward. |
| 6 | Instructions of a project, of a type, a skill | All tell an agent how to work. |
| 7 | Place for files, working copy, repository | All hold files. |
| 8 | Console, thread | Both are a conversation with an agent. |
| 9 | Question, verdict, message, task, console | All are ways to talk. |
| 10 | Line of a thread, queue of tasks | Both put work in an order. |
| 11 | Workflow, line of a thread, plan of the coordinator | All split work into steps. |
| 12 | Settings of a type, settings of a project | Both say what an agent may do. |

## 4. Coordinator and dispatcher

- The dispatcher works inside one run. It gets one task, picks a
  workflow, spawns agents and ends with the run. It knows the tree
  of its run and nothing beyond it.
- The coordinator works across runs. It lives as long as the console
  of its project. It knows the threads of the project and their
  records.

Proposed border:

- The coordinator says what is done and in which thread. The
  dispatcher says how one task is done.
- The coordinator reads the papers that hold the concepts of the
  project, and it keeps context files of its own. Every other
  work it hands on in a general form. This is an idea and no
  fixed rule.
- The coordinator spawns no agent. Its tools are for threads: open
  one, give it a task, read its state and its record, send a
  message into it, close it.
- The coordinator checks what a thread left and confirms it, or
  has a person confirm it. This is an idea as well.
- The dispatcher gets no tool for threads. A run does not reach
  into another run.
- A person can do by hand everything that the coordinator does. The
  console is a help and no gate.
- The coordinator is an agent type in the folder `config`, as the
  dispatcher is. No code is written for one role alone.

## 5. Record, memory and the points that rise

- The record of a thread is what its runs were asked and what they
  answered, in their order. The server builds it from what it
  stored. Nothing in it is judged.
- The points that rise are what an agent hands to the level above
  at its end. The agent picks them. The level above takes them in or
  drops them. This is decided.
- The memory of a project is what the project keeps beyond a thread.
  It is small, and each entry was taken in on purpose.

Proposed border:

- The record is the history of one thread. The memory is what holds
  for the whole project. The points that rise are the way from one
  to the other.
- No agent writes into a record. The record follows from the runs.
- A working agent does not write into the memory of the project. An
  entry gets there through the step that takes points in or drops
  them. The seventh slice gives that step to the coordinator. It
  asks a person in two cases.
- The next run of a thread reads the record of its thread and what
  the runs before it marked. The memory of the project is read by
  each agent whose type reads that far.
- The way up has three stretches. Inside a run the answer of a child
  goes to its parent, as today. At the end of a run the answer of
  the first agent goes into the record. At the end of a thread its
  points are offered to the memory.

## 6. Instructions of a project, of a type and a skill

- The instructions of a type say how a role works: an engineer, a
  reviewer. They are the same in every project.
- The instructions of a project say what holds in this project for
  every role: its conventions, its language, what is not touched.
- A skill says how one kind of task is done. It can bring files of
  its own.

Proposed border:

- A type is about the role, a project about the place, a skill about
  one procedure.
- The instructions of a type and of a project go to an agent with
  every turn. A skill is loaded when a task calls for it.
- The instructions of a project add to those of the type. They are
  text. What a tool may do, which check stands before a command and
  whether a command has a network are settings, and text does not
  change them.
- A file of guidelines inside a repository counts as information,
  like every other file. It becomes instructions when the project
  names it as such.

## 7. Place for files, working copy and repository

- A repository holds files under Git. It belongs to people. Work
  reaches it as a branch.
- A working copy is the workplace of an agent for the time of its
  work. It is removed at the end.
- The place for files holds results and papers that are to last and
  belong to no repository. Where it lies is a setting, with a disk
  and the server as the first places. This is decided. The
  thirteenth slice parts the files into attachments, which a person
  gave, and results, which agents saved. Since 2027-01-01 every
  project keeps its files at the server, and the place is no
  setting.

Proposed border:

- The parts differ in how long a file lives and in whether Git keeps
  its versions.
- A change to a file of a repository goes back there as a branch.
- Every other file that is to last goes to the place for files.
- Nothing that is to last stays in a working copy.
- An agent reaches the place for files through tools of its own, not
  through the tools for a working copy.

An agent that makes a document with a command needs a workplace, also
in a project without a repository. The sixth slice gives it one. A
working copy is only a part of a workplace, and it can be missing.

## 8. Console and thread

- A thread is a conversation about one aim. Its agents do the work.
- The console is a conversation about the project. Its agent hands
  work out.

Proposed border:

- The console holds no work of its own: no branch and no result.
  When a conversation there turns to one aim, that aim gets a
  thread.
- A project has one console.
- The console is built as a thread of a special kind, with the
  coordinator as its first agent. It uses the record, the line and
  the message of a thread. So one part serves both uses.
- The record of a console grows for as long as the project lives.
  The idea so far: it is shortened by the strategy for compacting
  that holds for every agent. The coordinator may get a memory of
  its own for what concerns the coordination. Since 2026-12-29 a
  console folds its conversation, as section 15 of
  [FIFTH_SLICE.md](FIFTH_SLICE.md) says. Since 2026-12-31 the history
  of an agent is compacted, see [NINTH_SLICE.md](NINTH_SLICE.md).

## 9. The ways a person and agents talk

| Way | Who starts it | Does it hold work up | What it is for |
|---|---|---|---|
| A question to the level above | An agent | It holds that agent | The agent lacks something. |
| A verdict on a command | The check | It holds one command | The judge was unsure. |
| A message to an agent that works | A person | No | To steer the run that works. |
| A task at the end of a line | A person or the coordinator | No | Work after the run that works. |
| The console | A person | No | To talk about the project. |

Proposed border:

- The ways differ in who starts them and in whether work waits.
- The list of what waits for a person holds the first two alone.
- Agents talk up and down the tree of their run. A run does not talk
  to another run. Threads reach each other through the coordinator.

## 10. The line of a thread and the queue of tasks

- The line of a thread is the order of its runs. It lies in the
  database of the server. A person sees it and changes it.
- The queue of tasks hands turns to workers. It lies in the
  messaging. No person sees it.

Proposed border:

- The line says when a run begins. The queue says which worker does
  a turn.
- A run that waits in a line has no task in the queue.

## 11. Workflow, line and plan

- A workflow lays out the stages inside one run. It is stored for a
  kind of problem, and the dispatcher picks it.
- The line of a thread holds tasks in an order. Each is a run.
- The plan of the coordinator says which threads a goal gets.

Proposed border:

- A workflow splits a task, a line splits an aim, a plan splits a
  goal.
- The steps of a workflow can run side by side, since one agent of
  the run brings them together. The runs of a line run one after
  another. The threads of a plan run side by side.

## 12. Settings of a type and of a project

- A type says which tools an agent has, which model it uses, where
  it works, which check stands before its commands and whether they
  have a network.
- A project could say such things as well: how work reaches its
  repository, which types it uses, how strict its check is.

Proposed border:

- A type says the most that a role may do. A project can narrow
  that for its runs. It cannot widen it.
- How work reaches a repository belongs to the project, since it
  follows from the guidelines of that repository.

## 13. What stays open

1. How a person takes part when points are taken into the memory
   of a project. The seventh slice has an answer for now.
2. What a workplace is in a project without a repository. The
   sixth slice has an answer for now.
3. What the strategy for compacting is. It is an open question of
   the project as a whole. Answered since by the ninth slice and by
   the fold of a console, both built by 2026-12-31.
4. Which settings a project may narrow.
5. Which files the coordinator may read and which it may write.
6. Whether the order in section 2 holds.
