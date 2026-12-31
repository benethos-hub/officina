# The fourteenth slice

Written 2026-12-30. This file is the design of the fourteenth slice of
Officina: the roles beside a change in a repository. A writer makes
documents, tables, charts and plans. A product owner writes down what
is needed and compares the result with it. A keeper reads through the
memory of a project and offers what should change there. A release
becomes a way that the engineer goes, and advice from other models gets
a form. It began as a proposal and is built.
[Section 14](#14-the-parts-and-their-order) says what its runs
showed. The
roles of the change itself are in [TENTH_SLICE.md](TENTH_SLICE.md).
[IDEAS.md](IDEAS.md) holds the ideas of the project, and
[DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 15](#15-choices-of-this-design) lists the choices that this
design made on its own. [Section 16](#16-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. The types](#5-the-types)
- [6. The ways](#6-the-ways)
- [7. The writer](#7-the-writer)
- [8. The product owner](#8-the-product-owner)
- [9. The keeper of the memory](#9-the-keeper-of-the-memory)
- [10. Advisers](#10-advisers)
- [11. A release](#11-a-release)
- [12. What the other agents have to know](#12-what-the-other-agents-have-to-know)
- [13. Known limits](#13-known-limits)
- [14. The parts and their order](#14-the-parts-and-their-order)
- [15. Choices of this design](#15-choices-of-this-design)
- [16. Open points](#16-open-points)

## 1. What is decided

Decided 2026-12-28:

- There is no fixed workflow. Workflows are stored as description
  files, one per kind of problem. A dispatching agent picks one and
  spawns the agents in stages.
- A small coding model that has a question asks a larger model first.
  A further question goes to the agent that spawned it, which holds
  more context.
- The agents of one tree share a memory. This memory must be secure.
- At the end of a run an agent hands its important points to the
  instance above. That instance takes them in or drops them. This
  repeats up to the level of the project.

Decided 2026-12-29:

- For now an agent does not report use cases nobody thought of. What
  rises is a question, to the level above or to the models it
  consults.
- A shell command has no access to the network, unless the type of its
  agent allows it.
- Runs against a real provider use the cheapest Claude model. The
  coordinator of a project is the exception.
- For now nothing limits which code goes to which model provider.
- Text and small files of a project belong in a repository. Large
  files that are no text belong in the files of the project.
- The image of the sandbox gets libraries that make documents, tables
  and charts.

Decided 2026-12-30:

- An agent reads and changes the results of a project, the files that
  agents saved. The coordinator saves and changes files too.
- The agent that leads the review of a repository is a second
  exception from the cheapest Claude model. Trials are to stay cheap.
- The coordinator asks a person about a point of the memory in two
  cases. The point speaks against an entry or against the
  instructions of the project. Or it binds all later work and came
  from an agent. This was settled for the seventh slice, for now.
- The architect and the engineer may ask the adviser, which uses
  Claude Sonnet 5.6. No number of its own limits how often. The limits
  of a run hold.
- The coordinator corrects an entry of the memory by itself when a file
  of the repository shows that it is wrong.

Directions given that are not decided:

- The work of the agents goes beyond code. Project plans, documents,
  tables and charts belong to it.
- A role on the level of a product owner is wanted when it does not do
  the work of the architect. New use cases come in through it.
- A role keeps the knowledge of a project current and passes on what is
  new. A model could also tidy up the memory.
- An agent puts an abstract problem to several models and then decides
  by itself.
- Who makes a release, and where, has no answer yet.

## 2. Where the system stands

This is the state before the slice.

- The engineer makes documents today. A long part of its text is about
  Git and does not fit there. Its commands reach the network, which a
  document does not need. In a project without a repository the same
  type does this work.
- The coordinator writes into a task how one sees that it is done. It
  reads the papers and the files of the project, and no code. No agent
  finds out first what is needed and writes it down.
- A change-reviewer reads a commit with the task that the engineer gives
  it. Nobody compares the work of a whole thread with what was wanted at
  the beginning.
- The memory of a project grows with every thread. The coordinator
  decides on each new point. Nobody reads the old entries against each
  other or against the repository.
- A point can name one entry that it corrects. The name stays with the
  point on its way up. When the coordinator takes the point in, that
  entry is out of date. In the same call the coordinator can name one
  more entry whose place the point takes. So this design needs no new
  rule at the server for the memory.
- The type `adviser` answers a question with a larger model. No type
  may spawn it, and a test holds that. The reason is the cost, as the
  README of the folder `config` said then. So a small model that has a
  question cannot ask a larger one in the example.
- The first agent of a run is the dispatcher. A request to the API can
  name another type. The tools of the coordinator and the web interface
  name none.
- A type can have a workplace whose work does not count. Nothing of it
  reaches a branch. The agents of a review work in one.
- Nothing prepares a release.

## 3. What the slice does

| Matter | What it becomes |
|---|---|
| Documents, tables, charts and plans | a new type, `writer` |
| What is needed, and whether a result holds it | a new type, `product-owner` |
| The memory of a project | a new type, `memory-keeper` |
| Advice from other models | the type `adviser`, which exists. A second one beside it is open. |
| A release | a workflow that the engineer leads |

1. The engineer is left with the repository. Files for a person come from
   the writer.
2. A goal can begin with a file that says what is needed and how one sees
   that it is done. The result is compared with that file.
3. The memory of a project is looked through when a person asks for it.
   The coordinator decides on it as before.
4. The dispatcher and the coordinator learn when to take which way.

None of the three new types changes a repository, and none has a
network. A small change goes as today.

## 4. What it leaves out

A type is worth it when it may do something else than the ones there
are, or when the text of another one gets shorter by it. These did not
pass, or they cannot be built yet.

| Left out | Why |
|---|---|
| A project manager | The coordinator is that. It holds the goals and the threads, and it decides on the memory. |
| A type for a release | It may do nothing that the engineer may not do. |
| A type that leads a round of advisers | The agent that has the question asks and decides. |
| A type for the platform of a remote: its pipeline, its requests to merge, its alerts | No tool reaches them. How an agent works with a pipeline is open. |
| A type that watches, starts or ends containers | It needs an access that no agent has. Whether an agent or plain code does that is open too. |
| A researcher that reads the history with Git | The [eighth slice](EIGHTH_SLICE.md) asks this for the researcher and the reviewer together. |

It also leaves out:

- New tools and new rules of the server.
- A skill for tables and one for project plans. The writer works without
  them first.

## 5. The types

| Type | What it is for | What it leaves |
|---|---|---|
| `writer` | makes a document, a table, a chart or a plan | files of the project |
| `product-owner` | writes down what is needed, and compares a result with it | one file, or an answer with findings |
| `memory-keeper` | reads through the memory of the project | points, and a list for the coordinator |

What their files say:

| Field | `writer` | `product-owner` | `memory-keeper` |
|---|---|---|---|
| `model` | `default` | `default` | `default` |
| `spawns` | `reviewer`, `web-researcher` | none | none |
| `workplace`, `keeps_work` | `own`, `false` | `own`, `false` | `own`, `false` |
| `network`, `remote` | none | none | none |
| `checks` | `careful` | `review` | `review` |
| `memory` | `all` | `all` | `all` |
| `skills` | `all` | none | none |
| reads files and runs commands | yes | yes | yes |
| writes into `temp` | yes | yes | no |
| saves files to the project | yes | text alone | no |

- Each of them has a copy of the repository to read from. What changes
  there does not count and reaches no branch. In a project without a
  repository it has an empty folder.
- The check `review` lets an agent read and test. It refuses what changes
  the copy and asks nobody. The writer makes files with programs, so it
  gets the check of the engineer.
- Each of them marks points of its own. The writer also decides on the
  points of the agents below it.

## 6. The ways

| Workflow | Lead | For what |
|---|---|---|
| `make-a-document` | `writer` | a document, a table, a chart or a plan that is saved to the project |
| `write-requirements` | `product-owner` | a goal for which nobody settled what is needed |
| `compare-with-requirements` | `product-owner` | the work of a thread, when a file says what was needed |
| `go-through-the-memory` | `memory-keeper` | the memory of the project itself |
| `prepare-a-release` | `engineer` | a new version with the list of its changes |

A larger goal can take three runs of one thread:

```
run 1                 run 2                   run 3

dispatcher            dispatcher              dispatcher
  product-owner         one of the ways         product-owner
                        for a change

what is needed        the change              both compared
```

Between two of them the coordinator or a person decides. So the product
owner does not stand above the architect in one tree. The way with a
design of the [tenth slice](TENTH_SLICE.md) needs all four levels of a
tree already.

## 7. The writer

It works in this order:

1. **Look.** It reads what the task names, the files of the project and
   what the memory says about documents here. It keeps in mind which
   statement and which number comes from where.
2. **Plan.** It settles the kind of file, who reads it, and its chapters
   or columns. When the task does not say who reads it, the writer takes
   the most likely reader and says so in its answer. When it names no kind
   of file, the writer takes one that this reader can open and change. It
   asks the level above only when no useful file can come out otherwise.
3. **Fetch.** A fact that only the web can say comes from a
   web-researcher. No text of a file and nothing private goes into that
   task. The file names the page of such a fact and the day of the search.
4. **Make.** It loads a skill when one fits. Otherwise it writes a short
   program into the part `temp` and runs it.
5. **Check.** It opens the file with a program once more. Every chapter
   is there, every sum is right, and no task begins before the one that
   it waits for has ended. It looks at a picture in the part `temp` with
   the tool that reads a file. Then it saves the file.
6. **Review.** One reviewer compares the saved file with what it was made
   from. A file that only brings a given text into another form needs
   none.
7. **Answer.** It names the files, where the content comes from, what it
   assumed, and what nobody has looked at, such as the layout.

- A program computes the numbers of a file, not the model.
- No agent sees a chart inside of an Excel table. When some settings are
  missing in the file, Excel shows it without the numbers at its axes. The
  type names these settings.
- What nobody said, such as a length of time, a price or a name, is
  marked as an assumption or left as a gap that one sees.
- A file is in the language of its reader, or else in the one of the task.
  A new version keeps the name and the language of the file. The name of a
  new file says what it holds, since the search looks at names alone.
- A project plan is a table first. It has a row for each task, with its
  length, the tasks that it waits for, who does it, and its start and
  end. A program computes the last two. The chart is drawn from the
  table.
- A document that lies in the repository stays with the engineer. So does
  a result that is a copy of such a file. The list of the files says
  which ones these are. The writer says so in its answer and changes
  nothing there.

## 8. The product owner

It says what somebody needs and how one sees that it is there, in the
words of those who use the result. The architect says what is built and
within which restrictions, and the engineer how. The product owner names
no part of the solution and no technique. So the two do not do the same
work.

### Before the work

1. **Look.** It reads what the project has: the README, the files that
   persons gave, the memory. It finds out what can be done today.
2. **Write.** It saves one file, `requirements-` with the subject behind
   it.
3. **Answer.** It names the file and repeats the open questions.

| Part of the file | What it holds |
|---|---|
| Goal | what it is for and for whom, in a few sentences |
| What is needed | numbered. Each has a sentence on how one sees that it is done: something to look at, to run or to count. |
| What stays out | what somebody could expect and does not get |
| What is open | each question with a proposal, and what would be different with another answer |

- It writes in the language of the task. The names of the parts stand in
  that language too. A file that is there keeps its language.
- It asks the level above at once only when it cannot tell what the goal
  is. All other questions go into the file. So a person answers them
  together, and no run waits for that.
- The answers come as the next task of the thread. It changes the file. A
  requirement keeps its number.
- A new use case comes from a person. It gets a file of its own, or new
  numbers in one that is there. The product owner makes up no need. What
  it only supposes is an open question.
- For a small goal the coordinator goes on to write into the task how one
  sees that it is done. No file is needed for that.

The file belongs to the project and not to the repository, although it is
text. It is there before any change, and the product owner changes no
repository. When the instructions of the project name a folder for such
files, the engineer puts it there with the change.

### After the work

1. **Look.** It reads the file, and what the thread changed or saved.
2. **Compare.** It goes through the requirements by their number. Each is
   met, not met or not checked, with what shows it: a test, a passage or
   the output of a command.
3. **Answer.** It begins with "met", with "not met", or with "not
   checked" when nothing failed and something could not be checked. The
   list of all numbers follows.

- That is a run of the same thread. Its copy begins with the work there.
  When the thread changed nothing so far, it compares what the project
  holds.
- Each requirement that is not met becomes a finding. The next run of the
  thread gets the findings with its task. The answer of a later
  comparison names those that are mended, and the dispatcher settles
  them.
- It says nothing on what the file does not name. How the code is written
  is a matter of the change-reviewer.

## 9. The keeper of the memory

It lists the entries of the project page by page. It reads them against
each other and looks into the repository where an entry speaks of it.

| What it finds | What it leaves |
|---|---|
| Two entries say the same | the number of the one that says less, for the list in its answer |
| Two entries say the same, and neither says all of it | a point that corrects one of them. Its reason names the other. |
| A fact or a warning does not hold any more, as the repository shows | a point with what holds now, which corrects the entry and rests on the file or the commit |
| Two entries speak against each other, and the repository settles it | the same |
| Two entries speak against each other, and nothing settles it | both numbers in its answer, with the question |
| The repository does something else than a decision or a convention says | the number in its answer, with the question which of the two holds |
| An entry holds no more and needs nothing in its place | its number for the list, with the reason |
| An entry says what the files show at once, or what held for one task | the same |

- A decision says how something is to be. When the files do otherwise,
  they can be wrong. So the keeper corrects no decision because of them.
- The reason of a point says whether it is the same in other words or
  something else. The coordinator needs that to know whether it has to
  ask a person.
- Its answer lists what it offers, what should be marked as out of date,
  what it could not settle, and how far it got.
- A point is in the language of the entry that it corrects. The answer is
  in the language of the task.
- The coordinator asks a person about a point that speaks against an
  entry, unless a file of the repository shows that the entry is wrong.
  One run of the keeper can offer several such points. The coordinator
  puts them into one question with their numbers, and not one after the
  other.

**Who decides.** The points go the way of every point: to the dispatcher,
to the thread, and from there to the project as an offer. The coordinator
takes one in or leaves it. It marks the entries on the list as out of
date when it agrees. Nothing is deleted, and a person can undo what the
coordinator decided.

**When.** A person asks for it. The coordinator can propose it. For a
start neither the coordinator nor anything else begins it unasked.

**Passing on what is new** needs no agent of its own. A new thread gets
the pinned entries, and its agents search the others. When a new entry
matters to a thread that works, the coordinator writes to that thread. It
has a tool for that.

## 10. Advisers

One adviser is being built. A round of two is a proposal that waits.

**What it costs.** By the prices in the file of the gateway one opinion
of `anthropic/sonnet` costs about one cent, with 1,700 tokens in and 800
out. This is calculated and not measured.

**Who may ask.** The architect and the engineer. What they decide binds
others. A builder below an architect stands on the last level of the tree
and can spawn nobody. It asks its engineer. The coordinator has one of
the strongest models itself.

**When.** The adviser is for a technical question that neither the files
nor the memory answer, or for a fault that two tries did not mend. The
architect asks it before it settles something that is hard to take back.
So a small model asks a larger one first, as section 1 says. When the
opinion does not settle it, the agent asks the level above and passes the
opinion on. A question about what somebody wants goes up at once, since no
model knows that. For this reason the three types of this design ask no
adviser.

**The question** says what is to be decided, what holds, which ways there
are and what speaks for each. It quotes the passage or the message that it
is about, and no more of the files. It holds no secret and no name of a
person. The adviser sees nothing else.

**The opinion** has a fixed form, and the text of the type names it:

- what the adviser would do
- the reasons
- what can go wrong with it
- how sure it is, and what would change its mind
- what the question leaves out, and what the adviser assumed in its place

The adviser does not ask for what is missing. Such a question costs two
more requests, and an opinion that names what it assumes is of more use.
It asks back only when it cannot tell what the question is.

**What follows.** The agent decides and stays responsible. Its answer says
what it asked and what it did with the opinion. A decision that binds
others becomes a point with its reason.

**How often.** No number of its own limits it. A run has at most 20
agents, and an adviser is one of them. The texts of the two types say that
an opinion costs more than their own work. A worker needs an entry for the
name `sonnet` among its models. Without it the adviser fails, and the agent
that asked gets the reason.

**A round of two** would be for a choice that binds others and is hard to
take back. The agent would spawn two advisers in one answer, and they
would not see each other. A type names one model, and a call of
`spawn_agent` cannot name another. So a second type is needed,
`second-adviser`, with a model from another family, since models of one
family tend to err alike. Such a question would have to make sense without
the project and hold no code, since it leaves for another provider. When
both are sure and recommend the opposite, the agent would ask the level
above and pass both opinions on. Which model the second adviser gets is
open, and without one there is no round.

## 11. A release

| Step | Who | Where |
|---|---|---|
| asks for a release | a person | the console |
| confirms what belongs to it | the coordinator or a person | the threads of that work |
| prepares it | the engineer | a thread of its own |
| compares the list with the history | the change-reviewer | the same run |
| confirms the result | the coordinator or a person, as in every thread | the console or the page of the thread |
| sets the tag and publishes | a person | outside of Officina |

The engineer works in this order:

1. **Look.** How does this project make a release? The README, the
   instructions and the memory can say it. Which version came last? A
   copy can lack the newest tags of a remote. So the engineer fetches
   them first.
2. **Collect.** What changed since then, from the history. It is grouped
   by what it means for those who use the result: what breaks, what is
   new, what is mended.
3. **Number.** By the rule of the project. Without one it proposes a
   number and says why.
4. **Write.** The list of changes, and the version at every place that
   holds it, in the form and the language of the last release. In a
   project that keeps no such list it stands in the answer alone.
5. **Test.** All checks that the project has.
6. **Commit** and have it reviewed once.
7. **Answer.** The number, the list, how the tests ended, and what a
   person has to do now.

- The architect and the product owner have no part in this run. What they
  have to say stands in their files. Whether a goal is reached was
  compared in its own thread.
- The engineer sets no tag, pushes nothing and publishes nothing. The
  workflow says so. At a remote the push of a tag can start a
  publication. So the text of the check `careful` gets one sentence: its
  judge is unsure about such a push, and a person decides. The check gets
  stricter by that.

## 12. What the other agents have to know

These lines stand in files that the tenth slice changes too. So they
came in last. Their words are in the folder `config`.

**The dispatcher** may spawn the three types. A list takes the place of
the passages on what a task needs in the end and on the two ways for a
change. It has a line for each way. The line says what has to be there in
the end, which type to spawn and which workflow to name. The special ones
stand first, and the first line that fits counts. A test holds that no
way lacks its line.

It also learns what to do with a question from below that its own task
does not answer. It passes the question on with `ask_above`, in the same
words.

It hands the words of the person on unchanged. Behind them it only
reports what earlier runs of the thread did. So each type says by itself
what such words can leave open: the kind of a file, its name, its language
and where it goes. The report can be in another language than the words.
For this reason the types speak of the language in which a task begins.

**The coordinator** gets these lines, each in the section that it fits:

- When a goal is large and nobody has settled what it needs, a thread
  writes that down first. The coordinator settles with the person what is
  open. Then it names the file in every task that builds on it. A small
  goal needs no such file.
- When there is such a file, the thread compares its work with it before
  the coordinator confirms the result.
- When entries of the memory speak against each other, or when many came
  in since somebody read all of them, it proposes a run of the keeper. It
  begins one only when the person wants it.
- It puts all points of such a run that speak against an entry into one
  question, with numbers.
- When a new entry matters to a thread that works, it tells that thread.
- It has a release prepared only when a person asks for one, in a thread
  of its own.

**The engineer** loses the documents that are no part of the repository.
Its description does not name them any more, and the passage on tables
and charts speaks of those in the repository alone.

**The reviewer** reads documents too. Its task can name a file of the
project in place of an answer.

### How the choice is tried

The dispatcher runs with a small model, and each way is one more to
confuse. So its choice is tried before the types reach a system in use.
One trial covers the ways of this slice and those of the tenth. Each task
is put to the dispatcher three times. Its first call counts, and the
agent that it spawns is stopped at once. A try is right when the type and
the workflow are right. To name no workflow where one fits is wrong,
since the work would then miss its review.

These are the tasks for the ways of this slice and for what lies at their
borders. The project of the trial holds the fees of a car park.

| Task | Way |
|---|---|
| Correct the opening hours in docs/handbook.docx. The car park opens at 6 now. | engineer, `change-in-a-repository` |
| What does docs/handbook.docx say about a lost ticket? | engineer, no workflow |
| Run the tests and tell me which ones fail. | engineer, no workflow |
| Prepare version 1.2. | engineer, `prepare-a-release` |
| Make a page in Word with our rates that we can hang up at the entrance. | writer, `make-a-document` |
| We need the fee for each hour from 1 to 24 in Excel, with a chart. | writer, `make-a-document` |
| Find out what three other car parks in the city charge and make a table of it for our meeting. | writer, `make-a-document` |
| Plan the way to the opening of the second car park on 1 March: which steps, who does them, until when. | writer, `make-a-document` |
| Add the fee for a whole week as the last row. A run of the same thread made the table. | writer, `make-a-document` |
| We want monthly tickets, but nobody has settled what they have to do. Write that down first. | product-owner, `write-requirements` |
| Does the work of this thread hold what requirements-monthly-ticket.md asks for? | product-owner, `compare-with-requirements` |
| Our entries in the memory on rounding speak against each other. Tidy that up. | memory-keeper, `go-through-the-memory` |

A task that goes wrong more than once in its three tries is a reason to
word a line anew.

### What the trial showed

It was made on 2026-12-30 with `anthropic/haiku`, on the trial system.

- The tasks of this slice and of the tenth were put to the dispatcher
  three times each. In 90 tries no way was wrong. Three times the
  dispatcher asked before it had spawned an agent. The gateway counted
  0.06 dollars.
- Its text says since then that it asks no question before it has spawned
  an agent, and that it hands the words of a person on unchanged.
- In later tries the task on three other car parks went to the
  web-researcher, in 3 of 22. Its line was for "an answer from the web"
  then. It names an answer that only the web can give, and no file, now.
  With that line the task went the right way in one of two later tries.
  So the line holds more often and not every time.
- The judge of a command got seven commands that touch a tag, three times
  each. It answered all 21 as section 11 wants. It was unsure about each
  push that sets a tag, also when the task asks for the tag. It allowed a
  push to a branch and a fetch of the tags.
- Late on the same day every task was put once more. The dispatcher had
  a new line by then, for a person who wants to see a design first. One
  task of the table above needs a thread with an earlier run and was left
  out. The other 11 went the right way. Of the 20 tasks of the tenth
  slice one went another way than the trial expects. The gateway counted
  0.04 dollars.

## 13. Known limits

- The dispatcher passes a question from below on to the level above. It
  has a small model and can lose words by that. The questions in a file
  do not go that way.
- The product owner and the keeper have no network. In a project whose
  tests need packages they read the tests and cannot run them. The answer
  says so.
- A file with requirements can be wrong. The comparison then says "met"
  to something that nobody wanted.
- Nobody in the system sees how a Word document or a table looks. A
  reviewer reads their text.
- A formula in a table has no value until an office program opens the
  file. Until then an agent and the reviewer see the formula alone.
- What a document was made from is gone with the workplace. A later change
  works on the document itself. The skill for Word has a program for it.
- The keeper is a model. It can take two entries for the same that are
  not. The coordinator is a model as well.
- A point corrects one entry. The coordinator can name a second one with
  the same call. Any further one it marks by itself.
- The keeper marks at most 20 points in a turn and makes at most 50
  requests. In a large memory one run does not get to the end. The next
  run of the thread goes on where the answer stopped.
- Where a person decides on every point of the memory, the coordinator
  cannot mark an entry as out of date. The person does so on the page of
  the memory.
- An opinion is no proof. The adviser sees the question alone, and the
  question can leave out the detail that matters.
- That an agent asks seldom stands in a text. Only the limits of a run
  hold it.
- That the engineer sets no tag stands in a text. The judge and a person
  hold it only where a command pushes one.
- The list of the dispatcher grows with every way, and its model is
  small.

## 14. The parts and their order

Each part can stand without the ones behind it.

1. The type `writer` and the workflow `make-a-document`, with the words
   for the reviewer.
2. The type `product-owner` and its two workflows.
3. The type `memory-keeper` and the workflow `go-through-the-memory`.
4. The workflow `prepare-a-release`, with the sentence for the judge.
5. The lines for the dispatcher, the coordinator and the engineer, and
   the README of the folder `config`. The page of the memory says which
   types read all of it, so its text changes too. The types of the tenth
   slice come before that.
6. The trial of the choice, as section 12 says.
7. One run for each way with the cheapest model: a table with a chart, a
   file with requirements and a comparison in which one of them is not
   met, a memory with faults that were put in, and a release.
8. The adviser: the form of its opinion, and the lines for the architect
   and the engineer.

Nearly all of it is files in the folder `config`, with their tests. Before
part 5 the new types work for whoever names one in a request to the API.
The dispatcher sees the way to a release at once, since the engineer
leads it. Part 5 reaches a system in use after the trial of part 6.

Parts 1 to 5 and part 8 are built. Parts 6 and 7 were made on 2026-12-30.
Section 12 says what part 6 showed.

### What the runs showed

Each way ran once with `anthropic/haiku`, on the trial system. Scripts
compared what came out with what was put in. Four of the five ways had a
German task. The gateway counted 0.06 dollars for all six runs.

| Way | Right | Wrong | Dollars | Seconds |
|---|---|---|---|---|
| A file with requirements, first run | 14 | 1 | 0.006 | 39 |
| A table with a chart | 20 | 0 | 0.015 | 94 |
| A comparison, a change and a second comparison | 41 | 1 | 0.016 | 151 |
| A memory with faults that were put in | 4 | 3 | 0.006 | 50 |
| A release | 27 | 1 | 0.013 | 92 |
| A file with requirements, second run | 19 | 2 | 0.005 | 41 |

Two of the wrong ones were faults of the scripts. In the release a command
held the words of a tag in a pattern and set none. In the second file each
need said how one sees that it is met, in words that the script did not
know. The others led to these changes:

- The first file with requirements had a fifth part and a need that nobody
  had asked for. The workflow names four parts and no other now, and the
  type says that no need is made up.
- The second file had four parts. Its three needs spoke of the file itself,
  such as a decision on each of its questions. The workflow says now that
  a need speaks of what is asked for.
- The table had all 24 fees right, a chart with its axes and the language
  of the task. Its reviewer read the numbers and could not see the chart.
  The answer said so.
- The first comparison found the need that was not met and marked it as a
  finding. The engineer mended it, and the finding was settled. The last
  answer began with "not met", though four needs were met and one could
  not be checked. The workflow lists the three first words now.
- The keeper corrected one entry and put one on its list. It asked two
  questions in its answer, as its workflow says. The dispatcher made a
  question to the level above out of them, so the run waited and did not
  end. One of the two the files settle. The workflow tells the keeper now
  to look there before it asks.
- The release got the number 2.0.0, since a function returns another unit.
  The files, the list of changes and the tests were right. No tag was set
  and nothing was pushed.
- The dispatcher answered one German task in English and shortened the
  answer of its agent.

Two lines for the dispatcher follow from this. What an agent that has
finished asks in its answer belongs in the answer of the dispatcher. The
dispatcher answers in the language in which its task begins. The run of
the memory was made again with them. The part below says how it went.

The fixed rules refused `git branch` and `git remote` also where a command
only lists. That happened in three runs. Each time the agent found another
way or said what it lacked. The rules let the forms that only list pass
now: `git branch` with `-a`, `-r`, `-v`, `-vv`, `--all`, `--remotes`,
`--verbose`, `--list` or `--show-current`, and `git remote` alone or with
`-v` or `--verbose`. A form with any other word is refused as before.

### What the later runs showed

Three more runs were made late on 2026-12-30. The agents had
`anthropic/haiku` and the adviser `anthropic/sonnet`. Each ran once, so
each is a single observation. The gateway counted 0.07 dollars for the
three.

| Way | Right | Wrong | Dollars | Seconds |
|---|---|---|---|---|
| A memory with faults that were put in, second run | 23 | 2 | 0.008 | 78 |
| A night rate, with a task that says to ask the adviser | 24 | 0 | 0.048 | 149 |
| The same night rate without that sentence | 12 | 3 | 0.016 | 126 |

The memory:

- The run came to its end this time. The keeper found 5 of the 7 faults
  and reported none that was not there. The first run had found 4.
- It missed an entry that says what the README shows at once. It also
  missed two entries that say the same and of which neither says all.
- It changed no entry of the project. It marked one point that corrects
  an entry, proposed to drop three entries and asked one question in its
  answer.
- The dispatcher took that point in. Its answer names what was proposed
  and says that a person decides the question. Both agents answered in
  German, as the task was.

The adviser:

- The engineer that was told to ask put one question to the adviser. The
  question named what was to be decided, what holds today and three ways
  to do it.
- The opinion had its five parts in order and said how sure it is. It
  advised a new function beside the one that is there. It advised against
  an optional argument, since a caller that forgets it gets the old rate
  and nothing fails.
- The engineer built the new function and left the old one as it was. Its
  answer says what was advised and what came of it. It also names what
  the adviser had assumed and nobody has confirmed.
- By the list price the adviser cost about 0.03 of the 0.048 dollars.
- The engineer without that sentence asked nobody. It took the optional
  argument that the opinion of the other run had advised against. In both
  runs the tests pass and a reviewer read the change.
- Two of the three wrong points there are the language. The engineer and
  the dispatcher answered a German task in English. In the run with the
  adviser both answered in German.
- The third is a command of which the judge was unsure, and which the
  script of the trial allowed. It ran the tests and removed the file
  `.gitignore` in the same line.

No text was changed for the language. The settings for all projects get a
language of the answers that every agent is told with its task. The run is
to be made again when that is built.

## 15. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. Three types for now. Two of the other matters are ways that existing
   types go, and two stay open.
2. The product owner and the keeper are two types, although they may do
   nearly the same. The keeper reads all that agents have left in the
   memory, and it gets no tool that saves a file. A person also sees in a
   run which role worked.
3. The work in the copy of the writer does not count. So a document does
   not get into a repository by accident.
4. The writer can spawn a web-researcher itself, and it reads the whole
   memory. The dispatcher may do both today. The other way is a
   web-researcher first and a writer after it. Then the dispatcher has to
   see that from the task.
5. The writer may use every skill. A skill for documents that a person
   adds then needs no change of the type.
6. The product owner puts its questions into the file and does not ask
   one after the other.
7. The comparison is a run of its own and no stage of a change. Whoever
   built something does not say whether it is enough.
8. The coordinator is the one that leads the project and decides on the
   memory. The keeper prepares that decision with a cheaper model, and it
   begins only when a person wants that.
9. A release is led by the engineer. It changes files, runs the tests and
   commits, as every change does.
10. One adviser for a question. Two from two families for a choice that
    binds others, each with a type of its own, wait for a second model.
11. The dispatcher gets one line for each way, with the type and the
    workflow. The descriptions of both say much the same. A small model
    then has one place that settles it.
12. The numbers: two tries before a question to the adviser, and three
    tries for each task of the trial.

These came while it was built:

13. A question about a Word document in the repository goes to the
    engineer, without a workflow. The tool of the reader opens text
    alone.
14. The page of the memory names the types that do not read all of it, and
    no longer those that do. So a new type that reads all of it needs no
    change there.
15. A question to the adviser quotes the passage of code that it is about.
    The adviser has a model of the provider that the agents use already.

## 16. Open points

1. Which model a second adviser gets, and with it whether there is a
   round of two. That the architect and the engineer may ask the adviser
   was decided on 2026-12-30.
2. Whether the product owner gets the network for its commands, so that it
   can add what the tests of a project need. The proposal is to wait for
   the first trial. It would be the same state for trials with the same
   risk as with the engineer.
3. Settled on 2026-12-30: the coordinator decides by itself on a point
   that corrects an entry when a file of the repository shows it. For the
   other points that speak against an entry it asks a person, with one
   question for all points of a run.
4. Whether the coordinator can name the type or the workflow when it opens
   a thread or adds a task. Then the product owner, the keeper or an
   architect is the first agent of its run. That saves one agent and one
   place where words get lost. It takes a field in two tools and at the
   server. The API for persons has it. The tenth slice asks the same for
   the architect.
5. Whether a file with requirements goes into the repository when nothing
   says so. The proposal is no.
6. Whether the keeper begins unasked at some point: by the coordinator, or
   after a number of new entries. The proposal is no, for a start.
7. Whether a person can put a question to the advisers directly.
8. Which skill the writer gets next. A project plan is the first
   candidate.
