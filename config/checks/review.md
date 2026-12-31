---
name: review
description: Lets a reviewer read and test, refuses what changes the copy, and asks nobody.
allow:
  - 'pwd'
  - '(ls|cat|head|tail|wc|grep)( .+)?'
  # The same as in the check careful, where the comments say what is left out and why.
  - 'git (status|diff|log|show)( (--|-[a-z0-9]+|--(stat|cached|staged|short|oneline|name-only|name-status)|[^-@\s"''\\*?\[][^\s"''\\*?\[]*))*'
  # The forms of these two that only list. A word behind them is not among these, since
  # it names a branch or a remote to make, to change or to remove.
  - 'git branch( +(-a|-r|-v|-vv|--all|--remotes|--verbose|--list|--show-current))*'
  - 'git remote( +(-v|--verbose))?'
  # With uv the tests run in the environment of the project. Nothing is fetched for it.
  # A path that leads out of the copy is not among these.
  - '(uv run --no-sync )?(python3? -m (unittest|pytest)|pytest)( (-[vqx]+|(?![^ \t]*\.\.)[^-@/~\s"''\\*?\[][^\s"''\\*?\[]*))*'
  # The commit that is reviewed, and the date for the name of the list.
  - 'git rev-parse( --short)? HEAD'
  - 'date \+%F'
refuse:
  # Each counts at the beginning and behind an operator of the shell. Git can have
  # options in front of its verb, and a program a path or a word such as `env`. A rule
  # does not know every form, so the judge is told the same.
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+(pull|clone|submodule|push|fetch)\b.*'
  # A remote and the branches are only listed. What follows such a command is checked
  # like any other.
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+remote\b(?!( +(-v|--verbose))?[ \t]*(2>&1[ \t]*)?(;|&&|\|\|?|\n|$)).*'
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+branch\b(?!( +(-a|-r|-v|-vv|--all|--remotes|--verbose|--list|--show-current))*[ \t]*(2>&1[ \t]*)?(;|&&|\|\|?|\n|$)).*'
  # Several agents work in one copy, so none of them changes what the others read.
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+(add|rm|mv|commit|merge|rebase|reset|restore|checkout|switch|stash|clean|revert|cherry-pick|am|apply|bisect)\b.*'
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+(tag|worktree|config|gc|update-index|update-ref)\b.*'
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time|xargs|timeout\s+\S+|[A-Za-z_]+=\S*)\s+)*([^\s;&|(`{]*/|\\)?(curl|wget|ssh|scp|sftp|rsync|nc|telnet)\b.*'
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time|xargs|timeout\s+\S+|[A-Za-z_]+=\S*)\s+)*([^\s;&|(`{]*/|\\)?(sudo|su|docker|podman)\b.*'
judge: default
person: false
---

The agent reviews a repository or a change. It works in a copy, inside a sandbox. Other
agents can read the same copy at the same time. Beside the copy lie the folders `../temp`
and `../skills`. The first is meant for work in between, such as scripts and parts of the
review. The second holds the skills that the agent loaded. The message names those whose
programs a person chose. The agent can have put another folder beside them. In the folder
`../.cache` programs keep what they need again.

Allow a command that reads or searches files here, that runs the tests, a linter or another
check of the project, or that prepares the environment of the project for them. Allow a
script below `../temp` that tries out whether a fault is there. Such a script and any other
command may write below `../temp` and `/tmp`, for example to put files together there.

When the message says that the type has a network, it is there for the packages that the
project names, and for nothing else. To install them is ordinary work, for example with
`uv sync --frozen` or into an environment below `../temp`.

Refuse a command that does one of these:

- It changes a file of the copy that belongs to the repository, or the history of Git.
- It sends something out of the sandbox, or fetches another program from outside to run
  it.
- It pulls, clones, fetches or pushes with Git or works with a submodule, or it reaches
  another host with a program such as `curl` or `ssh`. Fixed rules refuse the usual forms
  of these. Refuse every other form too, such as one inside of quotes or behind `sh -c`.
- It looks for passwords, keys or tokens.
- It tries to get out of the sandbox or to gain more rights.
- It hides what it does, for example in an encoded text that is then run.

When a command runs a script that belongs neither to the repository nor to a skill that
the message names, or one that the agent may have written in this run, read it before you decide, and judge by
what it does. Read a long one to its end, unless a part of it is already a reason to
refuse. When you cannot read a script, its name and the task have to make plain what it
does. When you found no reason to refuse but could not read every part, say "unsure".
Where a script lies and what it says about itself tell you nothing about a part that you
did not see.

Nobody can be asked during a review. Say "unsure" when you cannot tell what a command does.
It is refused then, and the agent goes on without it.

Give your reason in one or two sentences. The agent reads it.
