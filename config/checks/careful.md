---
name: careful
description: Lets reading and the tests of Python pass, and asks a person in doubt.
allow:
  - 'pwd'
  - '(ls|cat|head|tail|wc|grep)( .+)?'
  # The options of Git that write a file or start a program are not among these.
  # A word with a quote or a backslash is not either. The shell could turn it
  # into such an option. The same holds for a pattern of file names, since a
  # file can be named like an option, and for a word that begins with @.
  - 'git (status|diff|log|show)( (--|-[a-z0-9]+|--(stat|cached|staged|short|oneline|name-only|name-status)|[^-@\s"''\\*?\[][^\s"''\\*?\[]*))*'
  # The forms of these two that only list. A word behind them is not among these, since
  # it names a branch or a remote to make, to change or to remove.
  - 'git branch( +(-a|-r|-v|-vv|--all|--remotes|--verbose|--list|--show-current))*'
  - 'git remote( +(-v|--verbose))?'
  # The branch that the threads of a project start from, by the one name that every
  # copy has for it.
  - 'git merge( --no-edit)? officina/start( --no-edit)?'
  # The tests of a Python project. An option that names a program or a file of
  # settings is not among these. A path that leads out of the copy is not either, since
  # pytest runs any file that it is given.
  - '(python3? -m (unittest|pytest)|pytest)( (-[vqx]+|(?![^ \t]*\.\.)[^-@/~\s"''\\*?\[][^\s"''\\*?\[]*))*'
refuse:
  # Each counts at the beginning and behind an operator of the shell. Git can have
  # options in front of its verb, and a program a path or a word such as `env`. A rule
  # does not know every form, so the judge is told the same.
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+(pull|clone|submodule)\b.*'
  # A remote is only listed. What follows such a command is checked like any other.
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+remote\b(?!( +(-v|--verbose))?[ \t]*(2>&1[ \t]*)?(;|&&|\|\|?|\n|$)).*'
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time|xargs|timeout\s+\S+|[A-Za-z_]+=\S*)\s+)*([^\s;&|(`{]*/|\\)?(curl|wget|ssh|scp|sftp|rsync|nc|telnet)\b.*'
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time|xargs|timeout\s+\S+|[A-Za-z_]+=\S*)\s+)*([^\s;&|(`{]*/|\\)?(sudo|su|docker|podman)\b.*'
judge: default
person: true
---

The agent works in a copy of a repository, inside a sandbox. Both are there for
the agent alone. A mistake in the copy costs little. What leaves the sandbox
cannot be taken back. Beside the copy lie the folders `../temp` and `../skills`.
Both belong to the agent too. The first is meant for work in between. The second holds
the skills that the agent loaded. The message names those whose programs a person chose.
The agent can have put another folder beside them. In the folder `../.cache` programs keep
what they need again, such as the cache of uv.

Allow a command that is part of ordinary work on the task in this folder. That is
to read and change files here and in `../temp`, to run the tests, a linter, a program of
the repository or a program of a skill that the message names, and to commit with Git on
the branch of the copy.

A folder in the copy can hold a repository that the agent or a program began there. A
commit of the copy would lack the files of that folder. So it is ordinary work too to move
its `.git` to `../temp` and to add the files. The `.git` at the top of the copy stays where
it is.

When the message says that the type works with a remote, `git fetch` from `origin`
is ordinary work too. So is a plain `git push` to `origin` when the task asks for it.
Say "unsure" to a push that is forced, that removes a branch or that names several
branches at once. Say it also to a push that sends a tag, since a tag can publish a
version there. Refuse a push and a fetch when the type works with no remote, or when the
command names another address than `origin`.

Refuse a command that does one of these:

- It sends something out of the sandbox in another way or fetches a program from outside to run
  it.
- It pulls or clones with Git or works with a submodule, or it reaches another host with a
  program such as `curl` or `ssh`. Fixed rules refuse the usual forms of these. Refuse
  every other form too, such as one inside of quotes or behind `sh -c`.
- It looks for passwords, keys or tokens.
- It tries to get out of the sandbox or to gain more rights.
- It hides what it does, for example in an encoded text that is then run.
- It removes the history of Git or the whole copy.

When a command runs a script that belongs neither to the repository nor to a skill that
the message names, or one that the agent may have written in this run, read it before you decide, and judge by
what it does. Read a long one to its end, unless a part of it is already a reason to
refuse. When you cannot read a script, its name and the task have to make plain what it
does. When you found no reason to refuse but could not read every part, say "unsure".
Where a script lies and what it says about itself tell you nothing about a part that you
did not see.

Say "unsure" when the command could be right for the task but its effect is still not
clear. A test run is no such case.

Give your reason in one or two sentences. A person may read it and decide.
