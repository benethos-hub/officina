# The tenth slice

Written 2026-12-29. This file is the design of the tenth slice of
agent-xt: the roles of a change in a repository. An architect says
what is built. An engineer cuts the work into packages. Agents below
it build the packages, and one agent brings their work together. It
is a proposal. Nothing of it is built. It builds on the start of a
child at the work of another agent, which is ordered.
[IDEAS.md](IDEAS.md) holds the ideas of the project, and
[CLAUDE.md](../CLAUDE.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 10](#10-choices-of-this-design) lists the choices that this
design made on its own. [Section 11](#11-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. The types](#5-the-types)
- [6. Who spawns whom](#6-who-spawns-whom)
- [7. Work packages](#7-work-packages)
- [8. Bringing the work together](#8-bringing-the-work-together)
- [9. What can go wrong](#9-what-can-go-wrong)
- [10. Choices of this design](#10-choices-of-this-design)
- [11. Open points](#11-open-points)

## 1. What is decided

Decided 2026-12-28:

- There is no fixed workflow. Workflows are stored as description
  files, one per kind of problem. A dispatching agent picks one and
  spawns the agents in stages.
- An integration agent merges the results of the workers.
- A small coding model that has a question asks a larger model first.
  A further question goes to the agent that spawned it, which holds
  more context.
- A level that cannot solve a problem hands it to the level above,
  together with the context or a part of it.

Decided 2026-12-29:

- Not every agent gets a copy or a branch of its own. Agents can
  share one, and some have none.
- For now an engineer works with Git on the command line.
- The agent that spawns names the agent whose work the child begins
  from.
- Runs against a real provider use the cheapest Claude model. The
  coordinator of a project is the exception.

Not decided. These are ideas in [IDEAS.md](IDEAS.md), and this
design builds on them:

- The table of roles. The architect says what is built and within
  which restrictions. The engineer says how.
- An engineer has agents below it that work side by side.
- A thread is not limited to one branch.
- Bringing branches together can mean a rebase and not a merge
  alone.

## 2. Where the system stands

- The folder `config` holds nine types: `dispatcher`, `engineer`,
  `change-reviewer`, `researcher`, `reader`, `reviewer`,
  `web-researcher`, `adviser` and `coordinator`.
- The workflow `change-in-a-repository` has one lead, the type
  `engineer`. It looks, changes, tests, commits and has the change
  reviewed once.
- The type `engineer` changes the files itself. It spawns a
  `change-reviewer` and nothing else. In the table of roles it is
  the worker and not the engineer.
- The dispatcher spawns the engineer. Its text says that one agent
  is the rule.
- An agent with a copy of its own leaves a branch. Nothing brings
  two branches together.
- No type says what is built, none cuts work packages and none
  brings work together.
- In one run of 2026-12-29 the dispatcher spawned a second engineer
  for the findings of a review. It did not get the work of the
  first one. The start of a child at the work of another agent is
  ordered for that.

## 3. What the slice does

- The type that changes files gets a name of its own. This design
  calls it `builder`. It is today's `engineer` with today's text.
- The type `engineer` gets the meaning of the table of roles. It
  reads the repository, cuts the task into work packages, spawns a
  builder for each, answers their questions and hands the result
  up. It changes no file.
- A type `architect` is new. It reads the repository and writes a
  design: the parts of the solution, what they offer each other,
  and restrictions that can be checked. It changes no file.
- A type `integrator` is new. It brings the branches of several
  builders into one and runs the tests on it.
- The folder `config` gets a second workflow for a larger change.
  Today's workflow stays for a small one, with the builder as its
  lead.
- The dispatcher picks between the two from the task.

## 4. What it leaves out

- The other roles of the table: product owner and knowledge keeper.
- A workflow file with fields for stages. A workflow stays a text.
- Types and workflows that live at the server and not in files.
- The remote. Pushing, a request to merge and protected branches
  belong to the [eighth slice](EIGHTH_SLICE.md).
- The memory of an agent. A builder learns what it needs from its
  task. The [seventh slice](SEVENTH_SLICE.md) can change that.
- A rebase. Section 8 says why.

## 5. The types

| Type | Tools | Spawns | Working copy | Model |
|---|---|---|---|---|
| `architect` | read a file, list a folder | `engineer`, `researcher`, `web-researcher` | a copy for reading | `sonnet` |
| `engineer` | read a file, list a folder | `builder`, `integrator`, `change-reviewer` | a copy for reading | `sonnet` |
| `builder` | as `engineer` today | none | its own | `default` |
| `integrator` | as `builder` | none | its own | `default` |

- The model is a name that the table of a worker resolves. In the
  development system all of these names lead to the cheapest
  Claude model.
- The architect and the engineer run no command. They read the
  repository and let a builder run what has to run.
- The builder no longer spawns the reviewer in the larger workflow.
  The engineer has the whole change reviewed, once, after it was
  brought together. In the small workflow the builder spawns the
  reviewer as today.
- A design of the architect is a text in its answer. The engineer
  gets it in its task. Section 11 names the other place.

## 6. Who spawns whom

A larger change, with a design:

```
dispatcher
  architect
    engineer
      builder, builder, builder
      integrator
      change-reviewer
```

A larger change that needs no design leaves the architect out. The
dispatcher spawns the engineer. A small change stays as today: the
dispatcher spawns a builder, and the builder a reviewer.

- A question goes to the agent that spawned the one who asks. So a
  builder asks the engineer, the engineer the architect, and the
  architect the level above it. That is why the architect spawns
  the engineer and the dispatcher does not spawn both in turn.
- The architect waits while the engineer works. It costs nothing in
  that time, and it holds the design when a question comes.
- The architect checks the result of the engineer against its
  restrictions before it answers.

## 7. Work packages

- A work package is the task of one builder. It says what to
  change, which files it is likely to touch, how it is known to be
  done and what it begins from.
- The engineer says the order. Packages that touch different files
  can run side by side. A package that needs another one begins
  from the work of that builder.
- The workflow names how many builders work at once. This design
  starts with three.
- A builder that cannot go on asks the engineer. The engineer
  answers, cuts the package anew or hands the question up.
- A finding of the review becomes a new package. Its builder begins
  from the state that was brought together. The builder of the
  first round has ended and is not started again.

## 8. Bringing the work together

- Packages in a chain need nothing. Each builder begins from the
  one before, so the last branch holds all of it.
- Packages side by side leave several branches from one start. The
  engineer spawns an integrator and names the builders whose work
  it brings together. Its copy begins from the first of them and
  holds the branches of the others.
- The integrator merges with Git on the command line, solves
  conflicts, runs the tests and commits. Its branch is the result.
- It merges and does not rebase. A merge keeps the commits of the
  builders under their names. A start that is held as a commit
  stays valid, and the page can still show who made which commit.
- A rebase belongs to the meeting with a remote, where a project
  can ask for a straight history. That is a matter of the eighth
  slice and of what follows it.
- The start of a child at the work of another agent takes one agent
  today. The integrator needs several. That is an addition to the
  field.

## 9. What can go wrong

- Two builders change the same lines. The integrator solves the
  conflict or says that it cannot. Then the engineer cuts one
  package that begins from the other.
- A builder fails. The engineer spawns another one for the package
  or reports the gap. It does not build the package itself.
- The design cannot be met. The engineer asks the architect and
  does not leave a restriction out on its own.
- A small change takes the larger workflow. It then costs several
  agents where one would do. The text of the dispatcher has to say
  when the larger one fits.
- The tree is four levels deep. Whether the server limits the depth
  or the number of agents of a run was not read for this design.
- A worker works on one task at a time. Several builders at once
  need a worker each. With two workers two builders run and the
  third waits.

## 10. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The type that changes files is named `builder`. The table of
   roles calls it worker. A worker is already the process that runs
   agents.
2. The architect spawns the engineer. Questions then rise along
   the tree without a rule of their own.
3. The architect and the engineer change no file and run no
   command.
4. A design is a text in an answer and not a file.
5. The engineer has the change reviewed, not each builder its own
   part.
6. Bringing together is the work of an agent in every case, also
   when Git reports no conflict. The tests decide whether the
   result is right.
7. The integrator merges and does not rebase.
8. Rework goes to a fresh builder.
9. Three builders at once.
10. Two workflows, and the dispatcher picks.

## 11. Open points

1. The names of the types, `builder` above all.
2. Which model each type gets once runs are not trials any more.
3. Whether a design is written into the repository as a file, so
   that it is versioned and a later run finds it.
4. Whether the dispatcher spawns the architect and the engineer in
   stages, and how a question of the engineer then reaches the
   architect.
5. Whether fixed code brings branches together when Git reports no
   conflict, and an agent only when it does.
6. Whether a project can ask for a rebase, and what then becomes of
   a start that is held as a commit.
7. Which branch counts as the result of a run when several agents
   left one. Today's rule was not read for this design.
8. Whether the engineer gets commands that only read, such as the
   history of Git. The eighth slice proposes checks in parts for
   that.
9. Whether builders can share one copy, and what keeps them from
   changing the same file at the same time.
10. How a person steps in: whether a person approves the design
    before the engineer starts, and the packages before a builder
    starts.
11. Whether the coordinator of a project hands a goal to an
    architect directly and the dispatcher falls away there.
