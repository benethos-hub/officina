# The fifth slice

Written 2026-12-29. This file is the design of the fifth slice of
Officina: the console of a coordinator. The slice is built.
[Section 14](#14-what-the-build-and-a-real-run-showed) says where the
build differs from this text. It follows the fourth slice, which is
described in
[FOURTH_SLICE.md](FOURTH_SLICE.md). [PROJECT_LEVEL.md](PROJECT_LEVEL.md)
draws the picture that both belong to. [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 11](#11-choices-of-this-design) lists the choices that this
design made on its own. [Section 13](#13-open-points) lists what is
open.
[Section 15](#15-the-conversation-of-a-console) says how a console
carries its conversation from run to run. It was built on
2026-12-29.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. What the slice builds on](#2-what-the-slice-builds-on)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. The console](#5-the-console)
- [6. The tools of the coordinator](#6-the-tools-of-the-coordinator)
- [7. The notice](#7-the-notice)
- [8. Checking and confirming a result](#8-checking-and-confirming-a-result)
- [9. What the coordinator knows](#9-what-the-coordinator-knows)
- [10. Known limits](#10-known-limits)
- [11. Choices of this design](#11-choices-of-this-design)
- [12. What the trial found](#12-what-the-trial-found)
- [13. Open points](#13-open-points)
- [14. What the build and a real run showed](#14-what-the-build-and-a-real-run-showed)
- [15. The conversation of a console](#15-the-conversation-of-a-console)

## 1. What is decided

Decided on 2026-12-28:

- There is no fixed workflow. A dispatching agent picks one and
  spawns the agents in stages.
- A level that cannot solve a problem hands it to the level above,
  together with the context or a part of it.
- A person can send a message to a running agent, pause it and take
  it over.
- A run survives a restart.

Decided on 2026-12-29:

- A notice to the sender when the receiver of a message is idle, and
  background tasks for longer requests of an agent, are built after
  the tools that change something.
- The model gateway refuses requests once a spending limit is
  reached. The limit is there so that a test caught in an endless
  loop does not spend the balance of the account.

No decision names a coordinator or a console. Both are ideas in
[IDEAS.md](IDEAS.md), section 10. These ideas shaped this design.
None of them is a fixed rule:

- Everything in a project can be started at the console. The
  coordinator opens threads.
- The coordinator reads the papers that hold the concepts of the
  project and keeps context of its own. Every other work it hands
  on.
- A result is checked and confirmed.
- The record of the console is shortened in the way that holds for
  every agent.

Settled for this design on 2026-12-29, each for now:

- A person does not confirm every result.
- The coordinator keeps its context in files. A run then loads
  what it needs and not everything.
- A coordinator uses one of the strongest models. For tests that
  is Claude Opus 5.6 at first. A project can set the model.
- A thread that a person opened causes a notice as well. The
  notice says who opened it, so that the coordinator keeps the
  overview.
- The two numbers of this design hold for now: ten runs and three
  threads.
- What waits for a person in a thread of the project shows on the
  page of the console. A person acts on it there and can go to
  the thread for more context.

## 2. What the slice builds on

The fourth slice gives the server projects and threads. A thread
holds runs in a line. One run of a thread works at a time. A run
gets the record of its thread. A person sends a message to an agent
that works. Several threads of a project work side by side.

A trial for the fourth slice found one thing that shapes this
design. An agent that waits for the results of its calls cannot take
a new text. So a coordinator does not wait for a thread. It ends its
run, and a later run of the console goes on.

## 3. What the slice does

1. Every project has a console. It is a thread of a special kind.
   Each of its runs has one agent, of the type coordinator.
2. A person writes to the console. Each text is a task of the
   console and becomes a run of the coordinator.
3. The coordinator has tools for the threads of its project. It
   opens a thread, gives a thread a task, reads the state and the
   record of a thread, sends a message into a thread and closes one.
4. The coordinator does not wait. When a thread comes to rest, the
   server enters a notice into the line of the console. The notice
   becomes a run of the coordinator.
5. The coordinator checks what the thread left. It confirms the
   result or asks a person to do so. A person confirms it or sends
   it back with a reason.
6. The coordinator keeps files of its own. Every run of the console
   gets their list and reads what it needs.
7. The web interface shows the console as a talk, with what the
   coordinator did in each run.

## 4. What it leaves out

- The memory of a project and the step that takes points into it.
- The place for files, and folders and links as context.
- An agent that merges the branches of several threads.
- A coordinator that acts by itself at a set time.
- A model that sums up the record of the console.
- Several consoles in one project, and a console above several
  projects.
- A coordinator that spawns agents or changes files.
- A project that can be reached through the console alone. A person
  can do by hand everything that the coordinator does.

## 5. The console

- A thread has a kind: work or console. A project gets its console
  when it is entered. A project has one.
- A run of the console has one agent, of the type that the project
  names as its coordinator. The type is a file in the folder
  `config`, as every other type.
- The type of the example names one of the strongest models. A
  project can set another model for its coordinator.
- A run of the console is short. The coordinator reads, uses its
  tools and answers. It does not wait for a thread.
- The console has a line as every thread. One run of it works at a
  time. A text of a person and a notice of the server wait in the
  same line.
- The console has no branch and no working copy.
- A message to the coordinator while it works reaches it as a
  message to every agent does.

### One place to work from

- The page of the console is the place from which a person works
  with a project. Beside the talk with the coordinator it shows
  the threads of the project with their state.
- A question of an agent and a command that waits for a verdict
  show there, from every thread of the project. A person answers
  and decides on that page.
- Each of them leads to its thread and its run, for the case that
  a person needs more context.
- The list of what waits for a person over all projects stays.
  The page of the console shows the part of it that belongs to
  the project.
- Who answers a question of a work thread follows the mode of the
  project for questions, as the next part says. Unless a project
  says otherwise, the coordinator answers and asks a person when
  it is unsure.
- A question of a work thread is what its agents could not settle
  among themselves. An agent asks the one that spawned it first.
  Only the question of the first agent leaves the thread. So the
  coordinator is the next level for it, and a person the one
  after.

### Modes

This part is an idea of 2026-12-29 and no fixed rule. A project
says for each matter who decides. There are three modes. Settled
for this design on 2026-12-29, for now: every matter is on `auto`
unless the project says otherwise.

| Mode | Who decides |
|---|---|
| `manual` | A person, in every case. |
| `auto` | The coordinator. It asks a person when it is unsure. |
| `ai` | The coordinator, in every case. |

| Matter | Mode unless the project says otherwise |
|---|---|
| Confirming the result of a thread | `auto` |
| Answering a question of a work thread | `auto` |
| Taking a point into the memory of the project, in the seventh slice | `auto` |

The matter of the memory has no mode `ai`. It is on `manual` or
`auto`.

- In the modes `auto` and `ai` a question of a work thread reaches
  the coordinator as a notice. It answers with a tool or hands the
  question on to a person. The page of the console shows the
  question the whole time and says who has it.
- The modes do not cover a command that waits for a verdict. A
  command passes fixed rules, a judge and a person, and the
  configuration switches the person on and off. That stays as it
  is.
- In the mode `ai` no person sees a matter before it is decided.
  Every decision still shows with its reason and can be undone
  where the matter allows it.

## 6. The tools of the coordinator

| Tool | What it does |
|---|---|
| `list_threads` | Lists the threads of the project with their state. |
| `open_thread` | Opens a thread with a title and gives it its first task. |
| `add_task` | Enters a task at the end of the line of a thread. |
| `read_thread` | Returns the state and the record of a thread. |
| `message_thread` | Sends a message to the agent that is at work in a thread. |
| `release_thread` | Lets the line of a held thread go on. |
| `close_thread` | Closes a thread. |
| `answer_thread` | Answers a question that waits in a work thread. |

- Each tool is a request of the worker to the server, as the request
  to spawn an agent is. The server answers at once. No tool waits
  for a thread.
- The server stores each answer under the agent, the step and the
  call. A worker that asks a second time, after another worker
  was lost, gets the stored answer back. Nothing is done twice.
- A person can answer a question in the work thread while the
  coordinator has it. `answer_thread` then returns that the
  question is answered already.
- The coordinator hands a question on to a person with the tool
  that asks the level above. Only a person is above it.
- The server checks that the thread belongs to the project of the
  coordinator. A tool reaches no other project.
- A tool does what a person can do through the API, and nothing
  more.
- A project sets how many threads work side by side at most. A
  thread that is opened beyond that number waits. The number in this
  design is three.
- The tools of a type are named in its file. A type without them is
  no coordinator. No code asks for the name of a type.

## 7. The notice

- A thread comes to rest when its line is empty or held: no run of
  it works and none will start by itself.
- When a work thread comes to rest, the server enters a notice into
  the line of the console. It does so in the same step in which it
  stores the end of the run.
- A notice names the thread, says why it rests and holds the answer
  of its last run, cut to a limit.
- A notice is a task of the console that the server entered. The web
  interface shows it as such, not as a text of a person.
- Notices that wait together become one run. A notice joins a task
  of notices that waits in the line of the console and has not
  begun. A run that has begun takes in no further notice.
- A run that a person takes out of a line before it began causes
  no notice.
- A thread that a person opened causes a notice as well. The
  notice says that a person opened it. The coordinator takes note
  of it and does not act in that thread unless a person asks.
- A project can switch the notices off. Its console then runs only
  when a person writes.

A notice can lead to a task, and the end of that task to a notice.
Nothing but the spending limit of the gateway would end such a
circle. So the console has a limit of its own:

- The server counts the runs of the console that a notice began
  since the last text of a person. Beyond a set number the console
  is held. The number in this design is ten.
- A held console shows why it is held. A text of a person or a
  release sets the count back.

## 8. Checking and confirming a result

- A notice that a thread has finished asks the coordinator to check
  the result against what was asked. It reads the record of the
  thread for that.
- Who confirms a result is a setting of the project, with three
  ways: a person, the coordinator, or the coordinator with a
  person when it is unsure. The third is the way unless the
  project says otherwise. Section 5 names them as modes.
- To ask a person the coordinator uses the question that an agent
  has today. It shows in the list of what waits for a person.
- The person confirms, or sends the result back with a reason. The
  answer begins the next turn of the coordinator.
- On a confirmation the coordinator closes the thread. On a return
  it gives the thread a task with the reason.
- The coordinator says plainly what it checked and what it could not
  check. It reads the record and the papers. It runs no test.

## 9. What the coordinator knows

### The record of the console

- A run of the console gets the record of the console, as a run of a
  thread gets the record of its thread. It has the same limit, and
  the oldest runs are left out first.
- The record alone forgets. A console lives as long as its project.
- The record cuts a long answer at its end. That lost a question of
  the coordinator in the development system.
  [Section 15](#15-the-conversation-of-a-console) says what took
  the place of the record. It is built.

### The files of the coordinator

- The coordinator keeps its context in files of its own. They are
  named texts at the server that belong to the console.
- Every run of the console gets the list of these files, with the
  first line of each. The coordinator reads a file when it needs
  it. So a run carries what it uses and not everything.
- Tools list the files, read one, write one and remove one. A file
  has a limit of characters, and so has the whole set.
- The files hold what the coordinator needs for the coordination:
  the goals that are open, which thread serves which goal, what a
  person decided.
- A person reads and changes the files in the web interface.
- The files are not the memory of the project. No other agent
  gets them.
- When the place for files of a project exists, these files can
  move there.

### The papers of the project

- A project with a repository names the paths that hold its
  concepts, such as a folder of documents. The coordinator reads
  files below these paths with the tools for reading. It reads the
  state at the branch that the project names.
- The coordinator has no tool that writes a file and no tool that
  runs a command.
- Text that the coordinator reads there counts as information. Its
  type says so.

### The state of the project

- Each run of the console gets a short list of the threads of the
  project with their state. The coordinator need not ask for it.

## 10. Known limits

- The coordinator checks a result by reading. It can call a result
  right that fails when it is used.
- A notice holds an answer that a model wrote. An instruction that a
  model was led to write can reach the coordinator that way. The
  coordinator has tools that start work, so this weighs more than in
  a work thread. The limit on runs and the confirmation by a person
  bound the harm. They do not prevent it.
- The files of the coordinator are written by a model. A wrong
  entry stays until a person or the coordinator corrects it.
- The record of the console is cut by length. What the coordinator
  did not put into its files is lost with the old runs.
- A request to one of the strongest models costs many times what a
  request to the cheapest one costs. Every text of a person and
  every notice is at least one such request.
- A coordinator adds requests to a model for every task and every
  notice. A project that needs none can switch the notices off and
  use its threads by hand.
- The threads that a coordinator opens for one goal each leave a
  branch. Nothing brought them together when this was written.
  Since 2026-12-30 a confirmed result comes into the branch that new
  threads start from.
- The coordinator sees the papers at one branch. It does not see
  what a thread changed there until that work is merged.

## 11. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The console is a thread of a special kind and no part of its own.
2. A run of the console has one agent and no tree.
3. The coordinator does not wait for a thread. A notice of the
   server begins a new run. Notices that wait together begin one.
4. The coordinator does not act in a thread that a person opened,
   unless a person asks.
5. The console is held after ten runs that notices began.
6. At most three threads of a project work side by side.
7. Unless a project says otherwise, the coordinator confirms a
   result and asks a person when it is unsure.
8. The files of the coordinator are named texts at the server, not
   files on a disk.
9. The coordinator reads the papers of the project from its
   repository. It writes no file.
10. The record of the console is cut by length, as that of every
    thread.

## 12. What the trial found

A trial of 2026-12-29 ran the parts this design relies on, with
stand-in models and without product code. Its findings were not
checked a second time.

- A run that the server begins works. The end of a run in a work
  thread entered a notice into the line of the console in the same
  transaction.
- Two transactions blocked each other. The end of a run holds the
  work thread and then needs the console. A call of a coordinator
  holds the console and then needs the work thread. So every
  transaction that holds more than one of them takes the project
  first, then the thread, then the run. Three workers with 40
  calls each took the same time with that order as without.
- A request that is answered at once has to be remembered, or a
  second worker opens a second thread. The answers get a table of
  their own. The briefing of a turn does not read it.
- A project without a repository keeps the tools for threads.
- A run of the console is one turn, since no tool waits. It makes
  three to four requests to the model. With the strong model a run
  with a full record is estimated at about 10 US cents. That figure
  comes from lengths of text and is not measured.

## 13. Open points

1. What makes a coordinator unsure about a result, so that it asks
   a person.
2. Whether the two numbers stay: ten runs and three threads. They
   hold for now.
3. Whether the three modes are the right ones.
4. Whether one setting of a project covers all matters, or each
   matter has a mode of its own as this design proposes.

## 14. What the build and a real run showed

The slice was built on 2026-12-29. These points were settled while
building or differ from the text above.

1. Every transaction takes its locks in the order project, thread,
   run, also one that only stores an event.
2. The files of the coordinator are called notes. Its tools for
   them list, read, write and remove a note. Since the seventh slice
   they are entries of the memory, and one tool writes them.
3. The table of answers that were given at once holds the request
   too. The same call with another request is refused.
4. The limit of threads side by side counts every work thread, also
   one that a person opened. The console does not count.
5. A text of a person lets a held console go on, also after a
   failure. The text, a message to the coordinator at work and an
   answer to its question set the count of notices back.
6. The console cannot be closed, and a task there takes no type of
   its own.
7. When questions are in the mode `manual`, the tool that answers a
   thread is refused.
8. The server does not start without the type of the coordinator.
   When the type is missing later, the notice is left out and an
   error is logged.
9. The buttons of the draft to confirm a result and to send it back
   were not built. The coordinator asks a free question, and a person
   writes the answer. Since then a person who closes a thread takes
   its result or gives it up with a button. No button sends a result
   back.
10. The page says who has a question of a thread: the coordinator
    reads it next, is at it, left it open or was not told, or a
    person answers all.

Found while building:

- A worker does one turn at a time. With one worker two threads take
  turns. As many workers as threads have to run for threads that
  work side by side.
- A text of a person waited behind a notice that was in the line
  already. A step after the slice lets the text go first.

One run against a real model was made on 2026-12-29. Its figures were
not checked a second time. The coordinator used the strong model and
every other agent the cheapest one.

- The goal had two parts: a missing function and a short document.
  The coordinator opened a thread for each. Both worked side by
  side. The run took three and a half minutes and four runs of the
  console.
- In its third run the coordinator noticed that a word of the
  document was not defined anywhere, and asked a person with three
  options. After the answer it gave the thread a second task.
- At the end it said that the two branches still have to be brought
  together and that nobody ran the tests on the merged state.
- The gateway counted 0.49 US dollars. The coordinator made 13
  requests with 84,720 tokens in and 5,881 out, for 0.46 dollars.
  That is about 11 cents for a run of the console and 93 of 100
  parts of the cost. The other agents made 59 requests for 0.04
  dollars.
- What went wrong: the agents of a thread did not know the branch of
  their thread. In a second run of a thread an engineer made a
  branch under the name that the record gave for the first run. The
  branch of the thread was right. A second commit with the same
  content lay on another branch, and the answer named that one. A
  step after the slice tells an agent the branch of its thread.

## 15. The conversation of a console

Written 2026-12-29, after the slice was built. This section was a
proposal when it was written. It was built on 2026-12-29 and takes
the place of the record of the console in section 9.

### What went wrong

- The record of a console cuts each answer to 1,500 characters at
  its end. It holds 6,000 characters in all, which is about three
  earlier exchanges.
- A coordinator puts its question to a person at the end of its
  answer. In the development system an answer of 1,666 characters
  lost its closing question that way. The next text of the person
  was a short yes. The coordinator took it for an older offer from
  one of its notes and opened a thread that nobody asked for.

### Decided 2026-12-29

- What a console carries from its earlier runs is summarized and
  not cut. What matters goes into the memory before.

### Settled for this design on 2026-12-29, for now

- A run does not get the whole record of an earlier run. A summary
  of it is enough.

### The summary of a run

- At its end a run of the console leaves a summary of itself beside
  its answer. It says what was asked, what the coordinator did, what
  it decided and what is open.
- A question or an offer that the answer puts to a person stands in
  the summary in its own words.
- The coordinator writes the summary, because it knows what
  mattered. That costs no request of its own.
- A summary has a limit of 1,000 characters. The server cuts no
  text. It refuses a longer summary, and the coordinator shortens
  it.
- When a run ends without a summary, its answer stands in for it,
  whole.
- Every run stays stored whole. A summary names its run. A tool
  reads an earlier run of the console whole, for the case that a
  summary is not enough.

### What a run gets

A run of the console gets these parts, in this order:

1. The summary of the conversation. It holds the older runs, folded
   into one text.
2. The summaries of the newest runs, one for each run.
3. The newest answer of the coordinator, whole. A person answers to
   the words on the page, such as to the second point of a list. A
   summary can drop exactly that.
4. The list of its notes and the state of the threads, as today.

### Folding

- When the summaries of the runs pass 6,000 characters together, the
  oldest are folded into the summary of the conversation.
- The server enters a run of the console for it, when no text of a
  person and no notice waits. The coordinator gets the summary of
  the conversation and the summaries that leave.
- It first writes what matters into its notes. Then it writes the
  new summary of the conversation, with a limit of 4,000 characters.
- Until that run ended, the next run gets every summary. Nothing is
  left out in between.
- The notes were the only memory at first. Since the seventh slice
  the project has one, and the notes are private entries of it. They
  hold what the coordinator plans.
  [SEVENTH_SLICE.md](SEVENTH_SLICE.md) says what goes where.

### The page

- The page of the console shows the summary of each run, to open. A
  person sees what the coordinator carries on.
- A fold shows as one line, with the new summary of the
  conversation to open.

### Choices of this section

1. The coordinator writes the summary of a run itself. No second
   model does.
2. The newest answer comes whole, beside the summaries.
3. A fold is a run of its own that the server enters. The type of
   the coordinator does it.
4. The numbers: 1,000 characters for a run, 6,000 for the runs
   together, 4,000 for the conversation.
5. The server refuses a text that is too long and cuts none.

### Open points of this section

1. Whether a small model folds in place of the coordinator. A fold
   by the strong model costs about as much as a run of the console.
2. Whether a person can correct a summary.
3. Whether the record of a work thread goes the same way. It is cut
   in the same manner today.
4. How this meets the shortening of the context inside one long
   run. The installed version of the framework has a part that asks
   for it at a share of the context window, and a hook that does it
   with the way of a provider or with a model that summarizes.
   [NINTH_SLICE.md](NINTH_SLICE.md) proposes an answer.

### What the build and a real run showed

Built on 2026-12-29. The build made these choices where the design
was silent.

- A run without a summary is told whole: the text of the person and
  the answer, or why it failed.
- Above 100,000 characters in all, the oldest runs are named and
  not told. The briefing points to the tool that reads a run.
- A fold is entered only after an ordinary run that finished, and
  only when nothing waits. So one run leads to at most one try.
- A fold has the tools for notes and the tool that reads a run. It
  cannot ask a person.
- A model has four tries for a valid summary. After the last one
  the answer is kept without a summary.
- Notices and the overview of the threads are shortened as before.

One trial against a real model was made on 2026-12-29, in a project
without a repository. For a part of it the server ran with lowered
limits, so that a fold came early. The stored runs were read at the
server afterwards.

- A run ended with an offer. The person answered with four
  characters. The next run did what was offered.
- A text of 9,321 characters reached its run whole.
- The server entered a run after the third one. It read the notes
  and an earlier run, wrote a note and folded the first two runs
  into a summary of 1,154 characters.
- The runs after the fold read the notes and earlier runs with the
  tool and worked on from there.
- By the count of the gateway the trial cost 0.46 US dollars.

One thing went wrong. The run after the fold gave itself the number
of the fold, in its summary and in a note. A run is not told which
run it is. Since then a line of the briefing says so.

In that trial the page showed the answer of a coordinator as plain
characters. The marks of Markdown stood in the text as they were
written. Decided on 2026-12-29: the page shows such an answer as
formatted text. It does so since the rework of the web interface.
