# Agent types, skills, checks and workflows

The folder `agent-types` holds one Markdown file for each type of agent, the
folder `checks` one for each check, and the folder `workflows` one for each
workflow. The folder `parts` holds one for each text that agents of several types share.
The folder `skills` holds one folder for each skill. The file `system-prompt.md` holds
what every agent is told about the system. This file and the folders `checks`, `parts`
and `skills` may be missing. The server reads the files at its start. After a change it
has to be started again. An agent that is under way keeps its type, its workflow and its
check as they were when it began. The text on the system, the shared parts, the skills
and the descriptions of other types it gets anew with its next turn.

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
its run follows. The web interface shows the text on the system nowhere, and no answer of
the API holds it.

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
- A folder without the workflow `request-to-merge` opens no request.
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
no agent, has no working copy and runs no command.

These tools are for the coordinator. The server answers each of them at once.

| Tool | What it does |
|---|---|
| `list_threads` | lists the threads of the project with their state |
| `open_thread` | opens a thread and gives it its first task |
| `add_task` | enters a task at the end of the line of a thread |
| `read_thread` | returns the state of a thread, the record of its runs and its last answer |
| `message_thread` | writes to the agent that is at work in a thread |
| `answer_thread` | answers the question with which a thread waits |
| `release_thread` | lets the line of a held thread go on |
| `close_thread` | closes a thread and says whether its result is confirmed |
| `read_run` | returns an earlier run of the console whole, by its number. In a thread it returns the task, the answers of the agents and what a person wrote, without the calls of tools. |
| `add_link` | adds a link to the project, or gives one a new address |
| `remove_link` | removes a link of the project |
| `add_folder` | adds a folder to the project, by the name that it has at the workers |
| `remove_folder` | takes a folder away from the project. It stays where it lies. |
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
tool for files there, unless the project names folders. The tools for the web stay.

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
writes a long result into a file there and names the file in its answer.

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
`reader` and `researcher`.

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

### The files of a project

A project keeps files beside its repository, such as reports and tables. An agent works
with them when its type names these tools:

| Tool | What it does |
|---|---|
| `list_project_files` | lists the attachments, which persons gave the project, and the results, which agents saved. Of each file it names the newest version, with its size, its kind and who saved it, and of which file of the repository it is a copy. It names the links and folders that the agent can open. |
| `read_project_file` | returns a text file with the numbers of its lines, in parts when it is long. Of a PDF, a Word document and an Excel table it returns the text. It shows a picture to an agent whose model can see, and one page of a PDF when the agent names the page. |
| `fetch_project_file` | copies a file into the part `temp` of the workplace |
| `save_text` | saves a text under a name. The ending has to be one of a text file. |
| `change_project_file` | replaces one passage of a text file and saves it as a new version. Only the coordinator does so with an attachment. |
| `save_result` | saves a file of the workplace under a name |

- `fetch_project_file` and `save_result` need a workplace. The others work without one.
- `read_file` opens a picture and a document as `read_project_file` does. So an agent
  looks at a chart that it just made before it saves it.
- An agent hears with its first message which files, links and folders persons gave the
  project, as far as its tools or those of an agent that it can spawn open them. So the
  text of a type names none.
- The server refuses to read or save a file for an agent whose type names no tool for it.
- The [README of the worker](../packages/worker/README.md#the-files-of-a-project) says
  when a file follows the version before it, and what an agent is reminded of before it
  ends. The [README of the server](../packages/server/README.md#the-files-of-a-project)
  says what holds for a name, a version and a copy of a file in the repository.

### The folders of a project

A project can name folders that a person keeps, such as plans or old papers. An agent
whose type names `read_file` or `list_folder` reads them in place. It gives the name of
the folder as the place, beside the path. No tool writes there, and no command sees such
a folder.

The coordinator is told the names, so that it can give them in a task. It reads the
papers of the project alone. The [README of the
worker](../packages/worker/README.md#the-folders-of-a-project) says how a worker gets
the folders.

### The links of a project

A project can name links, each with a name and an address. An agent whose type names
`read_page` reads the page behind one as plain text. It gives the name in place of the
address, and it cannot give an address of its own.

- An agent hears the names and not the addresses. The coordinator hears both, to tell
  the links apart.
- When a link leads to a Git repository that is open to everybody, the agent reads the
  source code too. It gives the name of the link as the place to `list_folder` and
  `read_file`, so its type has to name one of them beside `read_page`.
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
| `copy-to-read` | `change-reviewer`, `integration-reviewer`, `memory-keeper`, `part-reviewer`, `product-owner`, `repository-reviewer`, `request-writer`, `writer`, when the project has a repository |
| `commands` | all but `adviser`, `chat-partner`, `coordinator`, `directory-writer`, `dispatcher`, `reader`, `researcher`, `reviewer`, `web-researcher` |
| `network` | `architect`, `builder`, `engineer`, `integration-reviewer`, `integrator`, `package-integrator`, `repository-reviewer` |
| `no-network` | `change-reviewer`, `memory-keeper`, `part-reviewer`, `product-owner`, `request-writer`, `writer` |
| `push` | `architect`, `engineer` |
| `project-files` | all but `adviser`, `chat-partner`, `directory-writer`, `dispatcher`, `integration-reviewer`, `integrator`, `request-writer`, `web-researcher` |
| `from-outside` | `chat-partner`, `reader`, `researcher`, `web-researcher` |
| `web-researcher` | `architect`, `researcher`, `writer` |
| `adviser` | `architect`, `engineer` |
| `memory` | all but `adviser`, `chat-partner`, `directory-writer`, `request-writer` |
| `memory-reads` | all but `adviser`, `chat-partner`, `directory-writer`, `dispatcher`, `request-writer`, `web-researcher` |
| `memory-marks` | all but `adviser`, `chat-partner`, `coordinator`, `directory-writer`, `dispatcher`, `part-reviewer`, `request-writer` |
| `memory-spawns` | `architect`, `dispatcher`, `engineer`, `researcher`, `writer` |
| `language` | `chat-partner`, `dispatcher` |

A test compares this table with the files. Another one fails when a sentence of 60
characters or more stands in three files of the folder. It leaves the skills out.

## Skills

A skill says how one kind of work is done well. An agent loads it when its task needs
such work. A skill has the format of Agent Skills, so one that was written for another
agent system can be put here as it is. Its text counts as instructions. Read a skill from
somebody else before you put it here, with its programs. An agent is told to work in the
way of the skill, also when its task or a point of the memory describes another way.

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

- Every value of the head is read as the text that stands there. A field that stands there
  twice is refused. Any other field is left alone. That holds for `allowed-tools` too: a
  skill does not widen what an agent may do.
- The instructions have at most 50,000 characters, and the whole file at most 60,000. A
  skill has at most 200 files and 10 MB. One that holds a link is refused.
- What has the name `.git` or `__pycache__` is left out, be it a folder or a file.
- A skill that is wrong does not stop the server. Its log names the folder and the reason.
  So does the request `GET /api/skills`.
- An agent may use a skill when its type and its project both allow it. The field `skills`
  of a type names them, as in `skills: [letter]`, or says `skills: all`. A project begins
  with all. Without a project the type alone decides.
- A skill that needs a network is only for agents whose commands have one. The others do
  not hear of it, also when their type names it.
- An agent that may use a skill has the tools `load_skill` and `read_skill_file`. Its type
  does not name them.
- A program of a skill runs in the sandbox of the agent, after the same check as every
  command. When the image of the sandbox lacks a program or a package that the skill needs,
  an agent whose commands have no network cannot load it.
- A program can write a file that the agent alone is to read, such as a long list. It
  makes a folder with the name of the skill in the part `temp` and writes it there. A
  file that can be a result belongs beside that folder. The agent is then reminded to
  save it.

The skill `word-document` makes a Word document from a text in Markdown, and it changes
one that exists without touching the rest of it. The skill `refresh-dependencies` brings
the packages of a project up to date, tests them and lists what needs a decision. Its
program asks public sources for the newest versions and for known vulnerabilities. It
sends them the names and versions of public packages and nothing else. The skill `review`
reviews a repository and makes a list of what to change. It has no program. The types
`architect`, `builder`, `engineer` and `writer` may use every skill. A writer gets all but
`refresh-dependencies`, which needs a network.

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

A pattern is a regular expression of Python. It has to fit the whole command.
A pattern of `refuse` goes before one of `allow`. It knows the words of a command and not
every way to write it. The same command inside of quotes behind `sh -c` fits no pattern and
goes to the judge. So the text for the judge says what is refused in every form.

A command can join others with `|`, `||`, `&&` or `;`. It is allowed when each part
fits a pattern of `allow` by itself. The words `2>&1` at the end of a part do not
count. A pattern of `allow` therefore has to be safe behind a pipe too, where the
command reads what the part before it wrote.

Any other command goes to the judge. So does one with another operator of the shell,
such as a redirection to a file or a variable, and one with an operator inside
quotes. The judge sees the command, the task of the agent and its type. For a type with a
remote it sees the instructions of the project too, since they can ask for a push. It can
read text files of the workplace, such as a script that the command runs. It gets a long
file in parts and can read five parts for one command. When it fails or gives no clear
answer, it counts as unsure.

A check is no border. A script can load another one that the judge has not read, and a
text can mislead the judge. A rule that allows a test run allows code that nobody read,
since the agent can write a test itself. So a command that a rule allowed runs without the
network and without the credential for a remote. The border is the sandbox.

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
agent that leads gets the text. Nothing checks that it follows it.

The text of the dispatcher has a line for each way. It says what has to be there in the
end, which type to spawn and which workflow to name. The dispatcher runs with a small
model, and the lines settle it where two descriptions could both fit. For a workflow of your
own write such a line, and enter its lead in the field `spawns` of the dispatcher.

The same text says how the dispatcher hands a task on: in the words of the person, with
nothing added. So the text of a type says by itself what such words can leave open, such as
the language of a file, its name and where it goes. Behind the words the dispatcher only
reports what the earlier runs of the thread did. It asks no question before an agent works,
since it does not see the project. A question of that agent it passes on.

## The example

The files here are an example. The dispatcher picks the workflow
`question-about-files` and spawns a researcher. When a few files are enough, the
researcher reads them itself. Otherwise it splits the question, lets a reader work on
each part and has a reviewer check the joined answer. A question that needs the web goes
to a `web-researcher`.

For a change in a repository the dispatcher picks the workflow
`change-in-a-repository` and spawns an engineer. The engineer works in a working
copy of its own, runs the tests, commits and has a change-reviewer look at the
change in the same copy. The check `changing` stands before the commands of the engineer,
and the check `reading` before those of the change-reviewer. Both extend the check `base`.
Its rules let commands pass that only read or run the tests of a Python project, and refuse
some that lead out of the sandbox. With `changing` a person is asked where the judge is
unsure. `reading` also refuses what changes the copy, and nobody is asked.
The work ends as a branch in the repository of the project.

When a change has several large parts that can be built apart from each other, the
dispatcher picks the workflow `change-in-parts`. The engineer writes what the parts have in
common and commits it. Then it spawns up to three builders at once. Each of them works in a
copy of its own that begins with this commit. Their work comes back into the copy of the
engineer as branches. A package-integrator merges them there and runs the tests, and a
change-reviewer looks at the whole. An engineer that finds no such parts does the work
alone. This way costs more than one engineer alone, and for small parts it saves no time.
The commands of a builder and of a package-integrator reach the network, so that the tests
get the packages of the project.

When a large change brings several new areas that have to fit together, the dispatcher
picks the workflow `change-with-a-design` and spawns an architect. It writes the parts,
what they offer each other and the restrictions, each with a way to check it. It hands
this design to one engineer, which builds it in one of the two ways above. Then the
architect merges the work into its own copy and compares it with the design. When the
instructions of a project name a folder for designs, the design becomes a file there.
Otherwise it is a part of the task of the engineer. This way takes four levels of the tree,
which is what the server allows without another setting. The commands of the architect reach
the network, and it works with the remote of the project, as the engineer does.

The architect has its design built without waiting for a person. It stops after it when the
person asks for a design first, or when the task, its record, the memory or the
instructions of the project show that the person wants to approve it. The design is a file
in the branch of the thread then. The next task of the thread says what to change in it, or
has it built.

To bring the dependencies of a repository up to date the dispatcher picks the workflow
`refresh-dependencies`. The engineer works as the skill of that name says, and no reviewer
looks at it.

For a review of a repository the dispatcher picks the workflow `review-a-repository` and
spawns a repository-reviewer. That one works as the skill `review` says. It spawns a
part-reviewer for each angle, such as security, and all of them read its working copy.
They leave their findings in the part `temp`. The repository-reviewer reads each one in the
code and saves a list as a file of the project. Nothing of the repository is changed. The
list has packages, and the coordinator can hand out each one as a task for a thread. The
check `reading` stands before the commands. It refuses what changes the copy, and nobody is
asked during a review.

The commands of the repository-reviewer reach the network, so that it can add the packages
that the checks of the project need. It does so before it spawns the part-reviewers. Their
commands have no network and use what is installed in the workplace. What a build or
another command leaves in the copy does not count, so it comes into no branch.

The model of the repository-reviewer has the logical name `sonnet`, and that of the
part-reviewers is `default`. Enter what stands behind `sonnet` in the settings of every
worker, in the variable `OFFICINA_WORKER_MODELS`. Without the entry the
repository-reviewer fails before it asks a model, and the dispatcher gets the reason.

For a file that a person opens the dispatcher picks the workflow `make-a-document` and
spawns a writer. That can be a Word document, a table, a chart or a plan. The writer makes
it in a workplace of its own, with a skill when one fits, and saves it to the files of the
project. Then a reviewer compares the file with what it was made from. The writer changes
no document of the repository. An engineer does that, as with every other change. The check
`changing` stands before the commands of a writer.

What a goal needs can be written down before somebody builds it. The dispatcher picks the
workflow `write-requirements` and spawns a product-owner. That one saves a file with
numbered needs. Each says how one sees that it is met. What is open stands there too, with a
proposal for each question. When the work is done, the workflow
`compare-with-requirements` goes through the numbers and says which ones are met. A need
that is not met becomes a finding, and the next run of the thread gets it.

The workflow `go-through-the-memory` keeps the memory of a project in order. A
memory-keeper reads the entries against each other and against the repository. It changes
none of them. It offers points, and its answer lists the entries that are out of date. The
coordinator or a person decides on both.

To prepare a new version the dispatcher picks the workflow `prepare-a-release`. The engineer
collects what changed since the last version, writes the list and the number, and runs the
tests. A change-reviewer compares the list with the history. The text of the workflow leaves
the tag and the publication to a person.

The writer, the product-owner and the memory-keeper have a copy of the repository to read
from. What changes in it comes into no branch, and their commands have no network. The check
`reading` stands before the commands of the last two.

A request-writer leads the workflow `request-to-merge`. It reads the commits and writes
the text of the request. The worker pushes and opens the request. The type of this agent
needs a workplace of its own. Whatever its file says, the agent has the tool `run_command`
alone, no network and no credential. No agent merges a request.

The copy of an agent in a project without a remote names that branch `officina/start`. The
check `changing` lets `git merge officina/start` pass without its judge, and no other
merge.
