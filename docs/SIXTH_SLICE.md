# The sixth slice

Written 2026-12-29. This file is the design of the sixth slice of
Officina: the files of a project and context from outside. The slice
is built. [Section 15](#15-what-the-build-showed) says where the build
differs from the text before it. It follows the fourth slice in
[FOURTH_SLICE.md](FOURTH_SLICE.md) and the fifth in
[FIFTH_SLICE.md](FIFTH_SLICE.md). [PROJECT_LEVEL.md](PROJECT_LEVEL.md)
draws the picture that they belong to. [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is the design for this slice. It is not a decision for the project.
[Section 13](#13-choices-of-this-design) lists the choices that this
design made on its own. [Section 14](#14-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. The files of a project](#5-the-files-of-a-project)
- [6. The workplace of an agent](#6-the-workplace-of-an-agent)
- [7. How an agent uses the files](#7-how-an-agent-uses-the-files)
- [8. Folders and links](#8-folders-and-links)
- [9. Documents, tables and charts](#9-documents-tables-and-charts)
- [10. A provisional search of the web](#10-a-provisional-search-of-the-web)
- [11. Requests, the API and the web interface](#11-requests-the-api-and-the-web-interface)
- [12. Known limits](#12-known-limits)
- [13. Choices of this design](#13-choices-of-this-design)
- [14. Open points](#14-open-points)
- [15. What the build showed](#15-what-the-build-showed)

## 1. What is decided

Decided on 2026-12-28:

- A worker reaches the system through NATS alone. The server alone
  writes to PostgreSQL. The browser talks to the server alone.
- A worker on another machine gets no direct access to the database.

Decided on 2026-12-29:

- Where results that are not code are stored is a setting. The first
  two places are a disk and the server. Since 2027-01-01 every
  project keeps its files at the server, and there is no disk for
  them.
- A shell command of an agent runs in a container. It has no access
  to the network, unless the type of its agent allows it.
- Agents work on a copy of a repository, not on the working state of
  a person.
- For now the image of the sandbox does not get the tools of many
  languages.
- The image of the sandbox gets libraries that make documents,
  tables and charts.
- An agent can search the web. A provisional tool for it is built
  first. How the search works in the end is open.
- Text and small files of a project belong in a repository. Large
  files that are no text belong in the files of the project.

No decision names the files of a project or folders and links as
context. Both are ideas in [IDEAS.md](IDEAS.md), section 10.

Settled for this design on 2026-12-29, for now:

- An agent gets a workplace of its own. A copy of a repository is
  one part of it. A place for work in between is another.
- The part with the copy is named after the working copy, not
  after the repository.
- What an agent wants to keep in mind over a long run lies at the
  server, in the memory of that agent, and not in its workplace.
  The seventh slice builds it.
- The part for work in between is named `temp`.
- A workplace has a limit of size. Its number is open.
- Work in between does not reach the next run of a thread.

## 2. Where the system stands

This is the state before the slice was built.

- A run leaves an answer and, when an agent changed files of a
  repository, a branch. Nothing else lasts.
- An agent writes a file only in a working copy, and a working copy
  is a clone of a repository. A project without a repository gives
  its agents no place to write.
- An agent reads the files of one repository. It reads no other
  folder and nothing from the network.
- The image of the sandbox holds Git, Python and a tool for Python
  packages. A command has no network, so it installs nothing.
- An agent has no place for work in between. A command can write
  to the folder for temporary files of its container. That folder
  lies in memory, holds 256 megabytes and is gone with the
  container. The tools for files do not reach it, and no type is
  told of it.
- At the end of an agent everything in its copy is committed. A
  note or a file in between that lies there becomes part of the
  branch.

## 3. What the slice does

1. A project has files of its own. They hold results that agents
   made and papers that a person put there.
2. An agent saves a result to the files of its project. The next run
   and every other thread of the project can read it.
3. An agent gets a workplace of its own. It holds the copy of the
   repository, when there is one, and a place for work in between
   that does not become part of a branch. In a project without a
   repository it holds that place alone.
4. A person puts a paper into the files of a project and takes a
   result out, both in the web interface.
5. A project names folders. Its agents read them. Since 2027-01-01 a
   project names no folder of a worker.
6. A project names links. Its agents read what lies behind them.
7. An agent makes a document, a table or a chart with a command
   and saves it to the files of its project.
8. An agent whose type allows it searches the web with a
   provisional tool.

## 4. What it leaves out

- A command that sees a folder of the project. A folder is read with
  the tools for reading alone.
- An address that an agent makes up. It reads the links of its
  project and what a search returned.
- A tool that reads a document or a table of an office program as
  text. An agent reads one with a command.
- A project with several repositories.
- A check of a file for secrets or for harmful content.
- Files that are kept in step with a store outside Officina.
- The memory of a project.

## 5. The files of a project

[THIRTEENTH_SLICE.md](THIRTEENTH_SLICE.md) parts these files into what a
person gave and what agents made. It also lets an agent look at a
picture and read a document. It is built.

### What a file is

- A file of a project has a name, a size and a kind. The name is one
  word with an ending. It is no path.
- A file knows where it came from: the run and the thread that saved
  it, or the person who put it there.
- Saving under a name that exists makes a new version. The earlier
  versions stay. A reader gets the newest one unless it asks for
  another.
- A file has a limit of size, and so have the files of a project
  together. The limit for one file in this design is 20 megabytes.
- A person can remove a file with all its versions. An agent cannot.

### Where the files lie

The place is a setting of the project. There are two places.

- **The server.** The server keeps the files. A worker hands a file
  to the server and gets one from it through the messaging. A person
  loads a file up and down in the web interface.
- **A disk.** A worker is started with a folder for files. The files
  of a project lie below it. The server keeps the list of them and
  not their content. So the web interface shows the list and cannot
  hand a file out or take one in. A person works with the folder
  itself.

### A repository and the files side by side

- The two places have different uses. A repository holds the work
  that goes on: text and small files, under version control, handed
  from agent to agent and from run to run as commits. The files of
  a project hold large files that are no text, results that a
  person takes out, and papers that a person puts in.
- A project that names no repository can ask for one that the
  system makes. A worker makes it in its folder of repositories
  when the first run of the project begins, with one empty commit.
  From then on it is a repository as every other.
- A project can still have no repository at all. Its agents then
  have a workplace without a working copy.
- In a repository that the system made, a file above 10 megabytes
  is not committed. The agent is told so and saves it to the
  files of the project. A repository that a person brought has no
  such limit unless the project sets one.

## 6. The workplace of an agent

Nearly every part of the system is an agent. So the place where
work is done belongs to the agent and not to a repository.

### What it is

- A workplace is one folder at the worker that belongs to one
  agent. It lies below the folder for copies that a worker is
  started with.
- It has parts, each a folder of its own.

| Part | What lies there |
|---|---|
| `working-copy` | The copy of the repository, when the project has one and the type of the agent works in a copy. What lies here becomes the branch. |
| `temp` | Work in between: preparations, what a program wrote, files that were fetched from the project. Nothing of it becomes part of a branch. |
| `skills` | The files of the skills that the agent loaded. The seventh slice fills it. |

- A container sees the workplace as its one folder from outside. A
  command begins in `working-copy`, or in `temp` when there is no
  repository.
- The folder for temporary files of the container stays as it is.
  It is for what a program puts there by itself.
- A command can replace a part by a link that leads out of the
  workplace, since the parts lie inside the mount. So the worker
  looks at each part before its own tools use it and refuses a
  link.
- The copy of a repository lies one level deeper than today. The
  mount of the container and the folder in which commands begin
  change with it. What a branch holds does not change.

### Who gets one

- Today the type of an agent says where its agent works: in no
  working copy, in one of its own or in that of its parent. The
  setting keeps its three values and now speaks of the workplace.
  Its name in the file of a type changes with it, from
  `working_copy` to `workplace`. A file with the old name is
  refused.
- In a project without a repository a type with a workplace keeps
  its tools for files and its commands. Whether a command there
  has a network follows the type, as everywhere.
- A workplace of its own holds `working-copy` when the project has
  a repository. In a project without one that part is missing.
- An agent that works at the place of its parent shares the
  working copy and the part for work in between. So a reviewer
  sees what the engineer prepared.
- A long result, such as a long list of findings, goes into a
  file and not into the answer. The answer names the file. An
  agent at the place of its parent writes it into the shared
  part for work in between. Every other agent saves it to the
  files of the project.
- A type that only hands work on needs no workplace and gets none,
  as today.
- A workplace gets a container when the type of its agent runs
  commands, as a working copy does today.

### How an agent uses it

- The tools for files take a place beside a path: the repository,
  the part for work in between, or a folder of the project as
  section 8 says. Without a place a path lies in the repository,
  or in the part for work in between when there is no repository.
  So the types of today work unchanged.
- An agent with a workplace is told of its parts with its task:
  where the repository lies, where work in between belongs, and
  that the repository alone becomes the branch.

### Notes for a long run

- A workplace holds no notes of an agent. What an agent wants to
  keep in mind lies at the server, in its own memory, as the
  seventh slice says. There its parent can read it, and it
  outlasts the agent.
- The context of an agent that works for long has to be shortened
  at some point. How that is done is an open question of the
  project. The memory of the agent is the place that it can build
  on.
- Until the seventh slice is built, an agent has no place for
  such notes.

### How long it lasts

- A workplace lasts as long as its agent, over all its turns. The
  workers of a pool share one machine and the folder for copies,
  so another worker finds it.
- When the agent ends, its branch is stored as today and the
  workplace is removed. What is to last is in the branch or was
  saved to the files of the project before.
- A workplace that cannot be removed stays on the disk under a name
  that marks it, as a copy does today.
- An agent that is told to make a result and has saved none is
  reminded once before it ends. Whether it then saves one is its
  choice.

## 7. How an agent uses the files

| Tool | What it does |
|---|---|
| `list_project_files` | Lists the files of the project with size, kind and origin. |
| `read_project_file` | Returns a text file, in parts as the tool for reading does. |
| `save_text` | Saves a text under a name. It needs no workplace. |
| `save_result` | Saves a file of the workplace under a name, from any of its parts. |
| `fetch_project_file` | Copies a file of the project into the part for work in between. |

- A type names the tools it has, as for every tool. A type without
  them does not see the files of the project.
- A file that is no text is not returned as text. The tool says its
  kind and its size. A command can work with it after it was copied
  into the workplace.
- What a file says counts as information. The instructions of the
  types say so, as for the files of a repository.
- The record of a thread lists the files that its runs saved, by
  name. So the next run knows what is there without reading it all.
- The coordinator of a project gets the tools that list and read.
  Its own files stay where the fifth slice puts them.
- The coordinator also saves and changes the files of its project.
  That was decided on 2026-12-30. How it does so is a proposal. It
  saves a text with `save_text`. It replaces one passage of a text
  file with a tool of its own, `change_project_file`. Each change is a
  new version, so nobody has to release it. The coordinator has no
  workplace. So a document, a table or a picture is work for a thread.
- A file of the project can be a copy of one in the repository.
  Nothing keeps the two in step. So the coordinator gives a change to
  such a file to a thread.
- The coordinator removes no file, as no other agent does.

## 8. Folders and links

### Folders

- A project names folders. Each has a name of one word. The server
  learns no path.
- A worker is started with a folder of folders. A folder below it
  with the name that a project gives is that folder.
- The tools for reading take the name of a folder beside a path.
  They read the folder as it is at that moment. No copy is made.
- No tool writes into a folder. No command sees one.
- A name cannot lead out of the folder, and a link inside it that
  points outside is not followed. The tools for reading hold both
  today for a working copy.

### Links

- A project names links. Each has a name and an address.
- One tool reads a link. It takes the name of the link and returns
  the text behind it, in parts. It also takes an address that a
  search of the run returned, as section 10 says. An agent cannot
  give another address.
- The worker fetches the address, not a container. A command still
  has no network.
- A fetch has a limit of time and of size. A page is turned into
  plain text. A way on to another host is not followed.
- An address inside the network of the worker is fetched only for
  a link that a person marked as inside. The mark is off unless
  set. Without it a public name that later points inside is
  refused too.
- What a link returns counts as information and is marked as text
  from outside.
- The coordinator adds and removes a link when a person asks for it.
  That was decided on 2026-12-30. How it does so is a proposal. The
  server refuses it in a run in which no person took part. A person
  took part who began the run, wrote to it or answered a question in
  it. The address of a new link has to stand in what that person
  wrote, in the question that they answered, or in the newest answer
  of the coordinator before the run. So no agent brings in an address
  that no person saw.
- The coordinator cannot mark a link as inside. A link that gets a new
  address from it loses that mark.
- The console shows every link that the coordinator added or removed.
- The root README says under what reaches other machines that a
  worker fetches the links that a project names.

## 9. Documents, tables and charts

- The image of the sandbox gets libraries for Python that write and
  read documents and tables of an office program and that draw
  charts. They are installed when the image is built, each in a
  fixed version. A command still has no network.
- An agent makes such a file with a command in its workplace: it
  writes a short program and runs it. The program and the file
  belong to the part for work in between, unless the file is to be
  part of the repository. Then it saves the file with
  `save_result`.
- An agent reads such a file in the same way. It copies the file
  into its workplace and runs a program that prints what it needs.
- So a type that makes documents needs a workplace and the tool
  for commands. The check before a command holds as for every
  command.
- Which libraries come in is settled when the slice is built. The
  first ones are one for documents, one for tables and one for
  charts.

## 10. A provisional search of the web

This section is provisional as a whole. How the search works in the
end is open.

### What the framework brings

Read in the installed version 2.85.0 of Pydantic AI on 2026-12-29:

- A search that runs at the provider of the model. The list of
  providers that support it names Anthropic. The worker then
  contacts no further machine. Whether the gateway passes it on was
  not tried.
- Tools that ask a search service from the machine of the worker.
  Each needs a package that is not installed, and some need a key.
- A tool that fetches a page and turns it into text. It needs
  packages that are not installed. It refuses addresses inside the
  network unless told otherwise, and it takes a list of hosts and
  limits of time and size.

### What a trial showed

A trial with three searches ran on 2026-12-29, with the cheapest
Claude model.

- The search at the provider works through the gateway, with the
  key that a worker has. Nothing at the gateway had to change, and
  no new package came in.
- Our code sees the question that the model searched for and the
  list of results, each with a title and an address. The text of
  a result comes encrypted. Readable text is what the model
  writes, with the passages it quotes and their addresses.
- One search cost about 1.2 cents by the count of the gateway.
  That is about as much as the whole run of the fourth slice
  against a real model. The results count as input of the model.
- Two pages that a search returned became readable text with the
  standard library alone. A page that a script builds in the
  browser was not tried.
- The framework holds a guarded download. It refuses addresses
  inside the network and limits time and size. It lies in a
  module whose name marks it as private, so it can change with a
  release.
- A library for the provider takes an address and headers from the
  environment of its process by itself. In the trial a credential
  of the shell reached the local gateway that way, in one request
  that failed.

### The tool

- One tool searches the web. It takes a question. It returns lines
  that a model wrote from the results, each with its source, and
  the list of titles and addresses.
- A search is a request of its own to a model that the settings
  name, with the search of the provider as its only tool. It is
  not a tool of the model of the agent. So an agent on any model
  can search, each search is counted, and the agent with its tools
  does not read the raw results.
- A type names the tool, as every tool. A type without it does not
  search. A setting of the worker switches the search on and says
  which way it uses. Without the setting no agent searches.
- An agent reads a page that a search of its run returned, with
  the tool that reads a link. It reads no other address.
- A page is fetched with the guarded download of the framework,
  enclosed in one module. When that part is missing, no page is
  read. A way on is followed on the same host alone.
- The limits for a turn are 3 searches and 5 pages. A page has 15
  seconds and 2 megabytes. An agent gets 20,000 characters of a
  page at a time.
- A worker builds each request to a model from its own settings
  alone. An address, a key or a header in the environment of its
  process that the settings do not name reaches no request.
- Every search shows in the timeline with its question, so a
  person sees what left the system.
- What a search returns counts as information and is marked as
  text from outside.
- The root README says under what reaches other machines who is
  asked in a search.

### What is built and what a run showed

The provisional search was built first, on 2026-12-29. One run
against a real model was made the same day,
with the cheapest Claude model for the agent and for the search.
The agent searched once and read one page. The run took 12
seconds. The gateway counted about 1.3 US cents for it, of that
about 1.2 cents for the search. These figures were not checked a
second time.

Known limits of the search:

- Only the search of one provider, Anthropic, is built. The way
  directly to that provider was not tried against it.
- An address of a page counts only in ASCII.
- A page that a script builds, or a PDF, gives no text.
- The guarded download is a private part of the framework. When a
  release takes it away, no page is read.
- A worker with older code does not know the search. The number of
  the contract does not tell such a worker from a new one, because
  no existing event changed.

## 11. Requests, the API and the web interface

### Between server and worker

- Requests hand a file to the server, get one from it and list the
  files of a project. A file larger than one message goes in parts.
- A trial of 2026-12-29 measured the ways. Parts of 500 kilobytes,
  one request and reply after another in the form of every other
  request, took about a quarter of a second for 20 megabytes each
  way. The store for objects of the messaging was not faster on
  the way down, and a worker would need wider rights for it. So
  the parts go by request and reply and lie as rows in the
  database.
- In a project whose place is a disk the worker reports each file it
  saved, with name, size and origin.
- A task names the place for files of its project and the folders
  and links that the project has.

### The API

- Files: list those of a project, load one up, load one down, list
  its versions, remove it.
- Projects: set the place for files, and enter and remove folders
  and links.

### The web interface

- The page of a project shows its files with size, origin and time,
  and takes a paper. It shows its folders and links and takes new
  ones.
- The page of a thread shows the files that its runs saved.
- A file is handed to the browser as a download. It is not shown as
  a page. A file that an agent made could hold a script.

## 12. Known limits

- An agent makes a document by writing a program for it. A small
  model can fail at that where it would fill in a form.
- The question of a search leaves the system. An agent that was
  led astray can put into it what it read. The limit of searches
  and the timeline make that visible and do not prevent it.
- A search costs about 1.2 cents. Three searches in a turn cost
  more than a whole small run. Nothing limits the searches of a
  run as a whole.
- The search is tied to one provider. Another model for the agent
  does not change that.
- A page that a script builds in the browser gives little or no
  text.
- A file can hold a secret that an agent found, and nothing checks
  for that. A person can remove the file.
- A link returns text from outside. An instruction in it can reach
  the agent. The mark as text from outside is a filter and no border.
- A link that a person marked as inside reaches an address inside
  the network of the worker. That is the choice of that person. No
  agent can set the mark. The coordinator alone can enter a link, when
  a person asks for it.
- A command that replaces a part of the workplace by a link at the
  very moment a tool uses it is not caught. The same holds today
  for a folder inside the copy.
- A folder is read as a person left it, in the middle of a change as
  well.
- In a project whose place is a disk, every worker needs the same
  folder, and the web interface hands no file out.
- The files of a project have no rights of their own. Every agent of
  the project with the tools reads all of them.
- An agent chooses what it saves. A result that it did not save is
  gone with its workplace.
- Work in between does not reach the next run of a thread. Each
  agent starts with an empty part for it.
- The part for work in between can hold what an agent read. It is
  removed with the workplace. When that fails it stays on the
  disk.
- The limit for the size of a workplace has no number yet.

## 13. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The place for files is a setting of the project, not of the whole
   system.
2. An agent saves a result with a tool. Nothing is kept by itself.
3. A file keeps its earlier versions.
4. A person removes files. An agent does not.
5. A workplace has fixed parts with fixed names, and the copy of a
   repository is one of them. The part for work in between is
   named `temp`.
6. A folder is read in place and is not copied. No command sees it.
7. An agent reads the links that its project names, and no other
   address.
8. The worker fetches a link, not a container.
9. A file reaches the browser as a download and is not shown as a
   page.
10. With a disk as the place, the server keeps the list alone.
11. An agent makes a document with a command and a library, not
    with a tool of its own.
12. The search is off unless a setting of the worker and the type
    of the agent both allow it.
13. An agent reads the pages that a search of its run returned and
    no other address.
14. An agent that works at the place of its parent shares the part
    for work in between.
15. A path without a place lies in the repository.
16. A repository that the system makes is an option of a project
    and not the rule.
17. The limit of 10 megabytes for a file in such a repository.

## 14. Open points

1. How the search of the web works in the end: who is asked, what
   a question may hold, and whether it passes a check as a command
   does.
2. Whether it is enough that the web interface hands no file out
   when the place is a disk.
3. Whether a command is to see a folder of the project.
4. Whether the limit of 20 megabytes for a file holds.
5. Whether the name of a folder and the place where it lies are to
   be parted, as for a repository.
6. Which number the limit for the size of a workplace gets.
7. Whether a project gets a place for programs and the like that
   several runs use again. Work in between does not last. One
   way is the files of the project, where saving makes a new
   version and changes no earlier one.
8. How the web interface shows the files of a repository. The
   direction of 2026-12-29 is that it does, without building Git
   anew: the files of a branch and their content for reading, and
   no more. The server holds no repository, so today it shows a
   branch and a commit and no content. A worker would have to hand
   the content to the server.

## 15. What the build showed

The slice was built on 2026-12-29 and 2026-12-30. Where this section
and a section before it differ, this section says what is built.

### What was settled while building

1. Nothing limits the size of a workplace. The number that section 1
   leaves open was not set.
2. The files of a project have at most 1000 megabytes together, over
   all versions.
3. A place for files can be changed only while the project has no
   files.
4. On a disk the first version has its plain name, such as
   `fees.csv`, and the next one is `fees (2).csv`. Two names that
   differ in small and large letters alone are refused there. A paper
   that a person puts into the folder counts as a file of the
   project.
5. The list at the server holds what agents saved on a disk, and not
   what a person did in the folder.
6. A project has up to 20 folders and up to 20 links.
7. The setting of the limit for a file in a repository that a person
   brought is not built. Only a repository that the system made has
   the limit of 10 megabytes. A hook in each copy refuses the commit.
   An agent can go around the hook, and nothing looks at its commits
   again.
8. A sixth tool was added. `write_in_temp` writes one text into the
   part for work in between. The type that checks a change has it. It
   changes no file of the repository, and it can hand over a long
   list.
9. The reminder before the end of an agent is an event of its run. It
   costs one more request to the model.
10. The server hands a worker the files of a project only for an
    agent whose turn that worker has, and only when the type of the
    agent names one of the tools.
11. The image of the sandbox got three libraries: `python-docx`,
    `openpyxl` and `matplotlib`. They belong to the Python of the
    image, and the environment of a repository does not see them. The
    image grew from 386 to 658 megabytes.

### What was tried

- Tests with models that stand in for a real one play the whole way
  through: a run saves a file, the next run finds it in its record,
  and an agent without a repository works in an empty folder. They do
  so with the files at the server and on a disk.
- With a real model agents searched the web, and they worked in a
  workplace with a repository and without one.
- The whole was run twice against real models.

### The whole against real models

Both runs were made on 2026-12-30, in a project without a repository.
The project had a file with 30 days of a car park, a folder with rules
for reports and a link to a page. The goal was a table and a chart by
these rules, and two sentences on the page behind the link. The
coordinator used Claude Opus 5.6. All other agents and the judge used
the cheapest Claude model.

1. The first run found a gap. An agent that hands work on was not told
   which folders and links its project names, nor that the project can
   have files. The agents of both threads asked a person about them
   and spawned nobody. The run was stopped after ten minutes and cost
   0.16 dollars. Such an agent is now told the names, and what each
   type of agent can read.
2. The second run had all three files after 53 seconds. Two threads
   worked side by side. Seven agents made 23 requests to their models,
   with 128,150 tokens in and 11,086 out. The judge took 5,079 in and
   996 out besides. The run cost 0.16 dollars.

The sums of the table were compared with its source, and the chart was
looked at, both without an agent. Both were right.

The coordinator asked for the month first, as the goal wanted it. At
the end it asked a person to look at the chart, since no agent can see
a picture. [ELEVENTH_SLICE.md](ELEVENTH_SLICE.md) proposes a way for
that.

Two things were not tried with a real model: files that lie on a disk,
and a later run that goes on with a file of an earlier one.
