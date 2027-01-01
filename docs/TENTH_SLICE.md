# The tenth slice

Written 2026-12-29, changed 2026-12-30. This file is the design of the
tenth slice of Officina: the roles of a change in a repository. An
architect says what is built. An engineer cuts the work into packages
when that helps. Agents below it build the packages side by side, and
one agent brings their work together. The slice is built.
[Section 11](#11-the-parts-and-their-order) says what the trials against
a real model showed. [IDEAS.md](IDEAS.md) holds the ideas of the
project, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is the design for this slice. It is not a decision for the project.
[Section 12](#12-choices-of-this-design) lists the choices that this
design made on its own. [Section 13](#13-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. The types](#5-the-types)
- [6. Three ways for a change](#6-three-ways-for-a-change)
- [7. The architect](#7-the-architect)
- [8. Work packages](#8-work-packages)
- [9. Bringing the packages together](#9-bringing-the-packages-together)
- [10. Known limits](#10-known-limits)
- [11. The parts and their order](#11-the-parts-and-their-order)
- [12. Choices of this design](#12-choices-of-this-design)
- [13. Open points](#13-open-points)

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

Decided 2026-12-29 and 2026-12-30:

- Not every agent gets a copy or a branch of its own. Agents can
  share one, and some have none.
- For now an engineer works with Git on the command line, the remote
  included.
- Text and small files of a project belong in a repository.
- Runs against a real provider use the cheapest Claude model. The
  coordinator of a project is the exception.
- A solved conflict is checked by a second agent that reads the code.
- For now the types of the architect, of the builder and of the agent
  that brings the packages together allow the network for their
  commands, as the engineer does. The architect works with the remote of
  a project as well. The risk is the same.
- An architect has its design built without waiting for a person. It
  stops after the design and waits when the person asks for a design
  first, or when the context shows that the person wants to approve it.

Directions given that are not decided:

- The architect says what is built and within which restrictions. The
  engineer says how.
- An engineer has agents below it that do parts of a change side by
  side when that is needed.
- The architect works with Git too, the remote included.

## 2. Where the system stands

This is the state before the slice.

- The type `engineer` changes the files itself. It works in a copy of
  its own and spawns a `change-reviewer`, which works in that copy.
- The dispatcher picks the engineer for a change. No type says what is
  built, and none cuts work into packages.
- The way down and back up is built. An agent that has a copy can
  spawn one that gets a copy of its own. The new copy begins with
  what the agent above has committed. At the end the work comes back
  into the copy above as a branch, and the agent above is told its
  name. A test shows it. No type in the folder `config` uses it.
- A branch that the agent above does not merge is lost, because its
  copy is removed at its end.
- The type `integrator` brings the result of a thread together with
  the start of the project. It works in a copy of its own, in a run of
  its own.
- An agent that spawns others gets the points that they marked, with
  their answers. It decides on each. The worker reminds it once
  before it ends, of points and of files that were not saved.
- A tree has at most four levels and 20 agents. Both are settings.
- A worker does one turn at a time.

## 3. What the slice does

1. The engineer can hand parts of a change to agents of a new type,
   `builder`. They work side by side, each in a copy of its own.
2. An integration agent brings their branches together in the copy of
   the engineer.
3. A new type, `architect`, writes a design for a larger change and
   hands it to an engineer.
4. No work gets lost when an agent forgets to merge a branch.
5. The dispatcher chooses between three ways for a change.

A small change goes as today.

## 4. What it leaves out

- The other roles of the table: product owner and knowledge keeper.
- A workflow file with fields for stages. A workflow stays a text.
- Types and workflows that live at the server and not in files.
- A rebase, a request to merge and protected branches. They belong to
  the work with a remote.
- Agents that change files in one shared copy at the same time.
- Several engineers side by side below one architect.

## 5. The types

| Type | Works in | Spawns | Changes files |
|---|---|---|---|
| `dispatcher` | nothing | the types of today, and `architect` | no |
| `architect`, new | its own copy | `engineer`, `researcher`, `web-researcher` | only its design |
| `engineer` | its own copy | `change-reviewer`, `builder`, `package-integrator` | yes |
| `builder`, new | its own copy, made from that of the engineer | none | yes |
| `package-integrator`, new | the copy of the engineer | none | yes |
| `change-reviewer` | the copy of the engineer | none | no |

- The type `engineer` keeps its name, its tools and its text. The text
  grows by the names of the agents below it.
- A `builder` has the tools of the engineer for files and commands. It
  has no remote, saves nothing to the project and spawns nobody.
- The `package-integrator` is a type of its own beside `integrator`.
  Where an agent works stands in the file of its type, and the two
  work in different places.
- All of these types use the model `default`.
- The architect, the engineer, the builder and the package-integrator
  read every level of the memory above them and mark points of their
  own. Their files name `memory: all`, since a type whose commands
  have a network reads nothing above it otherwise.
- The architect and the engineer spawn agents. So they have the tools
  that take in the points of the agents below them.
- The field `skills` of the three new types says the same as that of
  the engineer.

## 6. Three ways for a change

```
small            in parts                 with a design

dispatcher       dispatcher               dispatcher
  engineer         engineer                 architect
    reviewer         builder, builder         engineer
                     package-integrator         builder, builder
                     reviewer                   package-integrator
                                                reviewer
```

| Workflow | Lead | For what |
|---|---|---|
| `change-in-a-repository` | engineer | one change that belongs together, as today |
| `change-in-parts` | engineer | a change with large parts that can be built apart from each other |
| `change-with-a-design` | architect | a large change with several new areas that have to fit together, or one for which a person wants a design first |

- The dispatcher picks one from the task. When it is unsure, it takes
  the small one. When the task names a workflow, it takes that one.
- An engineer in the way with parts can still find that the parts hang
  together or are small, and then does the work alone.
- The third way uses all four levels of a tree. A builder can so spawn
  nobody and has no adviser. It asks the engineer.

## 7. The architect

It works in this order:

1. **Look.** It reads the repository and its history, and what the
   project knows. It can spawn a researcher for a question.
2. **Ask.** When the goal can be read in two ways, it asks the level
   above before it designs.
3. **Design.** It writes the parts and what each is for, what they
   offer each other, what stays as it is, the restrictions, and how
   each restriction can be checked.
4. **Hand on.** It spawns one engineer and gives it the whole task and
   the design. It stops here instead when the person asks for a design
   first or wants to approve it.
5. **Compare.** The branch of the engineer lies in its copy. It
   brings it in, looks at the change and goes through the
   restrictions. When one is not met, it spawns an engineer once
   more. The copy of that one begins with the work so far.
6. **Answer.** It says what was built, how each restriction was
   checked, and what stays open.

- The design becomes a file in the repository when the instructions of
  the project name a folder for designs. The architect then writes and
  commits it before the engineer begins. Every agent below finds it in
  its own copy. Otherwise the design is part of the task.
- An architect that stops after the design ends its run. The design is a
  file in any case then, and it lies in the branch of the thread, where a
  person can read it. The next task of the thread has it built or
  changed.
- That a person wants to approve a design can stand in the task, in its
  record, in the memory or in the instructions of the project.
- The architect changes no other file. Its text says so. Nothing holds
  it.
- What the design decided for later work the architect marks as
  points, before it spawns the engineer. So the agents below find
  them while they work, and the thread keeps them.
- It has Git, the remote and the network, as the engineer does. When the
  work is to be pushed, the architect does it at its end. It tells the
  engineer not to push, so that nothing leaves before the comparison.

## 8. Work packages

In the way with parts the engineer works in this order:

1. **Look.** It reads what the task is about and runs the tests once.
2. **Prepare.** What several parts need in common it writes itself: a
   function that others call, a new module, a dependency. It commits
   that. Each builder begins with this commit.
3. **Cut.** A package says what is built, which files belong to it,
   what it uses of the other packages and how it is known to be done.
   Two packages name no file in common where that is possible.
4. **Hand out.** It spawns at most three builders in one answer. A
   package that needs another one comes in the next round.
5. **Bring together,** as the next section says.
6. **Review.** One change-reviewer looks at the whole change. It gets
   the task and the restrictions of the design.
7. **Correct.** The engineer corrects what the review found, or cuts
   one more package for it.

- A builder that cannot go on asks the engineer. The engineer answers,
  cuts the package anew or hands the question up.
- A builder that fails leaves a gap. The engineer builds the package
  itself or spawns another builder. What the first one had so far lies
  in a branch, and its result names that.

## 9. Bringing the packages together

- The engineer spawns one package-integrator and names the branches.
  It works in the copy of the engineer, where the branches lie. It
  merges one after another, solves conflicts, runs the tests and
  commits.
- It merges and does not rebase. So the commits of the builders keep
  their names.
- The review that follows looks at the whole change. So a second agent
  has read every solved conflict.
- The branch of the engineer, or that of the architect above it, is
  the result of the run. The rule of today for the branch of a run
  stays.

**Nothing gets lost.** Three additions take care of it:

1. Before an agent with a copy ends, the worker looks for branches
   that came from below and that its last commit does not hold. It
   names them in the one reminder that an agent gets today for files
   and points.
2. What is still not merged at the end is stored beside the work, as a
   branch in the place that the copy came from. An event names it, and
   the page of the run shows it.
3. An agent that fails stores no work in its last turn. Neither does
   one that ends while a builder below it still waits for an answer.
   Their work comes out a moment later, when a worker closes the copy.
   The agent above and the next run of the thread go on after that.

## 10. Known limits

- An agent goes on when every call of its last answer has a result. A
  question of one builder so waits until the others have ended or ask
  too.
- Three builders at once need three free workers. With fewer of them
  the others wait. All workers of one pool run on one machine.
- More agents cost more tokens. The way with parts saves time only when
  the packages are large, as the trial in
  [section 11](#11-the-parts-and-their-order) says.
- Packages can fit each other in every line and still not work
  together. The tests and the review find that or do not.
- A small model can cut a change badly. The integration then costs
  more than the packages saved.
- The architect can forget a restriction. The review sees only those
  that it was given.
- The coordinator of a project does not wait for a copy to be closed.
  The notice that a run failed can reach it some seconds before the
  branch of that run is stored.
- When a copy cannot be closed, a worker tries it three times. The agent
  above waits for about a minute until then.

## 11. The parts and their order

Each part is of use without the ones behind it.

1. The additions so that nothing gets lost.
2. The type `builder`, the type `package-integrator` and the workflow
   `change-in-parts`.
3. A trial: the same task once with one engineer and once in parts,
   with the cheapest model. It compares the time, the tokens and what
   the review finds.
4. The type `architect` and the workflow `change-with-a-design`.
5. A second trial with a design.

Parts 2 and 4 are files in the folder `config`. The server needs no new
rule for them.

All parts are built, and both trials were made. Tests with a stand-in for
the model go the whole way in parts and the one over four levels.

**Part 3, tried on 2026-12-30.** One run of each way with Claude Haiku
5.5. The task was three new functions for a small service: season
tickets, how many cars there were in each hour, and an export. Both
results passed all 23 points of a hidden check.

| | One engineer | In parts |
|---|---|---|
| Time | 387 seconds | 398 seconds |
| Cost | 0.067 dollars | 0.098 dollars |
| Tokens that the models read, most of them from the cache | 1.65 million | 2.34 million |
| Tokens that they wrote | 51,000 | 72,000 |

- In parts, what all share took 83 seconds, the three builders 85 and
  the package-integrator 83. It solved three conflicts, all of them
  rightly. Nobody had to be asked about a merge.
- So by these numbers the way with parts saves time only when a package
  takes clearly longer than a minute and a half. It costs more in every
  case, since each builder reads the same files again.
- The engineer wrote three tasks that ended before the package of their
  builder. All three builders asked, and each had its package 14 seconds
  later.
- One run of each does not say how much the numbers vary.

**Part 5, tried on 2026-12-30.** One run of each way with Claude Haiku
5.5. A service for one car park had to serve several. That reached the
stored data, the requests, a report and four documents. A hidden check
had 32 points. Twelve of them follow from the documents of the
repository or from an old file, and the task does not mention them.

| | One engineer | With a design | A design, then the yes of a person and one engineer |
|---|---|---|---|
| Time | 404 seconds | 438 seconds | 85 and 329 seconds |
| Cost | 0.10 dollars | 0.09 dollars | 0.09 dollars |
| Tokens that the models read, most of them from the cache | 4.1 million | 2.2 million | 2.9 million |
| Tokens that they wrote | 66,000 | 67,000 | 75,000 |
| Points of the hidden check | 31 of 32 | 31 of 32 | 31 of 32 |

- The same point was missing in all three. So the design made nothing
  better here. It cost nothing either. With it the engineer needed 26
  and 36 requests to its model, and 57 without.
- This task could show little. The engineer alone read every document by
  itself, so only one point was left to win.
- The way does what it says. The design was committed first, and the
  engineer read it before anything else. It held six of the eight
  restrictions that were looked for. At the end the architect said for
  each restriction of the design how it was checked.
- The third column began as the run with a design. Its task said that a
  design comes first. The architect ended after it and waited for a yes,
  which its workflow did not provide for. The next task of the thread
  agreed to the design. The dispatcher gave it to one engineer and named
  the file.
- What follows from which result was written down before the runs. By
  that the line of the dispatcher for the architect became narrower. One
  new kind of thing in a program is a task for one engineer.
- Here too there was one run of each.

## 12. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The engineer keeps a copy and can work alone. The version of
   2026-12-29 took its copy and its tools away and gave today's
   engineer another name. That would have needed new rules at the
   server and a new name for what works today.
2. The architect has a copy. Without one it could neither read the
   history nor look at the result. The price is one more merge.
3. The architect spawns the engineer. Questions so rise along the tree
   without a rule of their own.
4. An agent brings the packages together in every case, also when Git
   sees no conflict. That follows the decision on the integration
   agent.
5. The whole change is reviewed once, and not each package.
6. At most three builders at once.
7. The dispatcher picks among three workflows, and the small one is
   the rule.
8. The name `builder`. A worker is already the process that runs
   agents.

These came while it was built:

9. A builder installs the packages that the repository names. It asks
   for a new one, since that changes files that all builders share.
10. The work of an agent is stored first, and the branches from below
    after it. So a branch that cannot be stored holds back nothing
    else.
11. The reminder names the branch of an agent that failed as well. The
    agent above merges it or says in its answer why it stays out.
12. No rule of the check lets the merges of the package-integrator
    pass, so the judge looks at each one. A rule for them would let
    more pass than today.
13. Every agent that gets a task can read the files of the project that
    the task names. That holds for the reviewer, the builder and the
    package-integrator.
14. The architect names the way in which the engineer builds: in parts
    when they are large and can be built apart, or else as one change.
15. What the comparison with the design finds is built once more by a
    second engineer. After that the architect answers with what is
    still open.
16. Only large parts are built side by side, and the task of a builder
    begins with its own package. Both follow from the trial.
17. An agent without a known branch is waited for, also when it changed
    nothing. The server cannot tell that from work that is still to
    come. It costs the moment that a worker needs to close a copy.
18. An architect that waits for a person ends its run. The other way is a
    question to the level above. The design would then lie in an open
    copy, and the person could not read the file.
19. The architect gets the large changes with several new areas, and
    those for which a design is wanted. That it gets no smaller ones
    follows from the trial.

## 13. Open points

1. Whether the engineer merges by itself when Git sees no conflict.
   That saves one agent in most cases. The decision on the integration
   agent speaks against it.
2. Which model the architect gets. The decision names the cheapest one
   for all but the coordinator.
3. Whether the coordinator hands a goal to an architect directly, so
   that the dispatcher falls away there.
4. Whether a project can ask for a straight history, and what then
   becomes of a start that is held as a commit.
