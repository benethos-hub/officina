# The sandbox

Written on 2026-12-31. Section 1 holds what is decided. Section 3 is the
first step and is built. Everything from section 4 on is a proposal.

## 1. Decided

- The container in which the commands of an agent run is named the
  sandbox. The image, the folder, the setting and the label take that
  name. Decided 2026-12-31.

## 2. What a sandbox is today

This section says what the code does. Nothing in it is new.

- A workplace has one sandbox. The worker starts it at the first
  command of the agent, with the container runtime of its own machine.
  The server takes no part in it.
- The sandbox does nothing by itself. Each command enters the running
  container and ends after 300 seconds at the latest.
- It sees the workplace as its only folder. Its file system is
  read-only apart from that folder and a small temporary one.
- It has no network. A type of agent that allows a network gets a
  second container with a network of its own for the same workplace.
- It runs as the user of the worker, never as root, with limits on
  memory, on processors, on the number of processes and on the size
  of a file. A command does not start when the disk of the
  workplaces has less than 2 gigabytes left.
- It ends with the workplace, and the workplace ends with its agent.
  What a command left running lasts until then.
- The image is never fetched. It has to lie on the machine of the
  worker.
- A program that makes a picture or a document ready for a model runs
  in a container of the same image that sees no folder and ends with
  the program.
- The tools for files run in the worker, on the same folder from
  outside. So the folder and the container runtime are on the machine
  of the worker.
- A worker on Windows runs no command. A worker inside a container
  reaches no container runtime and runs no command either.

## 3. First step: the names

Only names changed. Nothing behaves in another way since this step.

| Before | Since this step |
|---|---|
| image `benethos-officina-commands` | `benethos-officina-sandbox` |
| folder `containers/commands` | `containers/sandbox` |
| setting `OFFICINA_WORKER_COMMAND_IMAGE` | `OFFICINA_WORKER_SANDBOX_IMAGE` |
| label `officina=commands` of a container | `officina=sandbox` |
| variable for tests `OFFICINA_CONTAINER_TESTS` | `OFFICINA_SANDBOX_TESTS` |
| the words "image for commands" | "image of the sandbox" |
| the words "container for commands" | "sandbox" |

The folder of the image has moved again since, to `containers/images/sandbox`.

What keeps its name:

- The tool `run_command` and the checks for commands, with their files
  in the folder `config` and the folder `commands` of the worker. They
  are about commands.
- The module of the worker that calls the container runtime. It is
  named for that.

What follows from it:

- The old names do not stay beside the new ones. Nothing reads them
  any more, and nothing warns of them.
- A machine builds the image anew under the new name. Images and
  containers with the old name are removed there.
- The texts of the web interface and the description of the API follow.

## 4. Proposals for later steps

None of this is decided. Each step can stand alone. The order is a
proposal too.

### 4.1 A sandbox has a description

- A sandbox is made from an image and a list of what was added to it.
  Both together are its description.
- A sandbox can be built anew from its description. What an agent
  changed by hand outside its working folder is not in it and is lost
  then. An agent is told so.

### 4.2 A sandbox belongs to a project

- A project has none, one or several sandboxes. Each has a name.
- A sandbox does not end with an agent. A later run finds it set up.
- A sandbox is cleared when it was not used for some days. A rule of
  the system decides that, and no agent does. Work that has to last
  lies outside already: a branch, a result, the memory.

### 4.3 One place keeps the sandboxes

- One part of the system starts a sandbox, sets it up, writes down its
  description and removes it. Workers ask it and need no container
  runtime of their own.
- With it a worker can run inside a container or on Windows.
- It adds a package of the system when an agent asks for one. The
  request passes the checks that a command passes. The step that adds
  the package is fixed code that takes named packages from fixed
  sources. No model holds the rights of root.
- This is one of the two ways that a decision of 2026-12-29 names for
  the network of the engineer.

### 4.4 Several agents in one sandbox

Two ways are open.

- **A user for each agent.** Each agent is a user of its own in the
  sandbox, and its working folder belongs to that user alone. This
  holds while no agent is root. The agents still share the list of
  processes, the local ports and the limits of the container.
- **A container for each agent, from one prepared system.** The
  sandbox of a project is a system that was set up once and stored.
  Each agent gets a container of its own from it. The agents do not
  see each other, as today.

### 4.5 The tools for files run in the sandbox

- Reading and changing a file happens inside the sandbox, as Git does
  already once a container was started for a copy. The working folder
  then lies in the sandbox alone.
- A worker needs a connection to the sandbox and nothing else. It can
  run on another machine.
- The checks that keep a path inside the workplace move into the
  sandbox, which is the place that is trusted least. Every part that
  reads files of the workplace changes with it.

## 5. Open

1. Whether a sandbox has a network at all times. That would change
   the decision of 2026-12-29 by which a command has no network unless
   the type of its agent allows one.
2. How a sandbox loads what it needs without a lasting network, such
   as a time for setting up with a network and a time for work
   without one.
3. Which of the two ways of section 4.4 is taken.
4. How a run finds its sandbox when workers run on several machines.
5. Where the credential for a remote lies when a sandbox outlasts its
   agent.
6. What a command left behind lasts longer in a sandbox that stays: a
   program in the background, a hook of Git.
7. Whether a program with a window and a browser come in as a part of
   the image or as something that a sandbox loads.
