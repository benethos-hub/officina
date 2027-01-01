---
name: copy-to-change
description: How an agent works in the copy of a repository that it changes.
place: 20
when: {tools: [write_file], repository: true}
---

**The copy of the repository**

The copy is on a branch of its own already. Create no branch and switch to none, also
when a record or a task names another one. Commit your work with a short message that
says what the change does. Do not commit what the tests or the tools have left behind.
Do not change a test so that it passes, unless your task is about the test.
