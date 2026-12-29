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

Decided on 2026-12-29:

- Skills follow the format of Agent Skills.
- A shell command of an agent runs in a container. Before it runs,
  it passes fixed rules, then a judge, then a person when the
  judge is unsure.

Settled for this design on 2026-12-29, each for now:

- The coordinator decides in most cases what enters the memory of
  a project. A person decides seldom.
- The agents of one run read the points of each other at once. Each
  agent has a part of its own, so that no agent writes over what
  another one marked.

The ideas on the memory are in [IDEAS.md](IDEAS.md), section 8. One
of them shaped this design and is no fixed rule: a point from below
is data and no instruction.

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
   The coordinator decides which to take in and asks a person when
   it is unsure.
6. Every agent of the project reads the memory: a short part with
   each task, the rest through a tool.
7. A skill is a folder in the format of Agent Skills. An agent gets
   the list of the skills it may use and loads one when its task
   calls for it. A skill can bring programs.

## 4. What it leaves out

- A memory above the projects, and levels below a run.
- A search by meaning. The search of this slice is by words.
- A model that checks a point before it is read.
- A skill that widens what an agent may do.
- A skill that is fetched from another machine.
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

- The agents of one run read the points of that run with a tool,
  as soon as they are marked. So an agent learns what another
  branch of its tree found.
- Each agent has a part of its own in this memory. It adds points
  there, and it can change or take back a point of its own. No
  tool changes a point of another agent.
- A point that was changed keeps its earlier wording at the
  server.
- The points of others are shown with the agent that marked them
  and are marked as information.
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
  takes each one in or drops it, with a reason. It also marks an
  entry of the memory as out of date when a new point replaces it.
- When the coordinator is unsure about a point, it asks a person.
  The question shows in the console and in the list of what waits
  for a person.
- A project can say that a person decides on every point. The
  fifth slice proposes modes for that, and this matter is one of
  them.
- Every decision shows in the web interface with its reason. A
  person can undo it.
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

The specification of Agent Skills was read on 2026-12-29. Its
address is in [IDEAS.md](IDEAS.md), section 17.

- A skill is a folder. It holds a file `SKILL.md` with a head and
  the instructions as text. The head names the skill and describes
  what it does and when to use it.
- The name has at most 64 characters: small letters, digits and
  hyphens. It is the name of the folder. The description has at
  most 1024 characters.
- A skill can hold more: a folder `scripts` with programs, a folder
  `references` with texts and a folder `assets` with templates and
  data.
- The skills of agent-xt lie in a folder of the folder `config`. A
  skill that was written for another agent system can be put
  there as it is.
- A person puts a skill there. Its text counts as instructions, as
  the text of a type does.
- The server reads the skills and refuses one whose head breaks the
  format.

### Who may use which

- A type names the skills its agents may use, or says that it may
  use all.
- A project names the skills that are on for it. An agent may use
  what both allow. So a project narrows what a type may do and does
  not widen it.

### How an agent loads one

The format names three stages, and this design follows them.

- An agent gets the list of its skills with its task: the name and
  the description of each. It does not get their text.
- A tool loads a skill. It returns the instructions. Another tool
  reads a file of the skill.
- A skill that was loaded stays in the stored steps of the agent, so
  a later turn has it without loading it again.
- The web interface shows in the timeline which skill an agent
  loaded.

### The programs of a skill

- A program of a skill runs as a command of the agent, in the
  container of its workplace. So it passes the check before a
  command and has no network, as every command.
- When an agent with a workplace loads a skill, the files of the
  skill are copied into a folder of the workplace. The worker gets
  them from the server. A container still sees one folder from
  outside.
- An agent without the tool for commands reads a program of a
  skill and cannot run it.
- A program runs with what the image for commands holds. The head
  of a skill can say what it needs. The agent gets that sentence
  with the instructions. Nothing is installed for a skill.
- The head of a skill can name tools that are allowed in advance.
  The specification marks that field as experimental. This design
  does not act on it. A skill does not widen what an agent may do.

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
- The coordinator decides on most points, and it is a model. A
  point that was led astray and convinces it reaches every agent of
  the project. A person sees each entry with its origin and can
  block it.
- A skill from elsewhere brings instructions and programs that
  nobody of this project wrote. The check before a command and the
  container hold for its programs. Nothing checks its text.
- A program of a skill that needs a tool the image does not hold
  fails.
- An agent names the points it hands on. What it does not name is
  not seen by the level above.
- A skill can do what the tools of its agent can do, and no more.

## 11. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. A point is marked with a tool while an agent works, not written
   into its answer.
2. The memory of a tree is the set of points of its run, and the
   agents of the run read it at once.
3. An agent names what it hands on. Everything else is dropped and
   stays stored.
4. An agent can change and take back a point of its own. The
   earlier wording stays stored.
5. Pinned entries go to every agent. All others are found with a
   tool.
6. The search is by words.
7. An entry does not turn into an instruction by itself.
8. The files of a skill are copied into the workplace, and a
   program of a skill runs as a command.
9. An agent may use the skills that its type and its project both
   allow.
10. There are five kinds of points.
11. The field of a skill that allows tools in advance is not acted
    on.

## 12. Open points

1. What makes a coordinator unsure about a point, so that it asks
   a person.
2. Whether the five kinds of points are the right ones.
3. Whether a search by meaning belongs to this slice.
4. What a skill may ask of the image for commands, and who adds
   that to the image.
