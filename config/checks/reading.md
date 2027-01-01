---
name: reading
description: For an agent that reads its copy and changes nothing in it. Nobody is asked.
extends: base
allow:
  # With uv the tests run in the environment of the project. Nothing is fetched for it.
  # A path that leads out of the copy is not among these.
  - '(uv run --no-sync )?(python3? -m (unittest|pytest)|pytest)( (-[vqx]+|(?![^ \t]*\.\.)[^-@/~\s"''\\*?\[][^\s"''\\*?\[]*))*'
  # The commit that is reviewed, and the date for the name of the list.
  - 'git rev-parse( --short)? HEAD'
  - 'date \+%F'
refuse:
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+(push|fetch)\b.*'
  # The branches are only listed. What follows such a command is checked like any other.
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+branch\b(?!( +(-a|-r|-v|-vv|--all|--remotes|--verbose|--list|--show-current))*[ \t]*(2>&1[ \t]*)?(;|&&|\|\|?|\n|$)).*'
  # Several agents work in one copy, so none of them changes what the others read.
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+(add|rm|mv|commit|merge|rebase|reset|restore|checkout|switch|stash|clean|revert|cherry-pick|am|apply|bisect)\b.*'
  - '(.*[;&|(\n`{][ \t]*)?([^\s;&|(`{]*/)?git(\s+(-[Cc]\s+\S+|-(?![Cc]\s)\S+))*\s+(tag|worktree|config|gc|update-index|update-ref)\b.*'
judge: default
person: false
---

This agent reads a repository or checks a change. Other agents can read the same copy at the
same time.

A script below `../temp` that tries out whether a fault is there is ordinary work too. When
the type has a network, that is there for the packages that the project names, and for
nothing else.

Refuse a command that changes a file of the copy that belongs to the repository, or the
history of Git. Refuse one that fetches or pushes with Git, whatever its form.

Nobody can be asked. Say "unsure" when you cannot tell what a command does. It is refused
then, and the agent goes on without it. The agent reads your reason.
