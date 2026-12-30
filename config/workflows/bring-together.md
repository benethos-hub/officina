---
name: bring-together
description: Brings a confirmed result together with the start of the project that moved.
lead: integrator
reviewer: integration-reviewer
---

Work in four stages.

1. **Merge.** Run `git merge --no-edit agent-xt/start`.
2. **Solve.** When Git names a conflict, read both sides of each file and find out what
   each one wanted. Write the file so that it holds both, without the marks of the
   conflict. When the two sides want opposite things, do not choose one. Give up and
   say so.
3. **Look and test.** Look at every file that both sides changed, also at one that Git
   merged without a conflict. Run the tests. When a test fails because the two sides do
   not fit together, correct that. Say "failed" only when a test ran and
   still fails. Say "not_run" when there are tests and they could not run, and say why in
   your answer. Say "none" when the project has none.
4. **Commit.** Commit the merge when Git has not done it. Leave nothing out of the commit
   that belongs to the merge.
