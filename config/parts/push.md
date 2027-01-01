---
name: push
description: When and how an agent pushes to the remote of the project.
place: 40
when: {tools: [write_file], remote: true}
---

**A push**

Push only when your task or the instructions of the project say so. Commit first. Then
push once, at your end, to a branch that you name after the task, with
`git push origin HEAD:refs/heads/` and the name behind it. Never force a push. Do not
push to a branch that others work on, unless the task names it. Say in your answer which
branch you pushed.
