# The eighth slice

Written 2026-12-29. This file is the design of the eighth slice of
Officina: agents that work with Git and with a remote. A first part
of it was built on 2026-12-29: a project names a remote, the server
keeps its credential, and an engineer fetches and pushes on the
command line. A second part was built on 2026-12-31: a confirmed
result goes to the Git server of a project as a request to merge.
Two runs of it against a real model were made on that day. The rest
is a proposal. It follows the third slice in
[THIRD_SLICE.md](THIRD_SLICE.md) and the fourth in
[FOURTH_SLICE.md](FOURTH_SLICE.md). [IDEAS.md](IDEAS.md) holds the
ideas of the project, and [DECISIONS.md](DECISIONS.md) what is decided.

Only [section 1](#1-what-is-decided) lists decisions. Everything after
it is a proposal for this slice. It is not a decision for the project.
[Section 12](#12-choices-of-this-design) lists the choices that this
design made on its own. [Section 13](#13-open-points) lists what is
open.

**Contents**

- [1. What is decided](#1-what-is-decided)
- [2. Where the system stands](#2-where-the-system-stands)
- [3. What the slice does](#3-what-the-slice-does)
- [4. What it leaves out](#4-what-it-leaves-out)
- [5. The remote of a project](#5-the-remote-of-a-project)
- [6. The gate to the remote](#6-the-gate-to-the-remote)
- [7. What a type of agent gets](#7-what-a-type-of-agent-gets)
- [8. Checks in parts](#8-checks-in-parts)
- [9. What the server and the web interface show](#9-what-the-server-and-the-web-interface-show)
- [10. What can go wrong](#10-what-can-go-wrong)
- [11. Known limits](#11-known-limits)
- [12. Choices of this design](#12-choices-of-this-design)
- [13. Open points](#13-open-points)

## 1. What is decided

Decided on 2026-12-28:

- A model checks whether an agent may make a request or use a tool,
  and whether that is safe.
- A worker reaches the system through NATS alone.
- An integration agent merges the results of the workers.

Decided on 2026-12-29:

- A shell command of an agent runs in a container. It has no access
  to the network, unless the type of its agent allows it.
- Before a command runs, it passes fixed rules, then a judge, then a
  person when the judge is unsure.
- Agents work on a copy of a repository, not on the working state of
  a person.
- For now an engineer works with Git on the command line, the remote
  included. How an agent works with the pipeline of a remote is
  open.
- A Git server in a container is the remote for trials and tests.

Not decided, and named here because this design touches it: how an
agent gets a credential for a Git remote.

Settled for this design on 2026-12-29, for now:

- An agent names the branch that it pushes. It takes the name from
  its task.
- The server holds the credential for a remote. It hands it out
  when an agent needs it.
- The connection between server and worker has no encryption, and
  the server has no sign-in. Both are accepted at this stage, on
  one machine. Both are settled before a worker on another
  machine gets a credential. Since 2026-12-31 the server requires
  a sign-in.
- The gate to the remote of section 6 is put back for now. It is
  not built with the first part of this slice.
- For the start the credential lies in the container of the agent
  that works with the remote, in the settings of Git of its
  working copy. A command there can read it. This holds until
  something better is built.

What follows from that for the build, as a proposal:

- The credential stands in a setting of Git that adds it to a
  request, and not in the address of the remote. A command that
  prints the address then prints no credential.
- The worker strikes the credential from every result of a tool
  before the result reaches the model, an event or a log. That
  keeps the rule that no secret travels.
- The worker takes the setting out of the copy when the agent has
  ended, so that no credential stays on the disk of the worker.
- A credential for trials is limited to one repository.
- Known and accepted for the start: a command of the agent can
  read the setting and use the credential in a way of its own.
  The type of the engineer also has a network for its commands.

## 2. Where the system stands

This section says how the system stood before the first part of
this slice was built on 2026-12-29. What has changed since stands
behind each point.

- A project names a repository. It is a folder at the worker. No
  project knows a remote. Since 2026-12-29 a project can name one.
- The copy of an agent is a clone of that folder. The worker removes
  the origin from it. The work of an agent comes back as a branch in
  the folder at the worker. Since 2026-12-29 the copy of an agent
  that works with the remote has the remote as its origin.
- The container of a command has no network, or it has a network of
  its own that reaches everything. Nothing in between exists.
- No credential reaches a container. Since 2026-12-29 it lies in
  the copy of an agent that works with the remote.
- One check exists, `careful`. It lets an agent read with Git. It
  sends a commit to the judge. It refuses `push`, `pull`, `fetch`,
  `clone` and `remote` by a fixed rule. A type names one check.
  Since 2027-01-01 the checks are `base`, `changing` and `reading`.
  `changing` leaves `fetch` and `push` to the judge, and `reading`
  refuses them.
- An agent without a working copy reads a copy that holds the files
  at the start of the run, without their history.

## 3. What the slice does

1. A project names a remote for its repository.
2. The worker fetches from the remote before a run begins. A run
   starts at the state of the remote.
3. An agent whose type allows it runs `git fetch` and `git push` in
   its container, as commands. They reach the remote of the project
   and nothing else.
4. No credential enters the container. A gate between the container
   and the remote adds it.
5. The gate refuses a push that changes a branch outside of what the
   project allows.
6. A check is cut into parts. A type names the parts that fit it.
   Not every type may do the same with Git.
7. The server learns of every push. The web interface shows what
   lies at the remote.

## 4. What it leaves out

- The pipeline of a remote, its tickets and its alerts. They need
  the API of the remote. A request to merge was left out at first.
  It is built since 2026-12-31, with a push and without that API.
- The agent that brings branches together.
- An MCP server of a remote.
- A Git server beside the server that holds the repositories of all
  projects, and workers on several machines that share a state
  through it.
- A release.
- Git over SSH, and large files that Git keeps outside of its
  history.
- A type for an architect. The folder `config` had none, and this
  design says what such a type would name. Since 2026-12-30 it has
  the type `architect`.

## 5. The remote of a project

- A project with a repository can name a remote. It gives an address
  that begins with `https://` and a credential for it.
- The server holds the credential. A person enters it through the
  web interface. The server stores it encrypted, with a key from
  its settings. No response of the API returns it. The API says
  only whether one is set.
- A worker asks the server for the credential when it needs it,
  with a request over NATS that is answered at once. The server
  gives it to a worker that holds a task of that project, and to
  no other. For an agent it gives it only when the type of the
  agent has the remote.
- The credential travels in a request and its answer. It is in no
  event and no task, so nothing keeps it on the way.
- A worker keeps the credential in memory, for the fetch before a
  run and for the gate. It writes it to no file. It does not
  hand it into a container.
- The folder at the worker stays the place that copies are made from
  and that the branches of agents come back to. The remote comes on
  top of it.
- Before a run begins, the worker fetches from the remote. It does
  so itself, on its own machine, not in a container. It keeps what
  it fetched apart from the branches of the folder.
- A run starts at the state of the remote for the branch that the
  project names. A run of a thread that has a branch of its own
  starts there, as today.
- When the remote cannot be reached, the run fails with a reason
  that a person can read.

## 6. The gate to the remote

A command with a network of today reaches every host. A token in a
container can be read by every command that runs there. The gate
avoids both.

- The gate is a small program between the container and the remote.
  It speaks the protocol of Git over HTTP and nothing else.
- The container of an agent gets a network without a way out. The
  gate is the only thing it reaches.
- The copy of the agent gets an origin. It is the address of the
  gate, not that of the remote.
- The gate passes a request on to the one repository of the project
  and adds the credential. A request for another repository or
  another host has no way.
- For a push the gate reads which branches the push wants to
  change, before it passes anything on. It refuses the whole push
  when one of them is not allowed. The agent sees the refusal as an
  answer of the remote.
- An agent names the branch that it pushes, from its task and from
  what the instructions of the project say about names. The
  system gives no name at the remote.
- Unless a project says otherwise, an agent may push a branch that
  the remote does not have yet, and a branch that an agent of the
  same thread pushed before. It may not push to a branch that
  someone else made, and not to the one that the project starts
  from. It may remove no branch and push no tag.
- The gate sees whether a branch is new at the remote. The server
  tells it which branches the thread pushed before.
- The gate reports every push that went through: the branch and the
  commit. It writes no header and no credential into a log.
- Whether the gate is a part of the worker or a container of its
  own is for the trial at the start of the build.

### What a trial showed

A trial of 2026-12-29 ran a gate of about 200 lines against the Git
server of the tests, once as a part of a program on the machine and
once as a container. No code of the product was changed.

- A clone and a push work through the gate, which adds the
  credential. The container of the agent holds none.
- The branches of a push stand at its front, before the content.
  The gate can refuse before it has passed anything on. Refused in
  the trial: the branch that a project starts from, a branch that
  is not allowed, a tag, and a push of two branches of which one is
  not allowed.
- The plain way to refuse is to read the push to its end and to
  answer in the protocol of Git. Git then prints that the remote
  rejected the branch, with the reason. A refusal as an HTTP error
  prints a misleading line. A refusal before the push is read
  fails for a large push.
- A push of 64 MB passed in 3.9 seconds. The gate held 25 MB of
  memory.
- The gate reads from the answer of the remote which branches were
  taken.
- A container on a network without a way out still reaches the
  machine at the address of that network. With the gate as a part
  of the worker this address has to exist. Every program of the
  machine that listens on all addresses is then open to the
  commands of an agent.
- With the gate as a container the network can be made without an
  address of the machine. The container of the agent then reached
  the gate and nothing else.
- The price of a gate as a container is one more container for
  each agent with a remote, an image for it and half a second at
  its start. The worker hands it the credential through its
  standard input.
- The text that a remote prints after a push holds the address of
  the remote. That text reaches the agent.

Not tried: a forced push, the removal of a branch, an address with
TLS, a fetch of a large repository and a signed push. A forced push
looks like any other push in what the gate reads. The gate cannot
tell the two apart without a question to the remote.

## 7. What a type of agent gets

- A type says whether it works with the remote, in a field of its
  file. The field is `remote`. Without it a type has no origin, no
  gate and no network for it. `git push` then fails, whatever a
  check says.
- A type with the remote needs a working copy.
- A type that only reads needs no remote. The worker fetched before
  the run began, so every agent of a run sees the same commit.
- An agent that needs a newer state in the middle of a long run
  fetches it itself, when its type has the remote.
- The copy for reading keeps its history, so that an agent can
  read with `git log` and `git diff`. It stays a copy that no agent
  changes. Today the worker makes a whole clone for it and then
  removes the history. The fourth slice chose files without
  history after a clone that shares the files of its source broke
  in a trial. A whole clone shares nothing, so that reason does
  not hold against keeping the history. It costs space on the
  disk and no time.
- Nothing pushes by itself. An agent pushes when its instructions
  or its task say so. The branch of its work comes back to the
  folder at the worker in every case, as today.

## 8. Checks in parts

- A file in the folder `checks` is a part for one subject. A type
  names a list of parts. One name alone stays valid.
- The patterns that refuse count first, from every part. Then the
  patterns that allow, from every part. Every other command goes to
  the judge.
- The judge gets the texts of the parts one after another, in the
  order in which the type names them.
- When one part asks for a person, a person is asked. The judge is
  the model of the first part that names one.
- A type names one part for Git and not two.

| Part | What it lets through | What it refuses |
|---|---|---|
| `base` | Reading files and folders. Every other command goes to the judge. | Fetching from the network, another user, the container runtime. |
| `tests-python` | The tests of a Python project. | Nothing. |
| `git-read` | `git status`, `diff`, `log` and `show`. | Every other command of Git. |
| `git-local` | The same. A commit goes to the judge. | `push`, `pull`, `fetch`, `clone` and `remote`. |
| `git-remote` | The same, and a plain `fetch`, `pull` and `push`. | A push that forces, removes or mirrors. `clone` and `remote`. |

What the types would name. The folder `config` has no architect
yet, and a researcher runs no commands today.

| Type | Parts | Remote |
|---|---|---|
| researcher, reviewer | `base`, `git-read` | no |
| change-reviewer | `base`, `tests-python`, `git-read` | no |
| engineer | `base`, `tests-python`, `git-remote` | yes |
| architect | `base`, `git-remote` | yes |

The check `careful` of today goes away. Its rules move into the
parts.

## 9. What the server and the web interface show

- The form for a project takes the address of the remote and the
  credential. Both can be changed later. The credential can be
  set anew and removed. It is never shown.
- A run shows the state of the remote that it started at.
- Every push shows in the timeline of its agent, with the branch and
  the commit. A push that the gate refused shows too, with the
  reason.
- The page of a thread says for each branch whether it lies at the
  remote, and at which commit. The note that nothing is pushed goes
  away for a project with a remote.
- The contract between server and worker gets a new number.

## 10. What can go wrong

- A text in the repository tells an agent to send the code
  elsewhere. The container reaches no elsewhere.
- An agent pushes to the branch that everyone builds on. The gate
  refuses it. The settings of the remote for protected branches are
  the second guard, and a person sets them there.
- An agent commits a secret that it found, and pushes it. The remote
  is the project's own, so nothing reaches a third party. The secret
  still lies in a history. The text for the judge names this case.
- A person enters an address that points into the network of the
  worker. The worker then fetches from there. The server has no
  sign-in today, so whoever reaches its API can do that. Since
  2026-12-31 the server requires a sign-in.
- The credential crosses the connection between server and
  worker. That connection has no encryption in the set-up for
  development. A worker on another machine needs one before this
  is used there.
- The server had no sign-in when this was written. Whoever
  reached its API could set a credential anew, and could not read
  one. Since 2026-12-31 it requires a sign-in.
- The credential can do more than the gate lets through. A token
  that is limited to one repository keeps that small.

## 11. Known limits

- One remote for a project, over HTTPS alone.
- A request to merge is opened with a push, and only when the
  project names the product of its Git server. An agent writes the
  text. The worker pushes. At GitHub the push makes the branch
  alone, and a person opens the request.
- The form for GitLab was read in its documentation and not tried.
  Forgejo 15.0.15 and Gitea 29.0.0 were tried.
- Git does not show who made a request or whether it is open. The
  worker compares what is there before its push and after it. A
  request that somebody else opens at the same commit in between
  can count as its own.
- A request that was there before is not claimed. When a worker is
  lost after its push, the next try at Gitea ends that way. At
  Forgejo it ends as requested.
- When this was written, a thread stayed closed once its request
  was made. Since 2027-01-01 a closed thread can be opened again.
  What comes then is confirmed anew. It goes into the same request
  while that is open. Otherwise it gets a second one.
- A second push for the same thread was tried at both Git servers
  by hand. The open request moves to the new commit and keeps its
  earlier title and text. When the new commit does not follow from
  the one before, the Git server refuses the push.
- The system does not learn that a request was merged, refused or
  commented on. A new thread starts at the branch of the remote, so
  it lacks the work until somebody merged it there. Conflicts are
  solved there as well.
- The title and the text of a request leave the system. They are
  checked for the credential and for the forms of a secret, and
  these forms are not complete. The name of the branch is made from
  the title and is not checked.
- The agent that writes the text gets no record of its thread, no
  memory and no file or folder of the project. It runs commands in
  its copy of the repository and has no other tool. A trial with a
  real model showed why: with the record, the text told of things
  that stand in no commit.
- The instructions of the project and the writing rules for all
  projects still reach that agent. Its commands can read the whole
  repository with its history. So the text can cite what the copy
  holds, also work of other threads that nobody confirmed.
- What the Git server answers goes in part into the result of the
  thread and to the coordinator. The Git server is trusted with
  that.
- A token of Gitea 29.0.0 could not be limited to one repository in
  the trial. A user of its own for the system limits it there.
- The system does not learn that a branch was merged or removed at
  the remote. A thread whose branch is gone fails at its next run,
  as today.
- A credential belongs to one project. Two projects with the same
  remote each hold their own.
- The gate reads the names of the branches of a push. It does not
  look into the commits.
- A pattern for a command stays a pattern. The gate holds what must
  hold. The parts of a check keep the judge from being asked for
  what is plain.

## 12. Choices of this design

This design made these choices on its own. Each can be made
differently.

1. No credential enters a container. A gate adds it. The worker
   gets it from the server and keeps it in memory alone.
2. The gate, not a pattern for commands, decides which branches a
   push may change.
3. The worker fetches before a run. An agent that only reads gets no
   remote.
4. A run starts at the state of the remote, not at that of the
   folder at the worker.
5. A run fails when the remote cannot be reached.
6. An agent may push a branch that is new at the remote or that
   its thread pushed before, and no other.
7. Nothing pushes by itself at the end of a run.
8. A check is a list of parts, not a check that builds on another.
9. A type names exactly one part for Git.
10. The copy for reading holds the history.
11. The remote counts as something outside of the system, as the
    provider of a model does. A worker talks to it directly and not
    through NATS.

## 13. Open points

1. Whether the gate is a part of the worker or a container of its
   own. The trial in section 6 speaks for a container of its own.
2. Whether a type that only fetches gets a credential of its own
   that cannot write.
3. How a project says which names its branches get, and whether
   the gate holds a pattern for them. Today the worker stores the
   work of an agent under a name of the system. What it stores
   when the agent made a branch of its own in its copy is for the
   trial.
4. Whether a run may start from the last state that was fetched,
   when the remote cannot be reached.
5. Whether the branch of a run is pushed by fixed code at its end,
   so that no work stays at one worker alone.
6. How the texts for the judge read when a type names several parts.
7. Whether a researcher and a reviewer get the tool for commands, so
   that they can read with Git at all.
8. Whether choice 11 holds once a Git server stands beside the
   server and is a part of the system.
9. How the server keeps the key that encrypts the credentials, and
   whether a store for secrets outside of PostgreSQL takes that
   place later.
10. Whether a credential belongs to a project or stands for
    itself, so that several projects name the same one.
