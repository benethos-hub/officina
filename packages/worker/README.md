# benethos-officina-worker

The program that runs the agents of Officina. They are built on
[Pydantic AI](https://github.com/pydantic/pydantic-ai), a Python framework
for agents on language models.

Officina is a system of AI agents that work together on IT projects and other
digital projects. The [README of the repository](../../README.md) describes it.

The command `benethos-officina-worker work` starts a worker, the process that runs the
agents. It takes one task after another from the server, until a signal ends
it. A task that is at hand then goes to another worker.

A worker connects again by itself when NATS was away. When NATS closes the connection for
good, for example since the password of the worker was changed, the worker ends with the
exit code 1. Let the service that starts it start it again.

The command turns off the banner of Pydantic AI and its daily check for
updates, because a worker is to reach only what its settings name.

## The repository of a run

A worker without options works on chats and on projects that have no repository. An agent
whose type asks for a workplace fails there and says why. It needs the option `--copies`.

A project can name a repository. The option `--repositories` names a folder, and
the folder of that name directly below it is the repository of the project:

```
benethos-officina-worker work --repositories path/to/repositories --copies path/to/copies
```

- A name holds letters, digits, dots, underscores and hyphens. It begins with a
  letter or a digit and holds no two dots in a row, so it leads to no other place.
- An agent fails and says why when the worker has no such folder, or when the
  folder is no Git repository with a commit.
- A run starts at one commit. The first worker of the run looks it up and tells the
  server, and every agent of the run starts there. The server names the branch: the
  lasting one of the thread, the one that the last run of the thread left, or the
  one that the project names. Without any it is what is checked out in the
  repository.
- A project can ask for a repository that the system makes. The server gives it the name
  of the project and its id. The first worker that looks up the start of a run makes it
  in the folder of repositories, with the branch `main` and one empty commit. Two
  workers that begin at once make one. Once a run has started there, no worker makes it
  again, so a folder that is lost is noticed.
- In such a repository a file above 10 megabytes is not committed. A hook in each copy
  refuses the commit of an agent and names the file. When the worker commits what an
  agent left, it leaves such a file out, and the file is removed with the workplace. An
  agent can go around the hook, and nothing looks at its commits again.
- An agent without a workplace reads the files of that commit. They lie in a
  folder of their own below `--copies`, without the history. What a person did not
  commit is not in it. A worker removes the folder once the run has ended.
- The coordinator of a project reads the papers that the project names, and no other
  file of the repository. A link that leads elsewhere is refused.
- In a project without a repository an agent whose type asks for a workplace keeps its
  tools for files, its commands and their network. It works in an empty folder. An agent
  without a workplace has no tool for files there. Nothing in the folder lasts, so what
  matters has to stand in the answer or is saved to the files of the project. Every agent
  is told so.

### The repository in an archive

A person can take a project along as an archive. The server then asks a worker for the
files of the repository, and the worker hands it a zip in parts. No agent, no model and no
container takes part.

- The zip holds the state that the person chose, without the history. That is a branch, a
  tag or a commit. Without a choice it is the commit at which a new thread would start now.
- For a project with a remote it is what was fetched last. The worker gets no credential
  for this, so it fetches nothing. When the project names no branch, a new thread starts at
  the one that the remote named itself at that time.
- Before it packs, the worker tells the server the branches and the tags, at most 200 of
  each, the newest first. The branches of agents, which begin with `officina/`, come after
  the others.
- A hash can name every commit that the folder of the repository holds, also one that an
  agent made. It fits no state when it begins more than one commit.
- The files are the ones that Git stored. No hook and no filter of the repository runs,
  and `export-ignore` has no effect.
- Three kinds of entries stay out: a repository inside of this one, a link that leads out
  of the repository, and a name that is not safe to unpack, such as one with `.git` in it.
  The server hears of the first 50 of them, and how many more there are.
- The task says how large the zip may be. The files together have at most 2 gigabytes. A
  larger one is given up at once.
- The zip lies in the temporary folder of the machine while it is made, and it is gone
  afterwards, also after a failure.
- After a failure the task goes back at once, so that another worker can take it. After
  the third attempt the server hears why there is no zip.

## The files of a project

An agent reads and saves the files of its project with tools. The README of the folder
`config` lists them.

- An agent hears with its first message what persons gave the project: the 30 files
  saved last and how many more there are, the links and the folders. It hears of what
  its tools can open and of what an agent that it can spawn opens. The coordinator hears
  of the files there. The text stands in the timeline of the run.
- The instructions of an agent name none of it. They stay the same when a person adds
  something, and with them the cache of the provider.
- An agent that works already is not told of a new file, link or folder. It can open one
  at once when somebody names it, and one that a person removed is gone at once.
- A file goes to the server and comes from it in parts, over the same connection as
  everything else.
- `save_result` takes a file from the workplace. It follows no link out of it, and it takes
  nothing from the folder `.git`. A file that holds the credential for the remote as it
  is, is refused. One that hides it, such as a packed file, is not recognized.
- A file of the working copy is saved with its path in the repository, so that everybody
  sees that it is a copy. Git says whether the file gets into the repository. One that Git
  ignores does not, nor one above the limit for a commit, nor one from the part `temp`.
  Such a file is saved without a path. So is one of which Git can say nothing, and one in
  a repository that was begun inside of the copy.
- An agent knows the version of a file that it read, fetched or saved as the newest one.
  It saves a whole file only on top of a version that it knows. The stored steps hold
  the number, and the model does not see it. So it also counts after the agent has
  waited, or when another worker goes on. Otherwise nothing is saved. The agent is told
  from whom the newest version is, and that another document needs another name.
- A copy of a file in the repository also follows another copy of the same file, since
  the repository decides there. It does not follow a version of a person that the agent
  has not seen.
- A file that holds the same as the newest version gets no new one.
- Two can change a file at the same time. `change_project_file` then makes its change
  anew on the newer version, up to three times.
- A worker that does not reach the files of a project says so to the agent.
- `read_project_file` reads a text that is not UTF-8 too. One that begins with the mark of
  UTF-16 is read as such. Any other is read as Windows-1252, when the ending of its name
  says that it is a text and when it holds no control character. The answer names the
  encoding. A text in a third one is not recognized, so some of its letters come out
  wrong. `change_project_file` refuses all of them, since it would save them in UTF-8.
- An agent that would leave a file behind is reminded once before it ends, when it has a
  workplace of its own and the tool `save_result`. It hears of the files in `temp` when
  it saved nothing, and of files that are too large for a commit. Whether it then saves
  one is its choice. A folder of `temp` that has the name of a skill which the agent
  loaded is left out.
- The same reminder names the branches of agents below it that it did not merge, and
  their points that it did not decide on. It comes once and costs one more request to
  the model. An event of the run holds what the agent was told. When a worker is lost
  between the stored step and its report, this event is missing, as that of a message of
  a person is.

## The files of a project on a disk

A project says where its files lie: at the server or on a disk. For the second the option
`--files` names a folder, and every worker needs the same one:

```
benethos-officina-worker work --files path/to/files
```

- The files of a project lie in one folder below it. Its name is that of the project with
  its id. The id counts, so the folder is found again when the project has another name.
- A person opens the files there. The first version has its plain name, such as
  `fees.csv`, and the next one is `fees (2).csv`.
- The worker reports each file that an agent saved. The server keeps that list and not the
  content. What a person does in the folder is not in the list.
- When the report does not reach the server, the worker removes the file again. A worker
  that is killed between the two leaves it, and it then counts as one that a person put
  there.
- A paper that a person puts into the folder counts as a file of the project, when its
  name is one word with an ending. Every agent of the project whose type has the tools for
  these files can read it.
- A result that a person removed stays on the disk. The server names it, so no agent is
  told of it, and a new file of its name gets the next version.
- The server names the 500 results that were saved last. With more of them the list of an
  agent leaves out every file that the server does not name, since it can be a result
  or one of a person. The agent is told how many, and reads them by name.
- A name leads to no other folder. A link in the folder is no file of the project.
- Two names that differ in small and large letters alone are refused, since some disks
  take them for one file.
- The disk has to know hard links. With one the worker gives a file its number, so two
  workers that save at once never write over each other.
- The folder does not lie in the one of `--repositories` or `--copies`, and none of them
  in it.

## The folders of a project

A project can name folders that its agents read. The option `--folders` names the folder
in which they lie, each under the name that the project gives:

```
benethos-officina-worker work --folders path/to/folders
```

- The server knows the names alone and no path. The worker asks it for them each time an
  agent reads a folder.
- The tools `read_file` and `list_folder` read such a folder as it is at that moment. No
  copy is made. A person who changes a file meanwhile can be read in the middle of it.
- No tool writes there. No container sees it.
- A link is not followed when it leads out of the folder. A link in the place of the
  folder itself is refused too.
- Whoever names a folder in a project gives every agent of that project all that is in it.
  An agent can put what it read into an answer, a file, a commit or a question to the web.
- A worker without the option, or without a folder of that name, says so to the agent.
- The folder does not lie in the one of `--repositories`, `--copies` or `--files`, and
  none of them in it.
- An agent without a workplace has no working directory in a project without a
  repository. It reads the folders of the project and nothing else.

## The remote of a project

A project can also name the address of its repository at a Git server. The folder at
the worker is still needed. The remote comes on top of it.

- The first worker of a run fetches every branch of the remote before the run starts.
  It does so itself, and not in a container. What it fetched lies in the folder below
  `refs/officina/remotes`, so no branch of a person moves.
- After that it fetches the tags of the remote to `refs/officina/tags`. A person can
  choose one for an archive. No agent sees them and no run needs them. So the run starts
  without them when they do not come within 30 seconds.
- The run starts at the branch of the remote that the project names, or at the one
  that the remote names itself. When the thread has left work, the run starts at that
  work in the folder. The server keeps what the remote pointed to at that time.
- A repository that the system made has no remote. A person can enter one later. A new
  thread then starts at the remote, and a thread that has left work goes on there. The
  two have no commit in common, and a run fails when the remote is empty. So push the
  repository to the new remote before you enter its address. The limit for large files
  stays.
- The worker asks the server for the credential of the remote and keeps it in memory.
  Git gets it through its environment, so no list of processes shows it.
- A run fails with a reason when the remote does not answer, when it refuses the
  credential or when it lacks the branch. Git follows no address that the remote
  sends it to instead.
- When somebody rewrites a branch of the remote while a run goes on, the commit at
  which the run started can be gone. An agent that begins later then fails and says
  so.

An agent whose type names `remote: true` works with the remote itself, with Git on the
command line. Its working copy knows the remote as `origin`. That needs a worker that
runs commands.

- The credential lies in a file of settings inside `.git` of the copy, which only the
  user of the worker can read. Git adds it to a request to this one address. The
  address itself holds no credential, so `git remote -v` shows none.
- The worker writes the file before the first command of a turn that gets it. It removes
  the file before a command that a fixed rule allowed, and when the turn ends. When a
  worker is lost, the file stays until the next turn or until the copy is closed.
- The worker strikes the credential from every result of a tool before the model, an
  event or a log gets it. It strikes the plain secret, the header, and both in base64,
  in hexadecimal and as a part of an address. A piece of 12 characters is enough.
- An event names each branch that a command pushed. The copy says which one that is, and
  the worker then asks the remote whether it has the branch at that commit. When the
  remote does not answer, there is no event but a line in the log of the worker.

This has limits.

- A command can read the credential, since Git there has to. The worker finds only the
  usual forms of it. A command that hides it in another form or writes it into a file
  that is committed is not caught. Give a project a credential for its one repository
  and nothing else.
- Nothing holds which branches a push changes. The rules of the Git server can, such as
  a protected branch.
- A push that names an address in place of `origin` is not reported.
- When two agents share a copy at the same time, the end of one turn takes the
  credential away from the other. So does a command that a fixed rule allowed.

### A request to merge

A project can name the product of its Git server. A request to merge is then opened there
when a result is confirmed. An agent writes the text of the request, and the worker opens it
with a push. So it needs no API of the server and no further credential.

| Product | What the push does | How the worker finds the request |
|---|---|---|
| `forgejo`, `gitea` | It goes to `refs/for/<target>/<branch>` and opens the request. | `refs/pull/<number>/head` |
| `gitlab` | It makes the branch, and its options open the request. | `refs/merge-requests/<number>/head` |
| `github` | It makes the branch. A person opens the request there. | The branch itself |

- The agent ends its run with the text, by the tool `end_request_to_merge`. The worker then
  pushes the confirmed commit and nothing else. No model writes or sees the command.
- The push runs in the folder of the project, where no command of an agent ran, and without
  hooks. The credential is in the environment of this one call.
- The commands of the agent get neither the credential nor a network in such a run,
  whatever its type says. A fixed rule refuses the usual forms of `git push`, `git config`
  and `git -c`, which only spares the agent a try.
- A text that holds the credential or has the form of a password, a token or a key is
  refused, and so is one with more than 4,000 characters. Nothing is pushed then, and the
  agent writes it anew.
- The worker looks at the remote before the push and after it. A request at the confirmed
  commit counts when it is new or when the remote names it in its answer to this push. It
  looks three times, one second apart.
- A request that was there before and that the remote does not name is not claimed. The
  result then says that it exists and that this run did not make it.
- The worker makes the address of the page from the address of the remote and the number.
- When the server knows no branch to merge into, it is the one that the remote names
  itself. A name with other signs than letters, digits, `.`, `_`, `/`, `+` and `-` is
  refused.
- GitLab takes a line that begins with a slash for a command, such as one to merge. The
  worker puts a backslash in front of it.
- The title is the one of the thread. When it holds the credential or has the form of a
  secret, the name of the branch is sent in its place.
- Signs that nobody sees are taken out of the title and the text before they are checked.
  What was checked is what is sent.
- The title and the text leave the system. Everybody who reads the project at its Git
  server can read them.

Forgejo 15.0.15 and Gitea 29.0.0 were tried. The form for GitLab was read in its
documentation and not tried.

A second push of another commit for the same thread was tried with both servers by hand. No
way of the system leads there today, since a thread stays closed once its request was made.
Both servers do the same:

- An open request moves to the new commit when that follows from the one before. It keeps
  its earlier title and text. The answer of the run says that it can.
- When the new commit does not follow from it, the server refuses the push. The request
  stays as it is.
- When the earlier request is merged or closed, a new one opens.

This has limits.

- Git does not show who made a request or whether it is still open. When somebody opens
  one at the same commit during the push, and the remote names none in its answer, the
  worker can take it for its own.
- Gitea refuses a second push of the same commit. When a worker is lost after its push, the
  next one finds the request and says that it did not make it.
- A token of Gitea 29.0.0 could not be limited to one repository in the trial. It reaches
  every repository of its user. Use a user of its own for it.
- Work that goes on after a request needs a new thread. That makes a second request.
- When the answer to the push names the page of a request at the confirmed commit, that
  request counts as the one of this run.
- Up to 1,000 characters of what the Git server answered go into the answer of the run, the
  result of the thread and the notice to the coordinator, without the signs that nobody
  sees. The Git server is trusted with that.
- The text can cite what the copy holds. The copy holds the objects of the whole folder of
  the project, also work of other threads that nobody confirmed.
- The settings of Git of the folder of the project count for the push, apart from those
  that the call takes away.
- The table of forms does not know every secret. The name of the branch is made from the
  title of the thread and is not checked.
- The system does not learn that a request was merged, refused or commented on.

## Workplaces and working copies

An agent whose type asks for a workplace changes files. The worker makes one folder for
it with a fixed set of parts:

| Part | What lies there |
|---|---|
| `working-copy` | The copy. It is a clone of the repository of the run, which needs a commit then. What lies here becomes the branch. In a project without a repository this part is missing. |
| `temp` | Work in between. Nothing of it becomes part of a branch. Without a copy an agent works here. |
| `skills` | The skills that an agent loaded, each in a folder with its name. Nothing of it becomes part of a branch. |

The option `--copies` names the folder in which the workplaces lie:

```
benethos-officina-worker work --copies path/to/copies
```

- The tools for files take a place beside a path: `working-copy` or `temp`. The path
  begins there and does not lead out. Without a place a path is one as in a command. It
  begins in the copy, or in `temp` when there is none, and `../temp/notes.txt` is a file
  of the other part. Every agent with a workplace is told of both parts.
- A workplace lasts as long as its agent and is removed after the work is stored. An
  agent that works in the copy of the agent above shares the whole workplace.
- A command can put a link in the place of a part. The worker looks at a part before
  each use and refuses a link. The tools for files open the folders of a path one after
  the other and follow no link there. So a command does not lead them out, also when it
  puts a link in the place of a folder at the very moment of the use. A worker on
  Windows opens a path as a whole. It runs no command.
- Beside the parts lies the folder `.cache`. The programs of a command keep there what
  they need again: the caches of uv and pip, temporary files and the packages that pip
  installs without an environment. A plain list of the folders does not show it. It goes
  with the workplace.
- Nothing limits the size of a workplace. A command does not start when the disk has less
  than 2 gigabytes left, and the agent reads why. A full limit needs a file system with
  quotas. A disk of its own for the folder of `--copies` is the simple way.

- An agent below another one gets a copy of the copy above, and Git looks at every object
  that crosses. Small faults that old programs left in a history count for nothing there.
  That needs Git 2.48 or newer on the machine of the worker. With an older one an old
  history can keep the agent from getting a copy.
- A copy holds what is committed. Changes that a person did not commit are not
  in it. The same holds for the copy of an agent below another one: it is made
  from what the agent above has committed.
- Storing a copy changes no file of the repository and pushes nothing. What happens to a
  confirmed result is said below.
- All workers of one pool need the same folders, so they run on one machine.
- Without the option an agent that needs a copy fails and says why.
- A worker that is killed while it makes a workplace leaves a folder that is half made. A
  worker that starts removes those that nobody changed for a day.
- Git runs without the settings of the person who started the worker. A
  repository that keeps files with Git LFS gives a copy with their placeholders.
- When the agent that a copy was made for has finished, its work is a branch in
  the repository that the copy came from. What it did not commit is committed
  first. A lock that a killed Git left in the copy is removed before that. The name of the
  branch begins with `officina/`. Then the copy is removed.
- A commit in a copy names the agent that the copy was made for. The name is `An agent of
  Officina`, and the address holds the first eight characters of the id of the agent. That
  stays so when a command gives another name with `user.name`. With `--author` an agent can
  still say whom a change is from. The one who committed it is the agent all the same.
- An agent can begin a repository in a folder of its copy, and so can a program that sets
  up a project. Git keeps a pointer for such a folder and none of its files. A hook in each
  copy refuses a commit that would add one. It names the folder and says how the files come
  in. An agent can go around it.
- Before the worker stores the work, it puts each such repository away that is left. So its
  files come into the branch. The history in there goes with the workplace. A submodule that
  the project has stays as it is, and so does one that came with a merge. What an agent
  writes into the folder of a submodule is not stored.
- A second working tree of the copy, made with `git worktree add`, holds the files of the
  project once more. The worker leaves such a folder out as a whole.
- The worker stores the branch that is checked out in the copy at the end. What an agent did
  on another branch or in a second working tree is stored only when it was merged into that
  one.
- A project can give each of its threads a branch with a lasting name:
  `officina/<project>_<id>/<thread>_<id>`, with the name of the project, the short form
  of the thread and the whole id of each. The worker moves it to the work of a run,
  forward only. It stays where it is when it holds a commit that the work does not, and
  when it is checked out somewhere. The work then lies in its own branch, and an event
  says so. Every agent of the run is told the name of this branch, so that it makes none
  of its own. On Windows, Git needs the setting `core.longPaths` for the longest of
  these names. The worker sets it for its own calls.
- Every copy begins at the start of the run, whatever other agents changed since. An
  agent that spawns another one can name an agent that has finished. The new copy
  then begins with the last commit of that one. The server knows the commit and refuses
  a name that does not fit. Only an agent without a copy can name one. Two agents can
  begin with the same work. Each then has a copy and a branch of its own.
- An agent that changed nothing leaves no branch.
- A branch of an agent below that the agent did not merge goes along to the same place,
  beside its work. An event of the agent names it. When the work of the agent itself does
  not count, every branch from below goes along. So no work is lost with a copy.
- When the result of a thread is confirmed, the server asks a worker to move the branch
  that threads start from. The worker moves it forward only. It does not touch a file that
  a person changed. No agent and no container takes part.
- When an agent brought that branch and a result together, the worker first lets Git merge
  the same two commits and compares. That merge is made in the store of the repository
  alone. No branch and no file shows it, and it is never used as work. It needs Git 2.38 or
  newer.
- What the agent changes that checks such a merge is not stored. Its copy goes with it.
- Work that cannot be stored stays in its workplace, whose name then ends with
  `.closing`. The log of the worker says so.
- An agent can fail or be stopped while no worker has it. The server then hands
  out a task to close its copy. A worker stores the work as a branch in the same
  way and removes the copy. A copy is closed after the copies made from it. Such
  work does not move the branch of a thread, and no later run starts at it. The
  record that the next run gets names its branch. The agent above gets the result, and
  the next run of the thread begins, when the copy is closed.
- A worker tries three times to close a copy, whatever goes wrong. After that the work
  stays in its folder. An event of the agent names the folder, and
  the log of the worker gives its whole path. A worker without `--copies` leaves the copy
  to another one.
- A worker tries three times as well to bring a confirmed result in, whatever goes wrong.
  After that the server hears that it failed, and the next result has its turn.
- Do not run Git on the machine in such a folder. The settings of Git in there come from an
  agent and can name programs, which would run as you. The files can be read as they are.
  The worker gives the folder `.git` the name `git-of-the-agent` when commands can have run
  in the workplace, so Git finds no repository there. An agent can have made another one in
  a folder below. Read the history in a container without a network:

  ```
  docker run --rm --network none --user "$(id -u):$(id -g)" \
      --mount type=bind,source=<folder>,target=/workplace \
      --workdir /workplace/working-copy benethos-officina-sandbox \
      git --git-dir=git-of-the-agent --work-tree=. log --stat
  ```

## Commands

An agent whose type names the tool `run_command` runs shell commands. Each of them
runs in the sandbox, a container of [Docker](https://docs.docker.com/engine/). The
variable `OFFICINA_WORKER_SANDBOX_IMAGE` names its image. The folder
[containers/sandbox](../../containers/sandbox/README.md) holds a first one.

- A worker runs commands only on Linux, and not as root. The command `docker` has
  to work for its user, and the image has to be there. The worker never fetches an
  image. Its log says at the start whether it runs commands.
- A worker that runs none refuses each command and says so to the model.
- A command passes the check of the agent type first. The
  [README of the folder config](../../config/README.md) describes checks. When the
  judge is unsure and the check asks a person, the turn ends and the agent waits. A
  person allows or refuses the command through the API of the server. Otherwise
  such a command is refused.
- The judge sees the command, the task, the type of the agent and the names of the skills
  that lie in the workplace as a person chose them. For a type that works with a remote it
  sees the instructions of the project too, since they can ask for a push.
- The judge can read text files of the workplace, such as a script that the command runs.
  A long file comes in parts of at most 16,000 characters, and the end of each says how
  many there are. The judge can read five parts for one command. That is enough for a
  script of about 1,000 lines and a second one that it loads. It gets nothing from a
  folder `.git`, and the credential for the remote is struck out.
- The judge does not see everything. A script can load another one. What an earlier command
  left running can change a file after the judge has read it. A text can mislead the judge.
  The sandbox stays the border.
- A workplace has one sandbox. It sees the workplace as its only folder, at
  `/workplace`, and has no network. A command begins in the copy, or in `temp` when
  there is none. The file system is read-only apart from the workplace and `/tmp`. The
  sandbox gets no variable and no file of the worker.
- `/tmp` holds 256 megabytes, and nothing that lies there can be run. So the worker sets
  `XDG_CACHE_HOME`, `TMPDIR` and `PYTHONUSERBASE` for a command. They lead to the folder
  `.cache` of the workplace. `HOME` stays `/tmp`. Git reads settings there that can start
  a program, and they shall not last as long as the workplace.
- A sandbox gets one gigabyte of memory, 256 processes and at most four processors. A file
  has at most 2 gigabytes. A program that crashes leaves no file with its memory.
- For a type with `network: true` the workplace gets a second container with a network
  of its own. A command that the judge or a person allowed runs there. One that a fixed
  rule allowed, such as a plain run of the tests, runs in the first container and gets no
  credential for a remote. A program that an earlier command left running in the second
  one is not seen in the first. The second one can reach the internet, but no other
  container of an agent. Expect that it reaches the local network of the machine too.
  This is not tested.
- A command ends after 300 seconds. What it left running in the background runs on
  until the sandbox is removed. When that leaves no room for another program, the worker
  removes the sandbox after the next command that fails, and the model reads so.
- A command that is broken off, since its worker is stopped, ends in the sandbox too. So
  does what it started.
- When the worker of a turn was lost or stopped, the next one removes the sandbox of the
  workplace before the agent goes on. The agent makes a call without a result again, and
  the first try must not run beside it. What the agent left running in the background ends
  with it. An agent that works in the workplace of another one leaves the sandbox as it
  is, since others can use it at the same time.
- The model gets the exit code and the output. The middle of a long output is left
  out. After 10 million bytes the worker stops reading.
- A pipe ends with the code of its last part that failed, so a failed test shows
  behind `| tail` too. A program can end with the code 141 when `head` stops reading
  early. That is no fault of the program, and the model is told so. A chain with `;`
  ends with the code of its last part.
- A worker that has a sandbox runs Git there for every copy that an agent works in. A
  command can leave a hook or a setting behind that names a program. A worker without one
  stores a copy only when no command ran in it.
- The containers go with the workplace.

## Pictures and documents

The tool `read_project_file` returns the text of a PDF, a Word document and an Excel table
in parts, as it does for a text file. It shows a picture to an agent whose model can see.
The package holds a program that makes both ready.

The tool `read_file` does the same with a file in the workplace, in the repository or in
a folder of the project. The container, the limits and the program are the same. A file
that begins neither as a picture nor as a document takes no container.

- A file can be made to do harm to the program that opens it. So the worker opens none
  itself. The program runs in a container of its own, from the image of the sandbox.
  That container sees no folder and no network. It gets the bytes of one file, and it is
  gone afterwards. It has the limits of a sandbox and 120 seconds. A worker opens one
  file at a time.
- It works for an agent without a workplace too, and no model checks it, since no agent
  wrote the program. A worker that runs no containers reads text files alone and says so.
- The worker keeps the last 20 files that were opened, so the next part of a document
  needs no second container.
- The image holds the libraries. The program comes with the worker, so a change of it
  needs no new image.
- The content says what a file is. The ending of its name is not looked at.
- The text of a document has at most 3 million characters. Where something was left out
  a line says so. A document whose parts are larger than 200 megabytes when they are
  unpacked is refused.

| Kind | What comes out |
|---|---|
| PNG, JPEG, WebP, GIF, HEIC | The picture, upright, with at most 3 megabytes. No side has more than 2,576 pixels, and it has at most 4,784 fields of 28 by 28 pixels. Of a GIF it is the first one. A photo is a JPEG again. Any other picture is a PNG, or a JPEG on white when that would be too large. |
| PDF, with a page | This page as a picture, with the limits of a picture above. |
| PDF | The text page by page, in the order in which the file holds it. A page without a text says so. What was filled into the fields of a form stands at the end. |
| Word, `.docx` | The headings, paragraphs, lists and tables in their order, with the numbers that Word shows. The place of a picture, a chart or a drawing is named. The headers of the pages stand before the text. The footers, the notes and the comments stand after it. |
| Excel, `.xlsx` | The rows sheet by sheet. Each row begins with its number, and each value with the letter of its column. Of a formula it is the stored value, or the formula itself when nobody calculated it. |

- A Claude model from 4.7 on leaves a picture of this size as it is. The answer of the
  tool says how large the picture is and with what size the agent gets it. An older
  Claude model makes it smaller by itself.
- A picture that a person sent with a task or with a text of a chat stands right behind that
  text, so the agent need not open it. This holds for the first agent of the run and when
  its type names `read_project_file`. A picture that came with a message or with an answer
  the agent opens with the tool. When one cannot be shown, a sentence says why.
- An agent has at most 20 pictures in its history, since each request to its model holds
  all of them. After a compaction the count begins again. `MOST_PICTURES` in
  `reading/reader.py` is the one place for this
  number. A request with 20 pictures and 61 megabytes passed the gateway on 2026-12-30.
  The provider names 128 megabytes as its own limit.
- A picture costs about one token for each field. A photo of 1,659 by 2,212 pixels added
  about 4,750 tokens to a request to Claude Haiku on 2026-12-30. A later request of the
  same run read it from the cache of the provider, also in the turn after an answer. The
  next run begins without the picture and pays for it anew when it opens it.
- No event and no stored step holds a picture. The step names the file, a checksum of
  the file and one of what the model got. Of a file of the project it names the version
  too. When the agent goes on in a later turn, the worker makes the picture ready again.
- When that is not possible any more, a sentence stands in the place of the picture and
  says why. The file can be gone, another one can have its name, or the model takes no
  pictures now. A chart that a command drew anew is such another file. A picture that
  comes out in another way than before is shown, and a warning stands in the log.
- A picture is opened as a whole, so one that is broken is found. It is written anew.
  Nothing of what a camera noted goes along, such as the place. The same file gives the
  same picture each time.
- A picture with more than 100 million pixels is refused. A WebP needs more memory than
  the others. On 2026-12-30 one with 60 million pixels came through and one with 70
  million did not.
- A photo in the format HEIC, as many phones store it, is opened by the program
  `heif-thumbnailer` of the image. An image without it refuses such a photo and says so.
  On 2026-12-30 one with 12 million pixels took 2.5 seconds and one with 48 million 10
  seconds. The photo lies upright by the file itself, so the answer does not say that it
  was turned.
- Both tools take the number of a page. The agent then sees this page of a PDF, one with
  each call, and it counts as one of its pictures. What was filled into a form is on it.
- The text of a PDF begins with the numbers of the pages that hold no text. Of a PDF
  without any text the agent is told how many pages it has. An agent whose model takes no
  picture is told to ask for the text.
- A page is drawn with 2,576 pixels at most on its longer side. The size of the paper in
  the file decides on the shape alone, so no file can ask for a larger picture. A page
  with a size of zero or of more than 35 metres is refused.
- On 2026-12-31 a page with text took 0.01 seconds to draw and a scan with 300 points an
  inch 0.09 seconds. The container for it takes longer than that.
- The library `pypdfium2` of the image draws the page. An image without it still gives the
  text of a PDF, and refuses a page with a sentence.
- A file that asks for a password is refused.
- In a Word document with tracked changes the text counts as if all of them were
  accepted.

## Skills

An agent gets the names and the descriptions of the skills that it may use. The README of
the folder [`config`](../../config/README.md) says what a skill is.

- The tool `load_skill` returns the instructions of a skill and names its files. The tool
  `read_skill_file` reads one of them, whole or in parts. An agent that may use a skill
  has both.
- When the agent has a workplace, the files of the skill are written into the folder
  `skills/<name>` there. For a command that is `../skills/<name>`. The files below
  `scripts` can be run as programs. To load the skill again replaces the folder, and with
  it what the agent changed there. A link that a command put there is not followed.
- A command can write there, and whoever checks a command takes these files as they were
  loaded. So the worker compares the folder before each command that holds the word
  `skills`, and puts a changed skill there anew. The judge gets the names of these skills.
  It reads any other program in that folder like a script of the agent. The worker does
  not see a script of the agent
  that runs or changes such a program by itself.
- A program of a skill runs as any other command of the agent. It passes the same check
  and has a network only when the type allows one.
- Before that the worker looks whether the image of the sandbox holds what the skill
  needs. It asks in a container of its own that sees no folder and no network. It asks
  once for each name, and again after a build made another image. The image needs
  `python3` for this.
- When something is missing, an agent whose commands have a network is told what it is. It
  can add a package to its workplace. An agent without one does not get the skill and is
  told why. For an agent that runs no commands nobody looks, and it gets the instructions.
- The event `skill_load_ended` says how it went and what was missing.
- What an agent loaded stays in its stored steps, so a later turn has it too.

## Models

The variable `OFFICINA_WORKER_MODELS` says what stands behind the name of a model,
as a table in JSON. An entry has one of two ways:

```
{
  "default": {"way": "gateway", "name": "anthropic/haiku", "protocol": "anthropic", "model": "claude-haiku-5-5"},
  "other": {"way": "gateway", "name": "NAME"},
  "large": {"way": "direct", "name": "anthropic:MODEL", "key": "KEY"},
  "local": {"way": "direct", "name": "openai-chat:MODEL", "address": "http://127.0.0.1:8080/v1", "needs_key": false}
}
```

- `gateway` asks the gateway that the settings name, with the key of the gateway.
  Each request carries the ids of its run, its agent and its project in a header. The
  gateway stores them with what the request cost and does not pass them on. The
  header `User-Agent` names this system and its version. A request that goes to a
  provider directly carries neither.
- An entry of the gateway can name the protocol. `anthropic` is for a Claude model.
  `model` then gives its real name, since the framework knows by it how long an answer
  can be and what the model does. Without a protocol the gateway is asked with that of
  OpenAI, which suits every model that it offers.
- With the protocol of Anthropic the provider keeps the prompt in a cache, through the
  gateway and directly. The next request of the agent reads it from there at a small
  part of the price. `"cache": "5m"` keeps it for five minutes after its last use and is
  the default. `"1h"` keeps it for an hour, and writing to the cache then costs twice the
  price of the input in place of 1.25 times.
- With this protocol the thinking of a model goes back to it with the next request. It
  is stored with the steps of the agent. An answer that is too large for that is
  stored without its thinking, and the log of the worker says so.
- The provider refuses returned thinking when the text before it has changed. That
  happens when a person edits a type or a project while an agent waits. The worker
  then asks once more without the old thinking, and a warning stands in its log.
- `direct` asks a provider. The name begins with `anthropic`, `openai`,
  `openai-responses` or `openai-chat`. Every other provider is refused. `openai` and
  `openai-responses` mean the newer protocol of OpenAI, `openai-chat` the older one,
  which many other servers speak too.
- An entry with the way `direct` holds the key of the provider. `address` leads to
  another server than that of the provider. A server that speaks the protocol of
  OpenAI and takes no key gets `"needs_key": false`.
- `"context_window"` gives the number of tokens that the context of the model holds.
  The pages show how full it is. The framework knows the number for a Claude model by
  its real name and for some others. An entry goes before what the framework knows.
  Without either the pages say that the size is unknown.
- `"compact_at"` gives the size of a context at which the history of an agent is
  compacted, in tokens or as a share of the context window, such as `"60%"`. Without it
  that is 80,000 tokens for Claude Haiku, which costs several times as much once a
  prompt passes 100,000 tokens, and 150,000 tokens for every other model. For a smaller
  window that is known it is at most 70 % of it.
- `"efforts"` lists the levels of effort that the model takes, such as `["low",
  "high"]`. The names are `low`, `medium`, `high`, `xhigh` and `max`. The field `effort`
  of an agent type is sent only when its level is in the list. The framework knows the
  levels of a Claude model, so an entry for one needs no list. A list there can only
  leave levels out.
- `"effort"` is the level for an agent whose type names none, or one that the model
  lacks. It holds for the judge of a check too. The worker writes a warning into its
  log when it takes the place of another level. Without the two fields nothing is sent
  to a model that is no Claude model.
- List only the levels that the provider names for the model. Measured on 2026-12-29
  through the gateway: one provider answered an unknown level with an error that named
  the right ones. Another one took it without a word and let the model think at its
  highest level. It did the same when a request named no level.
- `"max_output"` is the most tokens of one answer, the thinking included. Without it a
  Claude model is asked for up to as many as the framework knows for it, 128,000 for
  the newer ones. For any other model the limit is that of its provider.
- `"sees"` says whether the model takes pictures. Without it a model does that is asked
  with the protocol of Anthropic, and any other does not. An agent whose model does not
  see gets no picture and is told so.
- An answer that reaches the largest output fails its agent, also when it is a text that
  could be read. The reason names the number of tokens and this field. What the agent
  did in its working copy is stored as a branch.
- The worker reads every answer while it arrives. `"streams": false` is for a server
  that cannot send an answer in parts, or does not say at its end how many tokens it
  took.
- An entry that does not fit fails the agent that uses it, with the reason.
- A request to a model is built from these settings alone. The libraries of the
  providers also read variables such as `ANTHROPIC_API_KEY`, `OPENAI_BASE_URL` and
  `ANTHROPIC_CUSTOM_HEADERS` by themselves. The worker takes no address, no key and no
  header from them.
- The variables for a proxy, such as `HTTPS_PROXY`, still apply.

## The web

An agent whose type names the tool `search_web` can ask the web one question at a
time. The variable `OFFICINA_WORKER_SEARCH_MODEL` switches this on. It holds the
logical name of a model that stands in `OFFICINA_WORKER_MODELS`. Without it every
search fails with a reason. The log says at the start whether the worker searches.

- A search is a request of its own to that model. The search runs at the provider of
  the model, so the worker contacts no search service.
- Only the search of Anthropic is supported, directly or through the gateway. An entry
  of the gateway then has to name the protocol of Anthropic. With another one the
  worker does not search, and its log says why.
- The question leaves the system. The agent is told to put nothing private into it.
  Nothing checks that. A question has 400 characters at most.
- The agent gets a few lines that the model wrote about the results, with the pages
  they come from, and the list of the pages. Each line is marked, and the agent is
  told that they come from outside.
- Every search is an event of the run, also one that failed. It holds the question, what
  the provider was asked, the pages and the tokens.
- The tool `read_page` reads a page as plain text, 20,000 characters at a time. It
  reads only an address that a search of the same run returned, or a link of the
  project. The server knows which these are.
- A project names its links, each with a name and an address. An agent gives the name.
  The worker asks the server for the address each time.
  Reading one needs no model for the search. Whoever names a link lets the workers ask
  that address, so put no secret into it.
- A link leads inside a network only when a person marked it for that. The worker then
  asks any address that it can reach itself, on the machine it runs on as well. The page
  can send on within the same host and the same port, or from port 80 to port 443. An
  address at which the machines of a cloud provider get their credentials is refused in
  every case.
- The worker fetches the page itself. Without that mark it refuses an address inside a
  network, also when a name leads to one. When a page sends on to another address it
  follows on the same host alone, three times at most. A page has 15 seconds and 2
  megabytes.
- The guard for this is a part of Pydantic AI that is marked as private. `web/pages`
  alone uses it. When a release takes it away, no page is read.
- A page that a script builds in the browser gives little text or none. A page that is
  no text, such as a PDF, is not read.
- A turn of an agent has three searches and five pages. One search costs about 1.2 US
  cents with Claude Haiku, at the prices of December 2026.

### Source code behind a link

A link can lead to a Git repository that is open to everybody. An agent that reads links
then looks into its files with `list_folder` and `read_file`, and gives the name of the
link as the place.

- The worker fetches the newest state of the main branch, without the history. Git runs
  in a container of its own that sees no folder of this machine and is gone afterwards.
  So a worker without a sandbox fetches none.
- Git gets no credential of any kind, also not the one for the remote of the project. A
  repository that asks for one is refused, and so is an address with a name or a
  password in it.
- The worker looks at the address first, by the rules for a page. Git connects to the
  address that was looked at and follows no other one that the server sends it to. When
  the address leads to no repository, the same one with `.git` at its end is tried.
- Fetching has 120 seconds. The files may have 100 megabytes together, and there may be
  20,000 of them. A repository above a limit is refused as a whole.
- The files lie in the folder `sources` below `--copies`, apart for each project. A copy
  is used for a day. The first reading after that fetches a new one. A copy older than
  two days is removed when the next one of the same address comes.
- No command sees the files, and nothing of them is run. A link in the repository becomes
  a small text file with the path that it names. Parts that lie in other repositories
  are not fetched, and a large file that Git keeps elsewhere is only named.
- The agent is told to take over ideas and to copy no code. Nothing checks that.

## When a provider is away

An agent does not fail because its provider or the gateway is away for a while.

- A request is repeated after a lost connection, a time that ran out, an overload, an error
  of the server and a rate limit. The waits are 2, 4, 8 seconds and so on, up to a minute.
  When the provider names a longer one, that one counts.
- After ten minutes the turn ends with a pause, and the worker is free. The variable
  `OFFICINA_WORKER_REPEAT_WITHIN` changes that time. It holds seconds. When the provider
  asks for a longer wait than is left, the pause begins at once.
- The server lets a paused agent go on later, after its last stored step. The README of the
  server says when, and when the agent fails for good. A turn after a pause repeats a
  request for one minute at most.
- A request that the provider refuses is not repeated. Neither is one for which there is no
  money left, also when the gateway has reached its spending limit. The agent fails then.
- An answer that broke off is not kept. A server that speaks the protocol of OpenAI can
  end one early without a sign of it, and the worker cannot tell. The request is made again as a whole, and it is
  paid again.
- The log names the kind of the error and its status for each attempt.
- When an agent fails, its page and the agent above read the same two. What the provider
  or the gateway answered is not passed on, since it can hold a part of a key.
- This holds for the requests of an agent. The judge of a command and the search of the web
  are asked once. A command that has no verdict counts as unsure.

## Signs of an answer

A model can think for minutes. While it answers the worker sends signs to the
server, and the pages show them.

- A sign says whether nothing has arrived yet, or whether the model thinks, writes or
  calls a tool. It holds the seconds since the request was sent and the tokens so far.
  No text of the answer is in it, and none of the thinking.
- The tokens are an estimate from the length of what arrived. A Claude model can keep
  its thinking back. The provider then sends an estimate of its own, and that one
  counts.
- A sign goes out when the phase changes, and otherwise every three seconds. The
  variable `OFFICINA_WORKER_SIGN_INTERVAL` changes that time. A last one says that the
  request is over.
- A sign is a plain message of NATS. No stream keeps it, and one that is lost is not
  sent again. A sign that cannot be sent disturbs no request.
- A model with `"streams": false` gives no signs. Nor do the model that judges a
  command and the one that searches the web.

## The sign that a worker is there

- A worker sends the server a sign when it starts and then every 30 seconds, also while an
  agent works. It is a plain message of NATS, as the signs above are.
- It holds an id that is made at the start, the logical names of the models, and whether
  the worker searches the web, runs commands and has the folder for files on a disk. It
  also names the repositories and the folders that a project can give, at most 1,000 of
  each. No path, address, key or name of the machine is in it.
- The names are looked up anew for each sign. When the disk fails or takes longer than five
  seconds, the sign goes out without them and says that the list is not whole.
- A worker that is stopped sends a last sign that it leaves.

## All workers trust each other

All workers sign in to NATS as one user, and the answers of the server go through NATS. So
a worker can read what the server answers to another one, such as a task or the credential
of a remote. This is a known limit. Run a worker only on a machine and for a person whom
all the others can trust. A user of its own in NATS for each worker is needed before
somebody else runs one. It is not built.

## A worker that is stopped

- When an agent is stopped, the server tells the worker that has it. The worker calls off
  the request to the model or the command that is under way, confirms the task and takes
  the next one. NATS does not keep that message. A worker that misses it learns of the
  stop with its next request to the server.
- A worker that is told to stop in the middle of a turn gives the turn back, and another
  one goes on after the last stored step. When the last event of the turn is stored
  already, it confirms the task and gives nothing back.
- The turn is given back once the server has read its events. The worker asks for two
  seconds. A server that is still behind then drops the events that it reads later, and
  the page lacks the newest lines of that turn. The steps are stored, and the sum of the
  tokens is right at the end of the agent.

## Messages of a person

A person can write to an agent through the API of the server while the agent is not
at its end.

- The model gets the message with its next request, behind the results of its calls.
  A request and a command that are under way are not broken off.
- An agent that waits for another agent or for a person gets the message together
  with the result, the answer or the verdict.
- An agent that has just given its last answer goes on when a message came with it.
  A message that comes later is not taken. An event of the agent says so. The same holds
  when its worker was lost after it had begun to store the work. The workplace is closed
  then, and the last answer stays the result. An agent that ends with a tool makes that
  call once more, and its model is not asked.
- Several messages keep their order. A worker that is lost loses none of them.

## A history that has become long

Every request to a model sends the whole history of an agent. When that has become long,
the worker compacts it:

1. The agent marks what a later agent has to know, with the tools of the memory. The
   coordinator of a project writes into its notes instead. An agent without the tools for
   it skips this.
2. It writes a summary of at most 8,000 characters. When it is longer, the agent is asked
   once more. That one counts up to 16,000 characters.
3. The history begins anew with one message, which is stored as a mark. It holds the
   task and what the memory and the project have now. Behind that stand the messages of
   persons, the questions to the level above with their answers, the summary, the points
   of the agent and the names of the skills that it had loaded.

- That happens before a request, when the history has the size that `compact_at` names.
  See [Models](#models). The size is that of the newest request and its answer. What
  came since is estimated, a picture with 4,784 tokens. An agent that was about to end and
  hears of something that is left gets that with its whole history. The history is
  compacted one request later.
- After a mark the history has to grow by a quarter of that size before the next one, and
  after a failure by a tenth.
- The requests go through the unchanged history, with the same instructions and tools, so
  the cache of the provider holds. A tool outside the memory does nothing until the
  summary is written.
- What a person asked a summary to keep stands in the mark. The agent is asked to keep it
  in every later summary too, until a person asks for another compaction.
- A compaction has at most six requests. They do not count into the limit for the
  requests of a turn, but their tokens count into those of the agent.
- When no summary comes, the history stays as it was and the agent goes on.
- A provider can refuse a request as too large. The agent then writes its summary without
  the newest large results, and it is told which calls they belong to. When that fails
  too, the agent fails. Whether the refusal is recognised depends on the framework, and
  it was not tried with a provider.
- A run that folds the talk of a console or of a chat is not compacted.
- In a chat the talk before the text of the person stays in front as it is, also behind a
  mark. What the agent did for its answer is compacted. The server folds the talk itself.
- The tool that ends a run refuses an answer a few times before the agent fails. That count
  begins again after a mark and in each turn. The limit for the requests of a turn still
  holds.
- An agent that ends by a tool alone can write its summary in words. That was tried with
  Claude Haiku alone.

### Instructions that change meanwhile

An agent keeps the instructions of its first turn in front of its history. When a person
changes those of the project, the agent is told the new ones behind the history at its
next turn. The same holds for the writing rules and the language that a person sets for all
projects, for the text that a user wrote for the own agents, and for what the agent is told
about its run, its thread and its workplace. So the thinking of the model so far still
counts, and the cache of the provider holds. The changed text is a part of the history, so it is told once.

- After a mark the newest instructions stand in front.
- What the files of the configuration say changes only with the server. That text stands
  in front as it is now. The model then loses its thinking of the turns before.
- A part that can change stands between marks with a name, such as `agent:project`. The
  framework writes them and one sentence that says what they mean.

## The talk of a chat

An agent of a chat gets what was said before with its briefing. The worker puts these texts
in front of the messages of the agent, as what the person wrote and what the model answered.
The summary of older texts comes first, when there is one, in a text that says what it is.
They are no steps of this agent, so nothing of them is stored again. A text that got no
answer is followed by a note that says so.

An answer for which the agent used tools is followed by a note too. It names the tools and
the files that were read. The note stands in front of the next text of the person and not in
the answer, since a model would write such a line itself then. The prompt is the text of the
person, with this note, and nothing else. The request of a later run then begins with the
same messages, and the cache of a provider can hold.

The pictures that came with the newest text go along with it. Those of an earlier text do
not. Its files are named there, and the agent opens them with `read_project_file`.

## The code

The modules lie in nine folders.

| Folder | What it holds | What it may import |
|---|---|---|
| `tools` | what an agent can do, with one module for each group of tools | `commands`, `reading`, `web`, `shared` |
| `web` | the search of the web and the pages it returns | `shared` |
| `commands` | the check of a shell command before it runs | `shared` |
| `copies` | the working copies and the calls of Git | `shared` |
| `files` | the files of a project on a disk | `shared` |
| `reading` | what makes a picture or a document ready for a model | `shared` |
| `connection` | the connection to the server over NATS, a messaging system | `shared` |
| `turns` | the work on a turn, from the task to the last event | the other eight, `agent` and `models` |
| `shared` | what several parts of the package use and what belongs to none of them | none |

`connection` is the only folder that imports the library of NATS. The test
`tests/test_folders.py` holds which folder may import which.

| Module | What it holds |
|---|---|
| `command` | the command |
| `models` | turns the logical name of a model into a model |
| `agent` | builds an agent from its type |
| `shared/below` | opens the files of a workplace without following a link |
| `tools/table` | which tools an agent gets |
| `tools/files` | the tools for the files and folders of the working directory |
| `tools/opening` | has a file opened that is no text, and shows an agent a picture |
| `tools/changes` | the tools that write and change files in a working copy |
| `tools/project_files` | the tools for the files of a project |
| `tools/attachments` | writes what an agent hears of the files, links and folders that persons gave its project |
| `tools/skills` | the tools that load a skill and read its files |
| `tools/commands` | the tool that runs a shell command |
| `tools/web` | the tools that search the web and read a page |
| `tools/parts` | gives a model a long text in parts |
| `tools/tree` | the tools to spawn an agent, to ask the level above and to answer |
| `tools/threads` | the tools for the threads of a project, which the coordinator has |
| `tools/links` | the tools with which the coordinator changes the links of its project |
| `tools/folders` | the tools with which the coordinator changes the folders of its project |
| `tools/instructions` | the tool with which the coordinator changes the instructions of its project |
| `tools/removing` | the tools with which the coordinator removes a file of its project |
| `tools/notes` | the tool with which the coordinator writes a note |
| `tools/memory` | the tools for the memory: keep a point, search, list and read |
| `tools/texts` | refuses a text of a model that cannot be sent |
| `tools/ending` | the tools that end a run when the server needs more than an answer |
| `tools/requests_to_merge` | the tool that ends a run with the text of a request to merge |
| `tools/ways_to_end` | which ways an agent has to end a turn |
| `tools/calls` | sends what the tools of `tree`, `threads`, `links`, `folders`, `removing`, `notes` and `memory` ask of the server |
| `tools/striking` | strikes the credential for the remote from what the tools give back |
| `tools/surroundings` | what the tools of an agent work on |
| `commands/check` | the fixed rules for a command and the judge, a model that decides the rest |
| `commands/scripts` | gives the judge the text of a script or another file of the workplace |
| `copies/copies` | makes and opens the workplaces and runs commands in them |
| `copies/closing` | stores the work in a copy, and removes or gives up its workplace |
| `copies/places` | finds the folder of a workplace, and what its commands and its Git run in |
| `copies/notes` | writes down beside a workplace how it was made, and reads that |
| `copies/branches` | clones a repository and brings work back as a branch |
| `copies/from_below` | finds the branches in a copy that agents below its owner left there |
| `copies/bringing_in` | moves the branch that threads start from forward to a confirmed result |
| `copies/repositories` | finds or makes the repository of a run and looks up the commit at which the run starts |
| `copies/states` | finds the branches and the tags that a person can choose, and the commit behind a choice |
| `copies/packing` | packs the files of a commit into a zip |
| `copies/hook` | writes the hook that refuses a commit of an agent with a large file, or without the files of a folder |
| `copies/inner_repositories` | takes in the files of a repository that lies inside of a copy, and leaves a second working tree of the copy out |
| `copies/large_files` | leaves files above a limit out when the work is stored |
| `copies/remotes` | fetches from the remote of a project into its folder, asks it what it has, and pushes one commit |
| `copies/origin` | lets the commands in a copy work with the remote |
| `copies/sources` | fetches the source code behind a link of a project |
| `copies/reading` | writes the files that agents without a working copy read, and removes them |
| `copies/errors` | the error for what cannot be done with a copy |
| `copies/folders` | removes a folder with everything in it, what is half made, and the locks that a killed Git left |
| `copies/git` | runs Git, on the machine of the worker or in a container |
| `files/disk` | keeps the files of a project in a folder of the machine |
| `reading/reader` | hands a file to the program below and reads its answer |
| `reading/program` | the program that opens a picture or a document. It runs in a container and imports nothing of the worker. The worker imports the forms of its answers and what tells a picture by its first bytes. |
| `connection/opening` | opens the connection and closes it |
| `connection/tasks` | takes tasks from the queue of the server |
| `connection/requests` | asks the server and reports the events |
| `connection/errors` | how NATS or the server can be away |
| `turns/worker` | takes the tasks and reports them as in progress |
| `turns/presence` | says to the server that the worker is there and what it can do |
| `turns/repeating` | asks a model again when its provider was away |
| `turns/signs` | reads an answer while it arrives and says how far it is |
| `turns/turn` | works through one turn of an agent |
| `turns/talk` | gives an agent the talk of its chat as messages |
| `turns/failures` | says what an agent failed with, without the words of a provider |
| `turns/whole` | refuses an answer that ended before its end |
| `turns/workplace` | gives an agent the working directory or its copy |
| `turns/remote` | asks for the credential of a remote and reports the pushes of an agent |
| `turns/requests_to_merge` | pushes a confirmed commit and looks which request to merge came of it |
| `turns/commands` | checks and runs the commands of an agent in one turn |
| `turns/attachments` | asks the server what persons gave the project of an agent |
| `turns/files` | reads and saves the files of a project, at the server or on a disk |
| `turns/skills` | the skills of an agent, which the server has |
| `turns/results` | reminds an agent of branches from below that it did not merge, of files that would not last and of points that it did not decide on |
| `turns/sources` | finds the source code behind a link for an agent |
| `turns/web` | searches the web and reads its pages for an agent in one turn |
| `turns/packing` | packs a repository for a person and hands it to the server in parts |
| `web/search` | makes the request for a search and reads its results |
| `web/pages` | fetches a page, with a guard for the network around the worker |
| `web/text` | turns a page into plain text |
| `turns/conversation` | stores each message between an agent and its model as a step, and begins with the newest mark of a compacted history |
| `turns/marks` | the form of such a mark |
| `turns/known` | what code reads out of a history, which a mark holds for the steps before it |
| `turns/size` | how large a history is and at which size it is compacted next |
| `turns/compacting` | says when a history is compacted, and does it |
| `turns/requests` | the requests of one compaction |
| `turns/beginning` | asks what an agent begins with now, after a compaction |
| `turns/wording` | what an agent is told when its history is compacted |
| `turns/reporting` | turns the steps into events |
| `shared/containers` | runs commands and programs of the worker in containers |
| `shared/networks` | makes and removes the networks of the sandboxes |
| `shared/runtime` | makes the calls of Docker. The only module that starts it. |
| `shared/contents` | looks whether the image of the sandbox holds a program or a package |
| `shared/folders` | the folders that a project names, each looked at before it is read |
| `shared/parts` | the parts of a workplace, each looked at before it is used |
| `shared/signing_in` | the credential for a remote, in the form that Git takes |
| `shared/settings` | the settings of a worker, read from environment variables |
| `shared/marks` | the ids that a request through the gateway carries |
| `shared/caller` | how this system names itself to those it asks |
| `shared/places` | says where an error came up, without its text |
| `shared/errors` | the errors of the connection that end a turn or the worker |

A new tool is a function in a module of `tools` and a line in `tools/table`. Its
name also goes into the shared contract, in `benethos_officina_common.descriptions.agent_types`, so
that the server accepts a type that names it.
