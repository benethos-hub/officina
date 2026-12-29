# The seventh slice

Written 2026-12-29. This file is the design of the seventh slice of
agent-xt: the memory and the skills of a project. It is a proposal.
Nothing of it is built. It follows the slices in
[FOURTH_SLICE.md](FOURTH_SLICE.md), [FIFTH_SLICE.md](FIFTH_SLICE.md)
and [SIXTH_SLICE.md](SIXTH_SLICE.md).
[PROJECT_LEVEL.md](PROJECT_LEVEL.md) draws the picture that they
belong to. [IDEAS.md](IDEAS.md) holds the ideas of the project, and
[CLAUDE.md](../CLAUDE.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 11](#11-choices-of-this-design) lists the choices that this
design made on its own. [Section 12](#12-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. Points](#5-points)
- [6. The way up](#6-the-way-up)
- [7. The memory of a project](#7-the-memory-of-a-project)
- [8. Keeping the memory secure](#8-keeping-the-memory-secure)
- [9. Skills](#9-skills)
- [10. Known limits](#10-known-limits)
- [11. Choices of this design](#11-choices-of-this-design)
- [12. Open points](#12-open-points)

## 1. What is decided

Decided on 2026-12-28:

- The agents of one tree share a memory. This memory must be secure.
- At the end of a run an agent hands its important points to the
  instance above. That instance takes them in or drops them. This
  repeats up to the level of the project.
- Agents can use models, MCP servers and skills.
- Embedding models are used where they help.
- A worker reaches the system through NATS alone. The server alone
  writes to PostgreSQL.

The ideas on the memory are in [IDEAS.md](IDEAS.md), section 8. Two
ideas shaped this design and are no fixed rule:

- The coordinator or a role of its own takes points into the memory
  of a project, and a person takes part in that.
- A point from below is data and no instruction.

## 2. Where the system stands

- An agent hands one thing to its parent: the text of its answer.
- A run of a thread gets the record of its thread. Nothing reaches
  another thread of the project.
- A project has instructions that a person writes. Nothing that an
  agent learned gets into them.
- An agent gets the instructions of its type and of its project. It
  cannot load a procedure for one kind of task.
- The framework comes with a package of ready parts. One of them is
  a memory with a store on PostgreSQL. Its documentation says that
  its separation by namespace is no system of rights and that its
  search is plain text. Whether the package holds a part for skills
  was not read for this design.

## 3. What the slice does

1. An agent marks a point as important while it works. A point has a
   kind, a text, a reason and its evidence.
2. The agents of one run see the points of their run. This is the
   memory that a tree shares.
3. At its end an agent hands its points to its parent with its
   answer. The parent hands on the ones it takes in.
4. The points of the first agent are the points of the run. They are
   kept with the thread.
5. The points of a thread are offered to the memory of the project.
   The coordinator proposes which to take in, and a person decides.
6. Every agent of the project reads the memory: a short part with
   each task, the rest through a tool.
7. A skill is a procedure in a folder. An agent gets the list of the
   skills it may use and loads one when its task calls for it.

## 4. What it leaves out

- A memory above the projects, and levels below a run.
- A search by meaning. The search of this slice is by words.
- A model that checks a point before it is read.
- A skill that brings a program to run.
- MCP servers.
- A role of its own that keeps the memory. The coordinator does that
  step.
- A memory that is filled when the context of an agent is shortened.

## 5. Points

- A point is a record, not free text. It has a kind, a text of a few
  sentences, a reason and its evidence: the file, the commit or the
  run that it rests on.
- The kinds in this design are a decision, a fact, a convention, a
  warning and an open question.
- An agent marks a point with a tool. The server stores it with the
  agent, the run and the time.
- A point has a limit of characters, and an agent has a limit of
  points for each turn.
- A text that has the form of a password, a token or a key is
  refused.

### The memory of a tree

- The agents of one run read the points of that run with a tool. So
  an agent learns what another branch of its tree found.
- They are shown as points of other agents and marked as
  information.
- No agent of another run reads them at this stage.

## 6. The way up

1. **From a child to its parent.** The answer of a child carries its
   points. The parent sees them beside the answer.
2. **From an agent to the next level.** At its end an agent names the
   points that it hands on: its own and those of its children that
   it takes in. What it does not name is dropped. A dropped point
   stays stored and is marked as dropped.
3. **From a run to its thread.** The points that the first agent
   hands on are the points of the run. They are kept with the thread
   and show on its page.
4. **From a thread to the project.** They are offered to the memory
   of the project, as the next section says.

The next run of a thread gets the points of its thread with the
record. They have a limit of their own.

## 7. The memory of a project

### What an entry is

- An entry is a point that was taken in. It keeps its kind, its
  text, its reason, its evidence and its origin.
- An entry has a state: offered, taken in, dropped or blocked.
- A person can pin an entry. Pinned entries go to every agent of the
  project with its task, up to a limit of characters.

### How a point gets in

- When a thread comes to rest, its points that were not offered yet
  are offered to the project.
- The coordinator gets them with the notice of that thread. It
  proposes for each one to take it in or to drop it, with a reason.
  It also says when an entry of the memory is out of date by a new
  point.
- A person decides. The proposals show in the console and in the
  list of what waits for a person.
- A project can say that the coordinator decides by itself and asks
  a person when it is unsure. At the start a person decides.
- A person can also write an entry by hand, change one and block
  one.

### How an agent reads it

- Every agent of the project gets the pinned entries with its task.
- A tool searches the entries that were taken in, by words, and
  returns the ones that fit. Another tool lists them by kind.
- A type names these tools, as every tool. The types of the example
  get them.
- An entry is shown with its kind and its origin and is marked as
  information.

### Memory and instructions

- The memory holds what was found. The instructions of a project
  hold what a person demands. An entry does not turn into an
  instruction by itself. A person can copy one there.

## 8. Keeping the memory secure

- A working agent does not write into the memory of a project. An
  entry gets there through the step of section 7 alone.
- A point is a record with a kind and a limit. Long free text, which
  can hide an instruction, has no place in it.
- A point and an entry are marked as information wherever an agent
  reads them.
- Every entry shows where it came from. A person can block it. A
  blocked entry reaches no agent.
- A worker reaches points and entries through the server.
- The search returns a limited number of entries with a limit of
  characters.

## 9. Skills

### What a skill is

- A skill is a folder in the folder `config`. It holds one file with
  a name, a description and the procedure as text. It can hold more
  files of text that the procedure names.
- A skill is written by the people who keep the configuration. Its
  text counts as instructions, as the text of a type does.
- A skill brings no program in this slice.

### Who may use which

- A type names the skills its agents may use, or says that it may
  use all.
- A project names the skills that are on for it. An agent may use
  what both allow. So a project narrows what a type may do and does
  not widen it.

### How an agent loads one

- An agent gets the list of its skills with its task: the name and
  the description of each. It does not get their text.
- A tool loads a skill. It returns the procedure. Another tool reads
  a file of the skill.
- A skill that was loaded stays in the stored steps of the agent, so
  a later turn has it without loading it again.
- The web interface shows in the timeline which skill an agent
  loaded.

## 10. Known limits

- A point is marked as information. A model can follow it all the
  same. The record with a kind and a limit makes that harder and
  does not prevent it.
- The agents of one run read the points of each other at once, before
  anyone looked at them. A worker that was led astray can so reach
  its tree.
- The check for the form of a secret works by patterns. It misses a
  secret that has another form.
- The search is by words. It misses an entry that says the same in
  other words.
- A person decides on every point at the start. A project with many
  threads makes that a lot of work.
- An agent names the points it hands on. What it does not name is
  not seen by the level above.
- A skill is text. What it can do is what the tools of the agent
  can do.

## 11. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. A point is marked with a tool while an agent works, not written
   into its answer.
2. The memory of a tree is the set of points of its run, and the
   agents of the run read it at once.
3. An agent names what it hands on. Everything else is dropped and
   stays stored.
4. The coordinator proposes and a person decides on what enters the
   memory of a project.
5. Pinned entries go to every agent. All others are found with a
   tool.
6. The search is by words.
7. An entry does not turn into an instruction by itself.
8. A skill is text and brings no program.
9. An agent may use the skills that its type and its project both
   allow.
10. There are five kinds of points.

## 12. Open points

1. Whether a person decides on every point, or the coordinator does
   and asks a person when it is unsure.
2. Whether the agents of a run are to read the points of each other
   before the run has ended.
3. Whether a skill is to bring a program. That needs a place where
   it runs and ties in with what the image for commands holds.
4. Whether the five kinds of points are the right ones.
5. Whether a search by meaning belongs to this slice.
