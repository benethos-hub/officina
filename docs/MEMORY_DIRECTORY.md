# A directory of the memory with a task

Written 2026-12-30. This file is the design of one step of Officina: an
agent gets a short directory of the memory of its project with its
task. Of it the parts 1 to 3 of
[section 8](#8-the-parts-in-their-order) are built, and part 4, a
trial, was made on 2026-12-31.
[SEVENTH_SLICE.md](SEVENTH_SLICE.md)
describes the memory, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this step. It is not a decision for the project.
[Section 9](#9-choices-of-this-design) lists the choices that this
design made on its own. [Section 10](#10-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. The line of an entry](#3-the-line-of-an-entry)
- [4. The directory](#4-the-directory)
- [5. The directory by subject](#5-the-directory-by-subject)
- [6. What an agent gets](#6-what-an-agent-gets)
- [7. The page](#7-the-page)
- [8. The parts in their order](#8-the-parts-in-their-order)
- [9. Choices of this design](#9-choices-of-this-design)
- [10. Open points](#10-open-points)

## 1. What is decided

Decided 2026-12-30:

- An agent gets a short directory of the memory with its task.
- Each entry gets a line that says what it is for when it is stored.
  The directory is made of these lines.
- When the lines do not fit the size of the directory, a model writes
  a directory by subject.
- It does so when the memory changes and not for each run.
- A design comes first. This file is that design.

## 2. Where the system stands

- The pinned entries of a project come with a task in full, up to
  4,000 characters. The points of the thread come with their first
  line, cut at 200 characters, up to 2,000 characters together. Both
  sizes are settings of the project.
- Of the other entries of the project an agent learns how many there
  are and which tool finds them. It does not learn what they are about.
- The first runs with the memory showed what that costs. 17 engineers
  were told that the project has entries, and 7 of them looked. Of 19
  dispatchers 5 did, and of 10 reviewers of a change 9.
- A point has a text of up to 600 characters and a reason, why it
  matters, of up to 400. Neither says in a few words when a later
  agent should read the point.
- The function `from_memory` of the server writes what comes with a
  task. It is a part of the first step of an agent.

## 3. The line of an entry

- A point gets a third field, the line. It says in one line what the
  point is for, so that a later agent can tell whether to read it. An
  example: "Read before you change how a fee is rounded." It has up to
  120 characters and no line break.
- The agent that marks a point writes the line, with `mark_point`. The
  tool asks for it. `change_point` can word it anew, and so can
  `take_in_point`, since the coordinator knows better what the project
  needs the entry for.
- A person writes and changes the line on the page of the memory.
- An entry without a line uses the first line of its text, cut at 120
  characters. That holds for every entry that was stored before this
  step, and nobody has to go through them.
- The line of an entry is checked for the forms of a secret, as its
  text is.
- A note of the coordinator gets no line. Notes are private and stand
  in no directory.

## 4. The directory

- The directory lists the entries of the project that are in use and
  that did not come in full as pinned ones. It has a size in
  characters, a setting of the project like the two that exist. It
  begins at 2,000.
- While the lines of all these entries fit the size, the directory is
  these lines, the newest first. Each has the number of the entry, its
  kind and its line. Fixed code writes it for each task. No model is
  asked.
- When they do not fit, the directory is a text by subject that a
  model wrote. [Section 5](#5-the-directory-by-subject) describes it.
- The points of a thread come as today. A point with a line shows the
  line in place of its first line.

## 5. The directory by subject

**What it looks like.** A subject has a name, a sentence on what its
entries say, and the numbers of its entries while they fit. A subject
with many entries names the words that find them with `search_memory`,
and how many that are. A subject has either numbers or words. The
whole text keeps to the size of the directory.

**Who writes it.** A type of agent of its own, `directory-writer`. It
uses the cheapest model, has no tools that read or change anything
and reads no memory by itself. Its task holds the lines of all
entries with their numbers and kinds, the directory before, and the
size. It ends its run with a tool of its own. The tool takes the
subjects as fields, each with its name, its sentence and its numbers
or words. The server writes the text from them, so that every
directory has the same form. The tool has a request of its own, since
the one of a fold belongs to a console. The server refuses subjects
whose text is too long, that name an entry that is not in use, whose
words find no entry, or that have the form of a secret. The agent then
tries again.

**When it is written.** The server enters such a run when three
things hold: the entries of the project changed, their lines do not
fit the size, and no such run works or waits for this project. A
change is an entry that was taken in, changed or removed, and a pin
that was set or taken. When an agent changed the entries, the run is
entered after the run of that agent has ended. So a coordinator that
takes in ten points causes one directory and not ten. A change by a
person on the page counts at once.

**Until it is there.** An agent gets the directory before, and below
it the lines of the entries that came since and the numbers of those
that are no longer in use. These lines may take the size of the
directory once more. Of what does not fit it gets the number. Before
the first one is written it gets as many lines as fit, the newest
first, and the number of the others.

**When it fails.** The directory before stays, with what came since
below it. The next change of the entries enters a new run. A failed
run enters none by itself.

**When the lines fit again**, the directory is the lines, as in
section 4. The stored text is kept and no longer used.

**Where the run stands.** It belongs to the project and to a thread
of a kind of its own, `upkeep`, which a project gets with its first
such run. No list of threads shows it. Its runs follow each other as
in every thread, so two never work at once. The requests of the run
carry the mark of the project at the gateway. The thread is told by
its kind and not by its name, and it has a short name that a person
cannot give a thread.

Such a thread is left out in these places:

- It does not count among the threads of a project that work at the
  same time.
- A failed run does not hold its line. The next change of the entries
  enters a new run.
- The coordinator is not told that it came to rest, and nothing of it
  is offered to the memory.
- Its agent gets no record of the runs before. The task holds the
  directory before already.
- The overview of the coordinator, the list of the threads with its
  numbers and the search do not show it.
- It never waits for a person.

**What is stored.** For each project the text and its subjects, when
it was written, which run wrote it and up to which change of the
entries it reaches.

## 6. What an agent gets

- The directory stands in what `from_memory` writes, behind the
  pinned entries and before the points of the thread. A sentence above
  it says that these are the entries of the project and that
  `read_point` returns one in full.
- An agent gets it when its type reads the level of the project, as
  with the pinned entries. The coordinator gets it too.
- The sentence that counts what is left names the entries of the
  project only when not all of them stand in the directory.
- When the history of an agent is compacted, its first message is
  written anew with the same function. So it holds the directory of
  that moment.

## 7. The page

- The form of an entry on the page of the memory gets a field for the
  line. The table shows the line below the text.
- The page of the memory shows what an agent gets as the directory
  right now. For a directory by subject it also shows when it was
  written, by which model and with how many tokens, and it says when
  a new one is being written. The server knows no prices. What a run
  costs is counted at the gateway.
- The size of the directory stands with the other two sizes in the
  settings of the project.

## 8. The parts in their order

1. The line: a column of the points, the field in `mark_point`,
   `change_point` and `take_in_point`, the check for secrets, the
   text of `config/memory.md` that tells an agent what a good line is.
   The directory by lines in `from_memory`, with the size as a setting
   of the project.
2. The page: the field, the table and the directory as an agent gets
   it.
3. The directory by subject: the type, its tool, the kind of thread,
   the storage, the moment the run is entered and the check of its
   text.
4. A trial with a real model on a project with more entries than fit.
   It counts how many agents read an entry that their task needs, with
   the directory and without it.

Part 1 helps alone. A project whose lines fit never needs part 3.

The parts 1 to 3 are built. The page shows the directory by subject
and the run that wrote it.

Part 4 was done on 2026-12-31 with the cheapest Claude model, one
pass each. The numbers are a sign and no proof.

- 60 entries and a size of 2,000 characters, twice. The writer was
  right at the first try once and at the second try once, when its
  text was 40 characters too long. No entry was left out. A run
  cost less than a cent.
- 240 entries. The writer needed four of its five tries, and its
  text was too long three times. 12 entries were reached by no
  subject. One subject named an entry in its sentence that its
  words do not find. The run cost about two cents.
- Eight tasks that do not hint at a rule of the memory, with 60
  entries of which 20 do not fit as lines. With the directory by
  subject the agents kept the rule in eight of eight. With the
  lines cut off it was six of eight. The costs were alike.
- Nine plain questions on the same memory. Both ways were right in
  nine of nine, since the agents searched.
- A project that was archived while the run worked. The run ended
  as stopped, and the directory before it stayed.

The trial with 240 entries led to two checks of the server. An
answer that is too long names the length of each subject and the
entries that no subject reaches. A directory that leaves entries out
is refused once in a run, with their number and at most twenty of
them. When such a directory is written all the same, the answer of
the run says how many entries it leaves out. The same 240 entries
were tried again with these checks, two runs for each size:

| Size | Tries | Cost in dollars | Entries left out |
|---|---|---|---|
| 2,000 characters | 3 | 0.007 | 0 |
| 2,000 characters | 6 | 0.017 | 18 |
| 4,000 characters | 2 | 0.007 | 0 |
| 4,000 characters | 2 | 0.014 | 0 |

The checks make a gap visible and do not close it. In the second
run the writer dropped a subject to get below the size. With 4,000
characters no answer was refused for the size. Two runs each are few.
The run with six tries shows a limit: the tries of the tool are
counted anew after a compaction. The requests of a turn are counted
on, so such a run still ends.

## 9. Choices of this design

1. The line is a field of its own and not the reason that a point has
   already. The reason says why a point matters. The line says when to
   read it.
2. An entry without a line falls back to the first line of its text.
   No model writes lines for the entries that exist.
3. A type of its own writes the directory by subject, with the
   cheapest model. A run of the console would stand in the line before
   the text of a person and would use the strongest model.
4. The run is entered after the run that changed the entries has
   ended, not with each change.
5. The directory by subject need not name every entry by its number.
   With many entries the numbers alone would fill it.
6. The run stands in a hidden thread of the project. So it uses the
   line of a thread, the mark of the project at the gateway and the
   page of a run as they are.
7. The agent gives the subjects as fields, and the server writes the
   text. So the server can check each number and each word, and the
   page can show them.

## 10. Open points

1. An entry that no subject reaches is found by a search alone. The
   server refuses a directory once for it and takes it at the next
   try. Whether a project with many entries should begin with a
   larger size is open. The trial of part 4 points that way.
2. Whether a person should be able to ask for a new directory by
   subject on the page. This design has no such button.
3. Whether the points of a thread need a directory by subject too.
   This design leaves them as they are, since a thread has few.
4. How long a directory by subject stays good when only lines are
   added below it. This design writes a new one after each change and
   sets no number of changes to wait for.
