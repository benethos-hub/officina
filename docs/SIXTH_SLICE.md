# The sixth slice

Written 2026-12-29. This file is the design of the sixth slice of
agent-xt: the files of a project and context from outside. It is a
proposal. Nothing of it is built. It follows the fourth slice in
[FOURTH_SLICE.md](FOURTH_SLICE.md) and the fifth in
[FIFTH_SLICE.md](FIFTH_SLICE.md). [PROJECT_LEVEL.md](PROJECT_LEVEL.md)
draws the picture that they belong to. [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [CLAUDE.md](../CLAUDE.md) what is decided.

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
- [5. The files of a project](#5-the-files-of-a-project)
- [6. A workplace without a repository](#6-a-workplace-without-a-repository)
- [7. How an agent uses the files](#7-how-an-agent-uses-the-files)
- [8. Folders and links](#8-folders-and-links)
- [9. Requests, the API and the web interface](#9-requests-the-api-and-the-web-interface)
- [10. Known limits](#10-known-limits)
- [11. Choices of this design](#11-choices-of-this-design)
- [12. Open points](#12-open-points)

## 1. What is decided

Decided on 2026-12-28:

- A worker reaches the system through NATS alone. The server alone
  writes to PostgreSQL. The browser talks to the server alone.
- A worker on another machine gets no direct access to the database.

Decided on 2026-12-29:

- Where results that are not code are stored is a setting. The first
  two places are a disk and the server.
- A shell command of an agent runs in a container. It has no access
  to the network, unless the type of its agent allows it.
- Agents work on a copy of a repository, not on the working state of
  a person.
- For now the image for commands does not get the tools of many
  languages.

No decision names the files of a project or context from outside.
Both are ideas in [IDEAS.md](IDEAS.md), section 10.

## 2. Where the system stands

- A run leaves an answer and, when an agent changed files of a
  repository, a branch. Nothing else lasts.
- An agent writes a file only in a working copy, and a working copy
  is a clone of a repository. A project without a repository gives
  its agents no place to write.
- An agent reads the files of one repository. It reads no other
  folder and nothing from the network.
- The image for commands holds Git, Python and a tool for Python
  packages. A command has no network, so it installs nothing.

## 3. What the slice does

1. A project has files of its own. They hold results that agents
   made and papers that a person put there.
2. An agent saves a result to the files of its project. The next run
   and every other thread of the project can read it.
3. An agent in a project without a repository gets a workplace: an
   empty folder, with a container when its type runs commands.
4. A person puts a paper into the files of a project and takes a
   result out, both in the web interface.
5. A project names folders. Its agents read them.
6. A project names links. Its agents read what lies behind them.

## 4. What it leaves out

- Documents and tables of an office program, and pictures that a
  library draws. The image for commands holds no library for them.
  Section 12 names this as an open point.
- A command that sees a folder of the project. A folder is read with
  the tools for reading alone.
- A search on the web, and a link that an agent picks by itself.
- A project with several repositories.
- A check of a file for secrets or for harmful content.
- Files that are kept in step with a store outside agent-xt.
- The memory of a project.

## 5. The files of a project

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

## 6. A workplace without a repository

- Today the type of an agent says where its agent works: in no
  working copy, in one of its own or in that of its parent. This
  stays.
- In a project without a repository a working copy of its own starts
  as an empty folder. It gets a container as a working copy does
  today, when the type of the agent runs commands.
- Such a workplace has no branch. When its agent ends, the folder is
  removed. What is to last was saved to the files of the project
  before.
- An agent that is told to make a result and has saved none is
  reminded once before it ends. Whether it then saves one is its
  choice.

## 7. How an agent uses the files

| Tool | What it does |
|---|---|
| `list_project_files` | Lists the files of the project with size, kind and origin. |
| `read_project_file` | Returns a text file, in parts as the tool for reading does. |
| `save_text` | Saves a text under a name. It needs no workplace. |
| `save_result` | Saves a file of the workplace under a name. |
| `fetch_project_file` | Copies a file of the project into the workplace. |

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
  the text behind it, in parts. An agent cannot give an address of
  its own.
- The worker fetches the address, not a container. A command still
  has no network.
- A fetch has a limit of time and of size. A page is turned into
  plain text. A way on to another host is not followed.
- What a link returns counts as information and is marked as text
  from outside.
- The root README says under what reaches other machines that a
  worker fetches the links that a project names.

## 9. Requests, the API and the web interface

### Between server and worker

- Requests hand a file to the server, get one from it and list the
  files of a project. A file larger than one message goes in parts.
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

## 10. Known limits

- An agent makes what Python alone can make: text, tables as text
  with separators, drawings as text. It makes no document of an
  office program.
- A file can hold a secret that an agent found, and nothing checks
  for that. A person can remove the file.
- A link returns text from outside. An instruction in it can reach
  the agent. The mark as text from outside is a filter and no border.
- A link to an address inside the network of the worker is fetched
  as every other. A person entered it, so it is that person's
  choice. An agent cannot enter one.
- A folder is read as a person left it, in the middle of a change as
  well.
- In a project whose place is a disk, every worker needs the same
  folder, and the web interface hands no file out.
- The files of a project have no rights of their own. Every agent of
  the project with the tools reads all of them.
- An agent chooses what it saves. A result that it did not save is
  gone with its workplace.

## 11. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. The place for files is a setting of the project, not of the whole
   system.
2. An agent saves a result with a tool. Nothing is kept by itself.
3. A file keeps its earlier versions.
4. A person removes files. An agent does not.
5. A workplace without a repository is the working copy of today
   with an empty start.
6. A folder is read in place and is not copied. No command sees it.
7. An agent reads the links that its project names, and no other
   address.
8. The worker fetches a link, not a container.
9. A file reaches the browser as a download and is not shown as a
   page.
10. With a disk as the place, the server keeps the list alone.

## 12. Open points

1. Whether the image for commands gets libraries for documents,
   tables and charts. Without them an agent makes text formats
   alone. The decision that the image stays narrow speaks of the
   tools of many languages and not of such libraries.
2. Whether it is enough that the web interface hands no file out
   when the place is a disk.
3. Whether an agent reads only the links that a project names, or
   also searches the web.
4. Whether a command is to see a folder of the project.
5. Whether the limit of 20 megabytes for a file holds.
