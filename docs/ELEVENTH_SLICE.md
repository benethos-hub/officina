# The eleventh slice

Written 2026-12-30. This file is the design of the eleventh slice of
agent-xt: chats, attachments and the settings for all projects. It is
a proposal. Nothing of it is built. It builds on the console in
[FIFTH_SLICE.md](FIFTH_SLICE.md) and on the files of a project in
[SIXTH_SLICE.md](SIXTH_SLICE.md). [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [CLAUDE.md](../CLAUDE.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 13](#13-choices-of-this-design) lists the choices that this
design made on its own. [Section 14](#14-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. A chat](#5-a-chat)
- [6. From a chat into a project](#6-from-a-chat-into-a-project)
- [7. The runs without a project](#7-the-runs-without-a-project)
- [8. Attachments](#8-attachments)
- [9. Settings for all projects](#9-settings-for-all-projects)
- [10. The API and the web interface](#10-the-api-and-the-web-interface)
- [11. The parts and their order](#11-the-parts-and-their-order)
- [12. Known limits](#12-known-limits)
- [13. Choices of this design](#13-choices-of-this-design)
- [14. Open points](#14-open-points)

## 1. What is decided

From [CLAUDE.md](../CLAUDE.md), decided on 2026-12-29:

- Chats take the place of runs without a project. For now only a chat
  can be taken into a project, not a thread with work.
- The search of the web interface is small. It covers titles and
  descriptions.
- Writing rules for all projects are a default, and a project comes
  before them. An agent gets its texts in the order type, all
  projects, project.
- In the input field of a chat the Enter key sends. Shift and Enter
  make a new line.
- What a console carries from its earlier runs is summarized and not
  cut.
- Runs against a real provider use the cheapest Claude model. The
  coordinator of a project is the exception.
- Large files that are no text belong in the files of the project.

Settled for this design on 2026-12-29, for now:

- The settings for all projects hold two texts. The writing rules go
  to every agent. The language of the answers goes only to the agents
  that a person talks to.
- A document, a picture or another file can be attached to a text,
  with a button or by pasting. This builds on the files of a project.
- The list of the chats has a search and filters, as the list of the
  projects has.

## 2. Where the system stands

- A run without a project is one task. No other run follows it. It
  reads the folder that a worker was started on with `--workdir`.
- Every thread belongs to a project.
- The console carries its talk from run to run. The coordinator
  leaves a summary of each run. The oldest are folded into one text
  by a run that the server enters.
- The other threads carry a record with at most 6,000 characters. A
  long text in it loses its middle.
- An agent reads a page of the web only when a search of its own run
  returned it, or when its project names it.
- A task and a message are plain text.
- A file belongs to a project and to nothing else. It has at most 20
  megabytes.
- No agent sees a picture. The tool that reads a file says only the
  size and the kind of one.
- A stored step has at most 700,000 bytes. Many pictures are larger.
- An agent gets the text of its type and behind it the instructions
  of its project. No text holds for all projects.
- The server lists the skills that it read. It lists neither the
  types, the workflows and the checks nor the workers that are there.
- An agent keeps what it found out as points in the memory. Those of a
  run without a project end with that run.

## 3. What the slice does

1. A person talks to one agent in a chat, without a project. The
   agent knows what was said before.
2. A chat can go on as a thread of a project.
3. The runs without a project go, once the chats are there.
4. A person attaches files to a text. An agent sees a picture and
   reads a document.
5. Two texts hold for all projects: the writing rules and the
   language of the answers.
6. A page for the settings of the whole system keeps these texts and
   the defaults for a new project. It shows the types, the workflows,
   the checks, the workers and the state of the server.

## 4. What it leaves out

- A chat with several agents, with a repository or with commands.
- To change a text that was sent, or to begin again from an earlier
  place of a chat.
- A search in what was said. That is decided.
- To take a thread with work into another project. That is decided.
- Sound and video.
- Users, profiles and a sign-in. [TWELFTH_SLICE.md](TWELFTH_SLICE.md)
  proposes them.
- To change a type, a workflow or a check on the page.

## 5. A chat

### What it is

- A chat is a line of runs without a project. A person writes, and
  one agent answers.
- In the store it is a thread of the kind `chat` that has no project.
  So its line, the news for open pages and the stop of a run work as
  they do in a console.
- Each text of a person is a run. A text that is sent while the agent
  works waits and becomes the next run.
- A run that failed does not hold the line. The next text begins a
  new one.
- A chat has no branch and opens no thread.

### Who answers

- A type of its own answers, with the name `chat-partner`. It works
  alone.
- Its model has the logical name `default`, as that of most types.
  The file of the type can name another one.
- It has the tools to search the web and to read a page, and those
  that read files, for what a person attached. It changes nothing and
  runs no command.
- It keeps no memory. Its file says `memory: none`. The talk is what
  it knows, and a chat has no project whose memory it could read.
- It may use the skills that its file names. There is no project that
  could leave one out. Its text and the texts of a skill are what it
  works with, since it runs no command.
- It puts a question into its answer and does not wait in the middle
  of a run. So a chat is not in the list of what waits for a person.
- The server does not start without this type. The same holds for the
  dispatcher and the coordinator today.

### What a run of a chat gets

- The agent gets the talk so far as real messages: what the person
  wrote and what the agent answered, each whole and in its order. The
  person sees the same texts on the page.
- What a tool returned in an earlier run is not part of that. The
  agent can use the tool again. A page that a search of an earlier
  run of the same chat returned can be read again too.
- When the talk passes 60,000 characters, the server enters a run
  that folds the oldest half into a summary of at most 4,000
  characters. This is the way of the console with other numbers. No
  text is cut.
- The page shows the whole talk. Where a part was folded it shows a
  mark with the summary in it. What was said before stays above it.
- Each request begins with the same messages as the one before it. So
  the cache of the provider covers them for as long as it keeps them.

### The title, the list and the search

- The title is the first line of the first text, with at most 80
  characters. A person can change it.
- The list begins with the chat that got the newest text. Its filters
  go by the time of that text: all, today, the last 7 days and older,
  each with its number. The page says when its day began, since the
  server does not know the time zone of a person.
- A field searches the titles. The search over everything gets a
  group for the chats.

## 6. From a chat into a project

- The page of a chat has the button "Continue in a project". A person
  picks a project there or enters a new one. A new one gets a name
  there and the choice whether the system makes a repository for it.
  Everything else comes from the settings of section 9. A project
  with a repository that exists already is entered on its own page
  first.
- The chat becomes a thread of that project. It is moved and not
  copied. It leaves the list of the chats, and its old address leads
  to the thread.
- The server does this in one step. The thread gets the project, the
  kind `work` and a short form that is free there. The server refuses
  it while a run of the chat works or waits, and for a project in the
  archive.
- The files of the chat become files of the project. When a name is
  taken there, the file gets a number behind its name. The texts of
  the chat still say the old name. So the page and the record of the
  thread name each file of a text as it is called now, with the old
  name beside it.
- A chat with files does not go into a project whose files lie on a
  disk, since the server cannot write there. The form says so.
- The thread shows where the chat ended: after which run, and when it
  was taken into the project.
- The next task goes to the agents of the project, with its
  instructions and its repository. The branch of the thread begins
  with the first work.
- The chat brings no points along, since its agent marked none. The
  agents of the project mark what matters of it when they work on.
- These agents get the record of the thread, as today. A long chat
  does not fit into it. So the summary of a chat that was folded goes
  in front of the record. The first agent of a run also gets the tool
  `read_run`, which the coordinator has for its console today. With
  it the agent reads an earlier run of its own thread whole. This
  helps in every thread whose record lost a part.
- There is no way back.
- A writer locks the project first, then the thread, then the run. A
  chat has no project to lock. So a writer that has locked the thread
  of a chat looks again whether it belongs to a project by now, and
  begins anew when it does.

## 7. The runs without a project

- Once the chats are there, the page "Runs without a project" goes.
- The path `POST /api/runs` and the call `start_run` of the client
  stay until the tests that use them begin a chat or a thread. Then
  they go too.
- The option `--workdir` of a worker goes with them. After that no
  agent reads a folder that no project names.
- The runs of this kind that exist can be read under their address
  until the data of the trials is removed.

## 8. Attachments

### The way of a file

1. The page sends the file to the server before the text and gets an
   id for it. The file belongs to nothing yet.
2. The text names the id. With it the file gets its place.
3. A file that no text named is removed after a day.

- The way is the same for a chat, for a console, for the task of a
  thread, for a message to an agent that works and for the answer to
  a question.
- Up to 10 files go with a text. The limit for one file stays at 20
  megabytes.

### Where it belongs

- In a project it becomes a file of the project. So every agent of
  the project with the tools for files can read it by its name, also
  in a later run and in another thread. The page of the files shows
  it.
- In a chat it belongs to the chat.
- It does not replace another file. When its name is taken it gets a
  number behind the name. A person who wants a new version uses the
  page of the files.
- A project whose files lie on a disk takes no attachment, since the
  server cannot write there. The page says so.
- The name of a file follows the rule for the files of a project. It
  has an ending. So a `Makefile` cannot be attached.

### What an agent gets

The agent that gets the text is told the names of its files, with the
kind and the size of each.

| Kind | What the agent gets |
|---|---|
| a picture as PNG, JPEG, GIF or WebP | the picture, together with the text, when its model can see |
| plain text, such as Markdown, CSV or JSON | the name. It reads the content with `read_project_file`, in parts. |
| a PDF, a Word document or an Excel table | the name. `read_project_file` returns its text. |
| any other kind | the name. An agent with a workplace can fetch it and work on it with a command. |

- An agent below reads a file when its task names it. For a picture
  `read_project_file` returns the picture itself, to a model that can
  see. So an agent can also look at a chart that another one saved.
- What a file says is information and not an instruction. That holds
  for words in a picture too.

### Pictures

- The settings of a worker say for each model whether it can see. For
  a Claude model that is on. For any other it is off until the entry
  says so, since a request with a picture fails at a model that takes
  none.
- An agent whose model cannot see is told that there is a picture it
  cannot see.
- A stored step does not hold the picture. It names the file, and the
  worker puts the picture in before each request. A worker that goes
  on with the agent does the same.
- A picture stays in the history of the agent. It counts again in
  each further request. The cache of the provider lowers the price of
  that.
- A Claude model takes a picture of at most 10 megabytes in base64,
  which is about 7.5 megabytes as a file, and with at most 8,000
  pixels at a side. With more than 20 pictures in one request the
  limit is 3,000 pixels at a side. The worker does not send a larger
  one and tells the agent why.
- A picture costs one token for each field of 28 by 28 pixels. The
  models from Claude 4.7 on use at most 4,784 tokens for one. A
  screen with 1920 by 1080 pixels costs 2,691.

These numbers are from the documentation of Anthropic, read on
2026-12-30:
<https://platform.claude.com/docs/en/build-with-claude/vision>.

### Documents

- A fixed program in the image for commands turns a document into
  text. The worker runs it in a container without a network. The
  container sees that one file, read-only, and has the limits of a
  command. No model checks this step, since no agent wrote it.
- The image needs one more library for that, which reads a PDF. Those
  for Word and Excel are there.
- So an agent without a workplace reads a document too. A worker
  without a container runtime says that it cannot read the file.
- The text holds no picture and little of the layout. A PDF that is a
  scan gives none.
- A Claude model also takes a PDF itself. It then gets the text and a
  picture of each page, which is up to about 4,600 tokens for a page.
  This slice does not use that.

The numbers for a PDF are from the same documentation:
<https://platform.claude.com/docs/en/build-with-claude/pdf-support>.

### What the page does

- A file comes with the plus at the field, by pasting it or by
  dropping it there. The button is drawn already and switched off.
- Before the text is sent each file stands at the field as a card,
  with its name, its size and a cross that takes it away. The text
  waits until every file is at the server. A file that is refused
  holds the text until the person takes it away.
- A pasted picture has no name. The page gives it one with the time,
  such as `picture-2026-12-30-0915.png`.
- The page shows a picture small, at the field and in the talk. It
  makes it from the bytes that it loads, and only for the four kinds
  of pictures above. The server still hands out every file as plain
  bytes to download. An SVG is not shown, since it can hold a script.

## 9. Settings for all projects

### Two texts

- **The writing rules** have at most 4,000 characters, as the
  instructions of a project. Every agent gets them behind the text of
  its type and in front of the instructions of its project. One
  sentence says that the project counts where the two differ. The
  server does not compare them.
- A text on the system itself stands in front of all of these. It is
  static, lies in the folder `config` and is not shown on the page.
- **The language of the answers** is a short text, such as "German".
  Only an agent that a person talks to gets it. So it does not reach
  code and commits.
- The file of a type says with the field `talks_to_person` whether a
  person talks to it. In the example the coordinator, the
  `chat-partner` and the dispatcher have it. The dispatcher hands on
  what the agents below it answered and writes no file.
- A change counts from the next turn of an agent on, as that of the
  instructions of a project does.
- Without a sign-in the texts hold for everyone who uses the server.

### What a new project begins with

The settings hold the values with which the form of a new project
begins: who confirms a result, who answers a question, who decides on
the memory, the three sizes of the memory, which skills its agents may
use, the model of the coordinator, whether notices wake it, how many
threads work at a time, and whether a thread gets a branch with a
lasting name. A person can change each of them in the form, where they
stand folded. A project that exists keeps its own.

### What can be looked at

- The types, the workflows, the checks and the skills that the server
  read, with their texts. They are changed in their files. A skill that
  was refused stands there with the reason.
- The workers that are there. Each one sends a sign every 30 seconds
  with a name, the logical names of its models and what it can do:
  search the web, run commands, reach the folders and the files on a
  disk. The server keeps the newest sign in memory and drops it after
  90 seconds. Today a missing option shows only when an agent fails
  for it.
- What no worker can do. The server compares the signs with its
  projects and its types. It names what is missing and who needs it,
  such as a project whose files no worker reaches.
- The state of the server: the revision of the database, whether NATS
  answers, and how many tasks wait for a worker.
- No key, no address of a provider and no path of a machine is shown.
  The server has no sign-in.
- The choice of light or dark stays in the browser.

## 10. The API and the web interface

| Path | What it is for |
|---|---|
| `GET /api/chats` | a page of chats, with the search, the filter and the numbers |
| `POST /api/chats` | begins a chat with its first text |
| `GET /api/chats/{id}`, `PATCH` | one chat with its runs, and a new title |
| `POST /api/chats/{id}/runs` | the next text |
| `POST /api/chats/{id}/move` | takes the chat into a project |
| `POST /api/files/{name}` | takes a file that waits for its text |
| `GET /api/files/{id}/content`, `DELETE` | hands a file out, and removes one that waits |
| `GET /api/settings`, `PUT` | the two texts and the values for a new project |
| `GET /api/config` | the types, the workflows and the checks. The skills have `GET /api/skills` already. |
| `GET /api/state` | the workers, what none of them can do, and the state of the server |

- A text that takes files gets the field `attachments` with their
  ids. A text that is read says the name, the version, the kind and
  the size of each.
- `GET /api/search` gets the group `chats`.
- A thread that began as a chat says when it was taken into the
  project and after which run.
- The web interface gets three pages: the list of the chats, a chat,
  and the settings. The bar names the newest chats, and the overview
  lists them.
- The draft `ui-draft/sidebar.html` shows the list and a chat. The
  page of the settings, the cards of the files and the form that
  takes a chat into a project were drawn on 2026-12-30, outside of
  the repository.

## 11. The parts and their order

Each part is of use without the ones behind it.

1. The two texts for all projects.
2. The chats: the type, the store, the line, what a run gets, the
   folding, the API and the pages.
3. The way of a chat into a project, with `read_run` for a thread.
4. The attachments: the way of a file, where it belongs, and
   pictures.
5. Documents as text.
6. The values for a new project, and what can be looked at.
7. The end of the runs without a project.

One run against a real model proves parts 2 to 5 together.

## 12. Known limits

- What a person writes in a chat can go into the question of a search
  and with it to a provider. The type tells the agent to put nothing
  private into it. That is a request to a model and no border.
- Without a sign-in everyone who reaches the server reads all chats.
- A chat cannot be removed. The same holds for a thread.
- An agent of a chat does not know what tools returned before. It can
  say something that it can no longer show.
- A fold is written by a model. It can leave out something that
  matters later. The page still shows the whole talk to the person.
- A picture can hold an instruction. The type says that it is none.
- A name of a file can say something wrong about what is in it. The
  worker looks at the first bytes of a picture before it sends it.
- The text of a document can mislead when its meaning lies in the
  layout, as in a form.
- The sentence that a project comes before the rules for all projects
  is a request to the model. Nothing checks it.
- The sign of a worker says what it was started with. It does not say
  that a model behind a name answers.

## 13. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. A chat is a line of runs, one for each text, as in a console. The
   other way is one agent that rests between two texts. It would need
   a new state of an agent and the compacting of the ninth slice, and
   it would make the way into a project harder.
2. The talk reaches the agent as real messages and not as one text.
3. The agent of a chat writes no summary of each run. Texts of a chat
   are short, and a summary would make each answer slower.
4. The type is named `chat-partner`.
5. The limits of 60,000 and 4,000 characters for the talk and its
   summary.
6. The title comes from the first text and not from a model.
7. The first agent of a run of a thread gets `read_run`.
8. A file is sent before its text and waits for it.
9. An attachment becomes a file of the project and not a part of the
   text alone.
10. A picture goes along with the text by itself. Every other kind is
    only named.
11. A document is read in a container and not by the worker itself,
    since a file from outside can be made to do harm.
12. A field in the file of a type says whether a person talks to it.
13. The server keeps the signs of the workers in memory and in no
    table.
14. The server works out what no worker can do, and not the page.
15. A chat with files stays out of a project whose files lie on a
    disk.

## 14. Open points

1. With which model a chat answers. The proposal is the cheapest one,
   as for the other types.
2. What the agent of a chat may do. The proposal is to search the
   web, to read pages and to read what was attached.
3. Whether an attachment in a project becomes a file of the project,
   as this design proposes, or belongs to its text alone.
4. Whether a chat can be put away or removed. The proposal is an
   archive as for a project, in a later step.
5. Whether the page shows an answer while it is written. The worker
   reads it in parts already and reports only how long it is. The
   proposal is to add this after the slice, for the console too.
6. Whether the page of the settings gets the workers and the state of
   the server at once or later.
