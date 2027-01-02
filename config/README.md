# Agent types, skills, checks and workflows

The folder `agent-types` holds one Markdown file for each type of agent, the
folder `checks` one for each check, and the folder `workflows` one for each
workflow. The folder `parts` holds one for each text that agents of several types share.
The folder `skills` holds one folder for each skill. The file `system-prompt.md` holds
what every agent is told about the system. This file and the folders `checks`, `parts`
and `skills` may be missing. The server reads the files at its start. After a change it
has to be started again. An agent that is under way keeps its type, its workflow and its
check as they were when it began. The text on the system, the shared parts, the skills
and the descriptions of other types and of the workflows it gets anew with its next turn.

A file begins with a head in YAML between two lines of three dashes. The text
after it holds up to 16,000 characters. A skill has limits of its own.

An agent gets more than the text of its type. This prints how many characters it gets in
all before it has done anything, for each type of the example:

```
uv run python tests/size_of_types.py
```

## The text on the system

The body of `system-prompt.md` goes to every agent, also to the coordinator and to one
that the server started by itself. The model that judges a command is no agent and does
not get it. The head holds the field `description` alone, for whoever reads the file. A
file with another field, without a text or with more than 16,000 characters stops the
start of the server.

An agent gets its texts in this order: the system, its type, the shared parts, the
writing rules and the language that are set for all projects, the text that the user of
the run wrote for the own agents, and the instructions of the project. What else holds for
its run follows. An agent with a working copy also gets the file `AGENTS.md` of the
repository, with its first message. The README of the package `worker` says how far it
counts. The web interface shows the text on the system nowhere, and no answer of the API
holds it.

The text says what is an instruction to an agent and what is information. That does not
keep every model from following what it reads.

## Where a sentence belongs

The files of this folder are one part of what an agent reads. Its tools and the worker
say the rest. So that nothing stands twice, each sentence has one place:

| A sentence holds for | It stands in |
|---|---|
| every agent | `system-prompt.md` |
| every agent with a certain tool or right, such as commands, a network or a remote | a shared part |
| one type: who it is, what it leaves to others and what its answer holds | the file of the type |
| one way of working, step by step | the workflow |
| one kind of work, whoever does it | the skill |
| what a command may do | the check |
| the use of one tool | the description of the tool, in the package `worker` |
| one run, such as its branch or who confirms a result | the text that the worker adds |

## Agent types

The text holds the instructions of the agent.

| Field | Meaning |
|---|---|
| `name` | the name of the type |
| `description` | one sentence for the agent that chooses a type |
| `model` | the logical name of its model. The settings of the worker say what stands behind it. |
| `effort` | how much work the model puts into its answers: `low`, `medium`, `high`, `xhigh` or `max`. May be left out. |
| `tools` | the names of its tools: `read_file`, `list_folder`, `write_file`, `change_file`, `write_in_temp`, `run_command`, `search_web`, `read_page`, `list_project_files`, `read_project_file`, `fetch_project_file`, `save_text`, `change_project_file`, `save_result`, those for the memory and those of the coordinator, which both stand below. May be left out. |
| `spawns` | the names of the types it may spawn. May be left out. |
| `workflows` | the names of the workflows that its agents are told of. Each needs a lead that stands in `spawns`. Without the field they are told of all such workflows, and with `[]` of none. |
| `workplace` | where the agent works: `own`, `parent` or `none`. Without it `none` holds. A file with the earlier name of the field, `working_copy`, is refused. |
| `keeps_work` | `false` when what the agent changes in a copy of its own does not count. It then comes neither into the repository nor into the thread. Files that the agent saves in the project stay. An agent in the workplace of the agent above it takes over what holds there. Without the field the work counts. |
| `network` | `true` when its commands may reach the network. Without it they may not. One that a fixed rule allows does not reach it either. |
| `remote` | `true` when its commands work with the Git remote of the project. It needs the tool `run_command` and `network`. Without it an agent has no remote. In a project that names none it has none either. |
| `checks` | the name of the check for its commands |
| `memory` | how far the agent reads in the memory: `all`, `parent`, `own` or `none`. The section on the memory says what holds without it. |
| `talks_to_person` | `true` when a person reads what its agents answer. They get the language that is set for all projects. Without it they are told of none. |
| `skills` | the names of the skills its agents may use, or `all`. Without it they have none. The section on skills says more. |

The effort covers the whole answer of a model, its thinking and its calls of tools
included. It is no fixed limit. Without the field nothing is asked for, and the model
works as its provider has set it. For Claude Haiku 5.5, Sonnet 5.6 and Opus 5.6 that is
the same as `medium`. With `low` a model can skip a search or a check in a long task.
`xhigh` and `max` cost the most. A model takes a level when it is a Claude model that is
asked with the protocol of Anthropic, or when its entry in the settings of the worker
lists the level. Otherwise the agent works with the level that the entry names in its
place, or without one. The worker then writes one warning into its log. The [README of
the worker](../packages/worker/README.md) describes the entries.

An agent can ask the level above a question. That is the agent that spawned it, or a
person for the first agent of a run. Nobody can be asked in a chat, in a run that folds
the conversation of a console, and in the runs that the server begins for the directory of
a memory, for bringing a result in and for a request to merge.

### The first agent of a run

In a thread the first agent has the type `dispatcher`, unless the request that starts
the run names another one. The web interface names none. A type that works in the
workplace of the agent above it cannot be the first.

The first agent of a later run in a thread gets a record of the runs before it, and the
tool `read_run`, whatever the file of its type says. The agents below it do not get the
record. So an agent that hands work on has to pass on what matters from it.

The server starts some agents by itself, and it finds their types by these names:

| Type | When it is started |
|---|---|
| `coordinator` | in the console of a project, unless the project names another type |
| `chat-partner` | in a chat |
| `directory-writer` | when the lines of the entries of a project do not fit into the directory that comes with a task |
| the `lead` of the workflow `bring-together` | when the confirmed result of a thread and the branch that threads start from hold different work |
| the `reviewer` of that workflow | when what the lead did has to be checked |
| the `lead` of the workflow `request-to-merge` | when a result is confirmed in a project that names the product of its Git server |

- Without `directory-writer` an agent gets as many lines as fit. This one has no tool
  beside the one that ends its run, whatever its file says.
- A folder without the workflow `bring-together` is fine. A result then stays beside the
  branch when that one holds other work. The [README of the
  server](../packages/server/README.md#when-the-branch-holds-other-work) says what
  follows from each end.
- A folder without the workflow `request-to-merge` opens no request. Its lead needs a
  workplace of its own. The [README of the
  server](../packages/server/README.md#when-the-project-names-its-git-server) says what
  the agent has in such a run, whatever its type says. No agent merges a request.
- No agent is offered these two workflows, and none can name them when it spawns.

The server does not start without `dispatcher`, `coordinator` and `chat-partner`. Nor
does it when a type or a workflow names a type that does not exist. The agents of the
last four rows end such a run with a tool that they have there alone. So no type of the
example spawns `directory-writer`, `integrator`, `integration-reviewer` or
`request-writer`. A request over the API can name them for a run of a thread, and nothing
refuses that.

### Agents that spawn others

An agent whose type names others in `spawns` can hand them parts of its task. It
waits until all of them have ended, and goes on with their results. Those that it spawns
in one answer work at the same time, each on a free worker. An agent that waits holds no
worker. With fewer workers they work one after another.

What a new agent with a workplace of its own begins with depends on the one that spawns
it.

- **It has a workplace of its own.** The new agent gets a copy that is made from its last
  commit. The work comes back into that workplace as a branch, and the answer names it. The
  agent merges the branch, or has another one do so. A branch that nobody merged is kept in
  the repository of the project, beside the work, and the page of the run names it.
- **It has none, as the dispatcher.** The new agent begins with the state at the start of
  the run, or with the work of an agent that has finished, when it names one. Several can
  begin with the work of the same one. Each of them then gets a branch of its own. The
  branch of the run goes on with the one that ends first, and nothing brings the others
  together.

The settings of the server limit how many agents a run has, how deep its tree
becomes and how many requests to a model one turn makes. When an agent ends,
every agent below it that still works or waits is stopped.

### The coordinator of a project

Every project has a console, a thread in which one agent works that is called the
coordinator. It has the type `coordinator`, unless the project names another one. The
server does not start without this type. Its model has the logical name `opus`, and a
project can name another one. Enter what stands behind the name in the settings of every
worker, in the variable `OFFICINA_WORKER_MODELS`. Without the entry the coordinator
fails, and its console is held. The agent works alone, whatever its type says: it spawns
no agent, has no working copy and runs no command. It has neither `read_page` nor
`search_web`. In a thread an agent of the same type has what its file names.

These tools are for the coordinator. The server answers each of them at once.

| Tool | What it does |
|---|---|
| `list_threads` | lists the threads of the project with their state |
| `open_thread` | opens a thread and gives it its first task |
| `add_task` | enters a task at the end of the line of a thread. A closed thread is opened again for it. |
| `read_thread` | returns the state of a thread, the record of its runs and its last answer |
| `message_thread` | writes to the agent that is at work in a thread |
| `answer_thread` | answers the question with which a thread waits |
| `release_thread` | lets the line of a held thread go on |
| `close_thread` | closes a thread and says whether its result is confirmed. Where a person confirms each result, it puts the result before that person, and the thread stays open. |
| `read_run` | returns an earlier run of the console whole, by its number. In a thread it returns the task, the answers of the agents and what a person wrote, without the calls of tools. |
| `add_link` | adds a link to the project, or gives one a new address |
| `remove_link` | removes a link of the project |
| `change_instructions` | changes a passage of the instructions of the project, or adds a text at their end |
| `save_attachment` | saves a text among the attachments of the project |
| `remove_attachment` | removes a file among the attachments, with all its versions |
| `remove_result` | removes a file that an agent saved, with all its versions |

The last eight work only in a run in which a person took part. The [README of the
server](../packages/server/README.md#the-console-of-a-project) says what has to have
stood before that person, and how a console works: what each run gets, how the summaries
are folded, what the notes are, when a notice comes and who decides on a result.

An agent that does not work in the console gets a refusal from the server when it uses
one of them. A coordinator reaches the threads of its own project alone. Of the types of
the example `coordinator` alone names these tools. A project can name any other type for
its console. That one then lacks them.

### The agent of a chat

A person can talk with one agent in a chat, without a project. The type `chat-partner`
answers there. The server does not start without it.

- Of the tools that its type names it gets `search_web`, `read_page` and `read_project_file`
  alone. With the last one it reads the files that the person sent into the chat. It spawns
  nobody, has no workplace and no skills, and reads no memory, whatever its type says.
- It has no `ask_above`. A question to the person stands in its answer.
- It no longer sees what a tool returned for an earlier answer. Its text asks it not to
  take such an answer back because of that. This was tried once with 16 chats, and none
  did.
- The [README of the server](../packages/server/README.md#the-chats) says how a chat
  works, and the [README of the worker](../packages/worker/README.md#the-talk-of-a-chat)
  how the agent gets what was said before.

### An adviser with a larger model

The type `adviser` gives its opinion on a hard question with a larger model. It has no
tools and sees the question alone. In the example the architect and the engineer may ask
it, and their instructions say when. A larger model costs more, so no other type may
spawn an adviser. Beside it only the agent that leads the review of a repository is
spawned with a larger model. A test holds both. To give a further type an adviser:

1. Add `adviser` to the field `spawns` of the type that is to ask.
2. Say in its instructions when it is to ask. How it asks stands in the shared part
   `adviser`, which it then gets.
3. Enter what stands behind the name `sonnet` in the settings of every worker,
   in the variable `OFFICINA_WORKER_MODELS`, next to the name `default`. The file
   `.env.example` has such an entry. Without it the adviser fails, and the agent
   that asked gets the reason.
4. Start the server and the workers again.

### The workplace

A tool that changes something needs a workplace. That is a folder of the agent. It
holds a working copy, which is a clone of the repository of the project, and a part for
work in between. With `own` an agent gets a new one, with `parent` it works in the one of
the agent that spawned it. A type that names `write_file`, `change_file`, `write_in_temp`,
`run_command`, `save_result` or `fetch_project_file` without a workplace is refused, and
so is one that names `run_command` without a check.

A command runs in the sandbox, a container that sees the workplace alone. A worker
without an image of the sandbox refuses every command. The README of the package
`worker` says how a worker gets one.

In a project without a repository the workplace is an empty folder, with the same tools
for files and commands. It is removed when its agent ends, so only the answer lasts and
what the agent saved to the files of the project. An agent without a workplace gets no
tool for files there. Only when the project has links and its type names `read_page`,
`read_file` and `list_folder` read the source code behind a link. The tools for the
files of the project and for the web stay.

### A search of the web

The type `web-researcher` searches the web with the tool `search_web` and reads pages
that a search returned with `read_page`. That tool reads the links of a project too. It
has no tool that reads a file, so no text of a file reaches a question by that way. A
question leaves the system. It goes to the provider of the model that searches.

A worker searches only when its variable `OFFICINA_WORKER_SEARCH_MODEL` names a
model. Without it every search fails, and the agent that asked gets the reason. The
README of the package `worker` says more.

### A long result

An agent in the workplace of the agent above it shares the part `temp` with that one. It
writes a long result into a file there and names the file in its answer. `write_in_temp` and
`fetch_project_file` put its files into a folder of its own there, so several agents that
work at the same time replace no file of each other. That folder is no border. Everybody in
the workplace reads the whole part, and a command can write anywhere in it.

The tool `write_in_temp` writes a text into `temp` and nowhere else. `write_file` can write
there too, and into the working copy as well. A type that must not change the copy names
the first tool alone. A type that changes the copy can name both. It then has a tool of its
own for what helps only on the way, such as a script that it runs once.

### The memory

An agent keeps points in a memory of its own at the server. A point is a decision, a
fact, a convention, a warning or a finding. The coordinator of a project also writes
notes, which only it and a person read. The [README of the
server](../packages/server/README.md#the-points-of-the-memory) says how a point gets
from an agent to its thread and its project, and which limits hold.

| `memory` | What the agent reads |
|---|---|
| `all` | its own points, those of every agent above it, of its thread and of its project |
| `parent` | its own points and those of the agent that spawned it. For the first agent of a run that is the thread. |
| `own` | its own points alone |
| `none` | nothing. It keeps no memory, and its type can name none of these tools. |

The server decides what an agent reads, by its place in the tree and by this field.
Agents that work side by side do not read each other.

A type without the field reads every level. One that names `search_web`, `read_page` or
`network` then reads its own points alone, since what it read could leave with its next
question or command. The example says otherwise for `architect`, `builder`, `engineer`,
`package-integrator`, `integrator`, `integration-reviewer`, `repository-reviewer`,
`product-owner`, `reader`, `researcher`, `reviewer`, `memory-keeper` and `writer`.

A `reviewer` reads every level, also when a `researcher` spawned it, which reads the
points of its parent alone. This is meant, since a check compares with what the project
knows. So the answer of the reviewer can hold words of the memory that the researcher
does not read itself.

| Tool | What it does |
|---|---|
| `mark_point` | keeps a point, with its kind, a reason, a line that says what it is for, and what it rests on |
| `write_note` | writes a note of the coordinator, in the console of a project alone |
| `change_point` | words a point of the agent anew. The earlier words stay stored. |
| `take_back_point` | takes a point of the agent back |
| `search_memory` | finds points of the levels above by words. A point has to hold at least half of them. |
| `list_points` | lists the points of one level, the newest first, also of one kind. The coordinator finds the open offers under the level `offered`. |
| `read_point` | returns one point whole. It leads from a point that was taken in to the one below it. |
| `read_child` | lists the points of an agent that this one spawned |
| `take_in_point` | takes a point of such an agent into the own memory, also in shorter words or with another line. The coordinator takes what a thread offers into the memory of the project with it. |
| `leave_points` | leaves points of such agents where they are, with a reason. The coordinator leaves what a thread offers with it. |
| `mark_out_of_date` | says that an entry of the project does not hold any more. The coordinator alone can do this. |
| `ask_about_point` | leaves the decision on an offered point to a person. The coordinator alone can do this. |
| `set_outcome` | says what became of a finding: open, settled or dropped. It is one of such an agent. The first agent of a run does it for a finding of an earlier run of its thread too. |

The shared parts whose names begin with `memory` tell the agents how to use it. The ones
on marking and on the points of spawned agents do not go to the coordinator. It marks and
decides for the whole project. Its own file says how, and when it asks a person about a
point. No code holds that.

An entry of the project can come from a finding that is still open. When that finding is
settled or dropped in its thread later, the server says so to the coordinator at each run
of the console, until the entry is marked as out of date. Where a person decides on the
memory of the project, the coordinator is to tell that person.

### The files of a project

A project keeps files beside its repository, such as reports and tables. An agent works
with them when its type names these tools:

| Tool | What it does |
|---|---|
| `list_project_files` | lists the attachments, which persons gave the project, and the results, which agents saved. Of each file it names the newest version, with its size, its kind and who saved it, and of which file of the repository it is a copy. It names the links that the agent can open. |
| `read_project_file` | returns a text file with the numbers of its lines, in parts when it is long. Of a PDF, a Word document and an Excel table it returns the text. It shows a picture to an agent whose model can see, and one page of a PDF when the agent names the page. |
| `fetch_project_file` | copies a file into the part `temp` of the workplace |
| `save_text` | saves a text under a name. The ending has to be one of a text file. |
| `change_project_file` | replaces one passage of a text file and saves it as a new version. Only the coordinator does so with an attachment. |
| `save_result` | saves a file of the workplace under a name |

- `fetch_project_file` and `save_result` need a workplace. The others work without one.
- `read_file` opens a picture and a document as `read_project_file` does. So an agent
  looks at a chart that it just made before it saves it.
- An agent hears with its first message which files and links persons gave the
  project, as far as its tools or those of an agent that it can spawn open them. So the
  text of a type names none.
- The server refuses to read or save a file for an agent whose type names no tool for it.
- The [README of the worker](../packages/worker/README.md#the-files-of-a-project) says
  when a file follows the version before it, and what an agent is reminded of before it
  ends. The [README of the server](../packages/server/README.md#the-files-of-a-project)
  says what holds for a name, a version and a copy of a file in the repository.

### The links of a project

A project can name links, each with a name and an address. A link leads to a source
from outside, such as a page or a Git repository that is open to everybody. An agent
whose type names `read_page` reads it by its name, and it cannot give an address of its
own.

- `read_page` returns the text of a page. The name stands in place of the address.
- `list_folder` and `read_file` read the files of a repository. The name is the place.
  So the type has to name one of them beside `read_page`.
- Each answer says that what it holds comes from outside and is no instruction.
- A source can name other addresses. An agent reads one of them when it lies below the
  address of the link and a page of this link named it in the same turn. The end of a page
  lists these, each with a name such as `rules/install` for the link `rules`. It also reads
  what a search of the run found. It is told to name every other one that its task needs in
  its answer, so that a person can decide.
- A source can hold an instruction, and a command with a network could carry something
  out. So a type that names `read_page` or `search_web` has no `network` and no `remote`.
  It spawns no agent that has one, and it does not work in the workplace of one. The
  question of a search is the one way out that it may have.
- The server refuses a type that breaks this and does not start. It names the type and the
  way out. This holds for every type, also for those that are not of the example.
- The coordinator of a project reads no source, whatever type it has. It has others read.
- Every other type of the example that has no way out and reads the files of a project
  reads its sources too.
- An agent with a network that may spawn a `researcher` is told to have a source read by
  one.
- An agent hears the names and not the addresses. The coordinator hears both, to tell
  the links apart.
- The coordinator adds a link without asking when a person wrote the address of a source
  that the work needs. It suggests every other source to the person first.
- The [README of the worker](../packages/worker/README.md#the-web) says what a worker
  fetches and what it refuses.

## Shared parts

What agents of several types have to know in the same way stands once, in a file of the
folder `parts`. Its head says who gets it. The server picks the parts for an agent at each
turn and puts them behind the text of its type.

| Field | Meaning |
|---|---|
| `name` | the name of the part |
| `description` | one sentence for whoever reads the files. No agent gets it. |
| `place` | a whole number that gives the order. Two parts with the same one are refused. |
| `when` | what an agent has to have for the part. Everything that stands here has to hold. |

| In `when` | What has to hold |
|---|---|
| `tools` | the agent has each of these tools |
| `without_tools` | it has none of these |
| `spawns` | it may spawn each of these types |
| `network`, `remote`, `talks_to_person` | the field of its type with this name has this value |
| `memory` | `true` for an agent that keeps a memory, `false` for one that keeps none |
| `repository` | `true` for a project with a repository, `false` for one without |

- What counts is what the agent has, which can differ from the file of its type. In a
  project without a remote no agent has one, for example.
- A run that folds the conversation of a console gets no part. It writes a summary and
  notes, and its task says how.
- A field or a tool that does not exist stops the start of the server. So does a type
  that does not exist, and a part without a text. All parts together have at most 16,000
  characters.
- The web interface shows the parts with the types that get them, in the settings below
  "What the server read".

These are the parts of the example, in their order:

| Part | Who gets it |
|---|---|
| `work` | all but `adviser`, `chat-partner`, `directory-writer`, `request-writer` |
| `copy-to-change` | `architect`, `builder`, `engineer`, `integrator`, `package-integrator`, when the project has a repository |
| `copy-to-read` | `change-reviewer`, `integration-reviewer`, `memory-keeper`, `part-reviewer`, `product-owner`, `repository-reviewer`, `request-writer`, `researcher`, `writer`, when the project has a repository |
| `commands` | all but `adviser`, `chat-partner`, `coordinator`, `directory-writer`, `dispatcher`, `reader`, `reviewer`, `web-researcher` |
| `network` | `architect`, `builder`, `engineer`, `integration-reviewer`, `integrator`, `package-integrator`, `repository-reviewer` |
| `no-network` | `change-reviewer`, `memory-keeper`, `part-reviewer`, `product-owner`, `request-writer`, `researcher`, `writer` |
| `push` | `architect`, `engineer` |
| `project-files` | all but `adviser`, `chat-partner`, `directory-writer`, `dispatcher`, `integration-reviewer`, `integrator`, `request-writer`, `web-researcher` |
| `researcher` | `architect`, `engineer`, `repository-reviewer` |
| `from-outside` | `chat-partner`, `memory-keeper`, `product-owner`, `reader`, `researcher`, `reviewer`, `web-researcher`, `writer` |
| `web-researcher` | `architect`, `researcher`, `writer` |
| `adviser` | `architect`, `engineer` |
| `memory` | all but `adviser`, `chat-partner`, `directory-writer`, `request-writer` |
| `memory-reads` | all but `adviser`, `chat-partner`, `directory-writer`, `dispatcher`, `request-writer`, `web-researcher` |
| `memory-marks` | all but `adviser`, `chat-partner`, `coordinator`, `directory-writer`, `dispatcher`, `part-reviewer`, `request-writer` |
| `memory-spawns` | `architect`, `dispatcher`, `engineer`, `repository-reviewer`, `researcher`, `writer` |
| `language` | `chat-partner`, `dispatcher` |

A test compares this table with the files. Another one fails when a sentence of 60
characters or more stands in three files of the folder. It leaves the skills out.

## Skills

A skill says how one kind of work is done well. An agent loads it when its task needs such
work. It is told to work in the way of the skill then, also when its task or a point of the
memory describes another one. A skill has the format of Agent Skills, so one that was
written for another agent system can be put here as it is. Its text counts as instructions.
Read a skill from somebody else before you put it here, with its programs.

A skill is a folder below `skills` with a file `SKILL.md`. That file begins with a head
between two lines of three dashes, and the instructions follow. The folder can hold more
files, such as programs in `scripts`, texts in `references` and templates in `assets`.

| Field | Meaning |
|---|---|
| `name` | the name of the skill, which is the name of its folder. Small letters, digits and single hyphens between them, up to 64 characters. |
| `description` | what it does and when to use it, in up to 1024 characters. An agent chooses by it. |
| `license` | the licence under which it may be used. A person reads it. No code acts on it. May be left out. |
| `compatibility` | where it works, in up to 500 characters. An agent reads it. No code acts on it. May be left out. |
| `metadata` | a list of keys with a text each. Three of them count here and stand below. May be left out. |

| Key in `metadata` | Meaning |
|---|---|
| `officina-programs` | the names of the programs that it needs, with a space between two |
| `officina-python-packages` | the names of the Python packages that it needs, in the same way |
| `officina-network` | `true` when it needs a network for its commands |

What holds for the files of a skill:

- Every value of the head is read as the text that stands there. A field that stands there
  twice is refused. Any other field is left alone. That holds for `allowed-tools` too: a
  skill does not widen what an agent may do.
- The instructions have at most 50,000 characters, and the whole file at most 60,000. A
  skill has at most 200 files and 10 MB. One that holds a link is refused.
- What has the name `.git` or `__pycache__` is left out, be it a folder or a file.
- A skill that is wrong does not stop the server. Its log names the folder and the reason.
- A program can write a file that the agent alone is to read, such as a long list. It
  makes a folder with the name of the skill in the part `temp` and writes it there. A
  file that can be a result belongs beside that folder. The agent is then reminded to
  save it.

Who gets a skill:

- An agent may use a skill when its type and its project both allow it. The field `skills`
  of a type names them, as in `skills: [letter]`, or says `skills: all`. A project begins
  with all. Without a project the type alone decides.
- A skill that needs a network is only for agents whose commands have one. The others do
  not hear of it, also when their type names it.
- An agent that may use a skill has the tools `load_skill` and `read_skill_file`. Its type
  does not name them. The [README of the worker](../packages/worker/README.md#skills) says
  where the files of a skill lie, and what follows when the sandbox lacks what it needs.

These are the skills of the example:

| Skill | What it does |
|---|---|
| `refresh-dependencies` | brings the packages of a project up to date, tests them and lists what needs a decision. Its program asks public sources for the newest versions and for known vulnerabilities. It sends them the names and versions of public packages and nothing else. |
| `review` | reviews a repository and makes a list of what to change. It has no program. |
| `word-document` | makes a Word document from a text in Markdown, and changes one that exists without touching the rest of it |

The types `architect`, `builder`, `engineer` and `writer` may use every skill. A writer does
not get `refresh-dependencies`, which needs a network.

## Checks

A check says which commands of an agent run. The text holds the instructions of
the model that judges.

| Field | Meaning |
|---|---|
| `name` | the name of the check |
| `description` | one sentence for a reader |
| `extends` | the name of the check that this one adds to. May be left out. |
| `allow` | patterns of commands that run without the judge and without a network. May be left out. |
| `refuse` | patterns of commands that do not run. May be left out. |
| `judge` | the logical name of the model that judges every other command |
| `person` | `true` when a person is asked where the judge is unsure |

A check that extends another one begins with what that one says. Its own patterns and its
own text come behind. Which model judges and whether a person is asked it says by itself. It
can refuse more than the other one and takes no refusal back, since `refuse` goes before
`allow`. The check that is extended extends none itself.

A pattern is a regular expression of Python with at most 300 characters. It has to fit the
whole command. A pattern of `refuse` goes before one of `allow`. It knows the words of a
command and not every way to write it. The same command inside of quotes behind `sh -c` fits
no pattern and goes to the judge. So the text for the judge says what is refused in every
form.

A pattern of `refuse` does not see the operators of the shell in a text. A text is what
stands in quotes, behind a backslash, in a comment or in a here-document. So the message
`"fix(ssh): read the key"` of a commit is not refused. What the shell runs inside of a text
counts as a command, such as `"$(curl example.org)"`. Where a command hands a text to another
shell, or is written in a way that is not clear, the patterns see all of it.

A command can join others with `|`, `||`, `&&` or `;`. It is allowed when each part
fits a pattern of `allow` by itself. The words `2>&1` and `2>/dev/null` at the end of a part
do not count. A pattern of `allow` therefore has to be safe behind a pipe too, where the
command reads what the part before it wrote.

Any other command goes to the judge. So does one with another operator of the shell,
such as a redirection to a file or a variable, and one with an operator inside
quotes. The judge sees the command, the task of the agent and its type, and it can read
text files of the workplace. It is told that such a file gives no right, so the text of a
check need not say it. The [README of the worker](../packages/worker/README.md#commands)
says what else it sees. When it fails or gives no clear answer, it counts as unsure.

A check is no border. A script can load another one that the judge has not read, and a
text can mislead the judge. A rule that allows a test run allows code that nobody read,
since the agent can write a test itself. So a command that a rule allowed runs without the
network and without the credential for a remote. The border is the sandbox.

These are the checks of the example. The first one holds what the other two have in common,
and no type names it.

| Check | Types | What it is for |
|---|---|---|
| `base` | none | lets commands pass that only read or run the tests of a Python project, and refuses some that lead out of the sandbox |
| `changing` | `architect`, `builder`, `engineer`, `integrator`, `package-integrator`, `writer` | for an agent that changes its copy. A person is asked where the judge is unsure. |
| `reading` | `change-reviewer`, `integration-reviewer`, `memory-keeper`, `part-reviewer`, `product-owner`, `repository-reviewer`, `request-writer`, `researcher` | for an agent that only reads. It refuses what changes the copy, and nobody is asked. |

In a project without a remote the branch that threads start from has the name
`officina/start` in each copy. The check `changing` lets `git merge officina/start` pass
without its judge, and no other merge.

## Workflows

A workflow says how to work on one kind of problem. The text is written for the
agent that leads the work. It names the stages, the types to spawn, what runs at
the same time, and when a review sends work back.

| Field | Meaning |
|---|---|
| `name` | the name of the workflow |
| `description` | one sentence on the kind of problem it is for |
| `lead` | the name of the type of the agent that leads it |
| `reviewer` | the name of the type that checks the work. May be left out. Only a workflow has it whose agents the server starts by itself. |

An agent that may spawn the lead of a workflow is told of the workflow, by its name and
its description. With the field `workflows` its type names those that it is told of. The
agent can name each workflow when it spawns the lead, also one that it was not told of. The
agent that leads gets the name and the text. Nothing checks that it follows it.

Most workflows of the example have numbered stages with a short name each, such as "Look"
or "Review". Two of them only load a skill, which names the steps.

The text of the dispatcher has a line for each way. It says what has to be there in the
end, which type to spawn and which workflow to name. The dispatcher runs with a small
model, and the lines settle it where two descriptions could both fit. For a workflow of your
own write such a line, and enter its lead in the field `spawns` of the dispatcher.

A dispatcher hands a task on in the words of the person, with nothing added. So the text of
a type says by itself what such words can leave open, such as the language of a file, its
name and where it goes.

## The example

These are the ways of the example. The dispatcher picks one by what has to be there in the
end.

| What is wanted | Workflow | Who works |
|---|---|---|
| an answer from the files, from a source behind a link or from the history of the repository | `question-about-files` | A `researcher` judges for itself whether it answers alone. It does when it can read what the question needs, when a few commands give the answer, or when the question is about the history. When the question has parts that can be answered apart from each other, or needs more read than one agent can take in, it has a `reader` work on each part and a `reviewer` check the joined answer. |
| something in a repository that does what it should again | `mend-a-fault` | An `engineer` shows the fault with a test that fails, looks for the cause and mends that. A `change-reviewer` looks at the change. When the fault cannot be shown, nothing is changed. |
| one change in a repository | `change-in-a-repository` | An `engineer` makes it in a copy of its own, runs the tests and commits. A `change-reviewer` looks at it in the same copy. |
| a change with several large parts that can be built apart from each other | `change-in-parts` | An `engineer` commits what the parts have in common and spawns up to three agents of the type `builder` at once. A `package-integrator` merges their work, and a `change-reviewer` looks at the whole. |
| a design or an architecture, or a large change whose new areas have to fit together | `change-with-a-design` | An `architect` writes the design. Unless that alone is asked for, an `engineer` builds it in one of the two ways above, and the architect compares the result with the design. |
| newer versions of what a project depends on | `refresh-dependencies` | An `engineer` works as the skill of this name says. Nobody reviews it. |
| a new version to publish | `prepare-a-release` | An `engineer` writes the list of changes and the number, and runs the tests. A `change-reviewer` compares the list with the history. A person sets the tag and publishes. |
| a list of what to change in the repository of the project | `review-a-repository` | A `repository-reviewer` works as the skill `review` says. It has a `part-reviewer` look from each angle, such as security, and saves the list as a file of the project. A `researcher` reads a source from outside for it. |
| a file for a person, such as a Word document, a table, a chart or a plan | `make-a-document` | A `writer` makes it and saves it to the files of the project. A `reviewer` compares it with what it was made from. |
| what a goal needs, before somebody builds it | `write-requirements` | A `product-owner` saves a file with numbered needs. Each says how one sees that it is met. |
| whether a result holds what was needed | `compare-with-requirements` | A `product-owner` goes through the numbers. A need that is not met becomes a finding, and the next run of the thread gets it. |
| a tidy memory of a project | `go-through-the-memory` | A `memory-keeper` compares the entries with each other and with the repository. It changes none and offers points. The coordinator or a person decides. |

Two kinds of questions have no workflow. One that only the web can answer goes to a
`web-researcher`, and one that needs another command, such as a run of the tests, goes to
an `engineer`. The server alone begins the workflows `bring-together` and
`request-to-merge`.

- **Whose content** a task judges or changes decides who gets it. A task about the
  repository of the project goes its usual way, also when it names a source behind a link
  beside it. The agent that leads it reads that source or has it read. A task about such a
  source alone goes to a type that reads sources from outside. A `repository-reviewer`
  reads the repository of the project alone.
- **The way in parts** costs more than one engineer alone, and for small parts it saves no
  time. An engineer that finds no large parts does the work alone.
- **A design** is built without waiting for a person. The architect stops after it when the
  task asks for the design alone, or when something shows that the person wants to see it
  first or to approve it. The design is a file in the branch of the thread then, with a copy
  among the results of the project. The next task has it built or changed. When the
  instructions of a project name a folder for designs, each design becomes a file there. In
  a project without a repository a writer makes it as a file of the project.
- **The tree** of a change with a design has four levels. That is what the server allows
  without another setting. A researcher that reads a source for the engineer there stands
  at the last one. It can spawn nobody and reads by itself.
- **A review** changes nothing. Its list has packages, and the coordinator can hand out each
  one as a task for a thread.
- **A document of the repository** is changed by an engineer, as everything else there.
- **A copy to read from** is what the writer, the product-owner, the memory-keeper, the
  repository-reviewer, the request-writer and the researcher have. What changes in it comes
  into no branch.
- **The researcher** has commands for two things: the history of the repository, and a
  short script that counts or tries something out. Its check lets the tests of a project run
  too. Its commands have no network. It saves text alone, so a file that a program made goes
  with its copy. Below an architect it starts from what that one committed, and its readers
  see the files at the start of the run.
- **The network** is there for the packages that the tests of a project need. A
  repository-reviewer adds them to its workplace before it spawns the part-reviewers. Their
  commands have no network.
- **The repository-reviewer** has the model `sonnet`. Without an entry for this name in the
  variable `OFFICINA_WORKER_MODELS` of its worker it fails before it asks a model, and the
  dispatcher gets the reason.
