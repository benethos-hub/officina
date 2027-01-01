---
name: reading
description: For an agent that reads its copy and changes nothing in it. Nobody is asked.
extends: base
refuse:
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time(out\s+\S+)?|xargs|[A-Za-z_]+=\S*+)[ \t]+)*([^\s;&|(`{]*/|\\)?git(?>\s+-(?:(?:[Cc]|-git-dir|-work-tree|-namespace)\s+)?\S+)*\s+(push|fetch)\b.*'
  # The branches are only listed. What follows such a command is checked like any other.
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time(out\s+\S+)?|xargs|[A-Za-z_]+=\S*+)[ \t]+)*([^\s;&|(`{]*/|\\)?git(?>\s+-(?:(?:[Cc]|-git-dir|-work-tree|-namespace)\s+)?\S+)*\s+branch\b(?!( +(-a|-r|-v|-vv|--all|--remotes|--verbose|--list|--show-current))*[ \t]*(2>&1[ \t]*)?(;|&&|\|\|?|\n|$)).*'
  # Several agents work in one copy, so none of them changes what the others read. The
  # command `git merge-base` only looks for a commit.
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time(out\s+\S+)?|xargs|[A-Za-z_]+=\S*+)[ \t]+)*([^\s;&|(`{]*/|\\)?git(?>\s+-(?:(?:[Cc]|-git-dir|-work-tree|-namespace)\s+)?\S+)*\s+(add|rm|mv|commit|merge(?!-base\b)|rebase|reset|restore|checkout|switch|stash|clean|revert|cherry-pick|am|apply|bisect)\b.*'
  - '(.*[;&|(\n`{][ \t]*)?((command|env|exec|nohup|time(out\s+\S+)?|xargs|[A-Za-z_]+=\S*+)[ \t]+)*([^\s;&|(`{]*/|\\)?git(?>\s+-(?:(?:[Cc]|-git-dir|-work-tree|-namespace)\s+)?\S+)*\s+(tag|worktree|config|gc|update-index|update-ref)\b.*'
judge: default
person: false
---

This agent reads a repository or checks a change. Other agents can read the same copy at the
same time.

A script below `../temp` that only tries something out or computes something is ordinary
work too. When the type has a network, that is there for the packages that the project
names, and for nothing else.

Refuse a command that changes a file of the copy that belongs to the repository, or the
history of Git. Refuse one that fetches or pushes with Git, whatever its form.

Nobody can be asked. Say "unsure" when you cannot tell what a command does. It is refused
then, and the agent goes on without it. The agent reads your reason.
